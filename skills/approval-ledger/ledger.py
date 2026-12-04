"""Approval ledger with an atomic send claim (SQLite, standard library only).

Guarantees:
* only the exact text a human approved can be sent (approval is bound to the text hash);
* each approved version is sent at most once, even with two senders racing;
* an unknown outcome (timeout after the send started) is never retried automatically.
"""
from __future__ import annotations

import hashlib
import secrets
import sqlite3
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
  id INTEGER PRIMARY KEY, channel TEXT NOT NULL, text TEXT NOT NULL,
  sha TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'drafted'
    CHECK(status IN ('drafted','approved','rejected','sent')),
  note TEXT, ts INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS approvals (
  post_id INTEGER NOT NULL REFERENCES posts(id), sha TEXT NOT NULL,
  approved_by TEXT NOT NULL, ts INTEGER NOT NULL, PRIMARY KEY(post_id, sha));
CREATE TABLE IF NOT EXISTS send_claims (
  post_id INTEGER NOT NULL, sha TEXT NOT NULL, token TEXT NOT NULL UNIQUE,
  state TEXT NOT NULL CHECK(state IN ('claimed','sent','unknown')),
  external_id TEXT, ts INTEGER NOT NULL, PRIMARY KEY(post_id, sha));
"""


class NotApproved(Exception):
    """No valid approval for the current version of this draft."""


class AlreadyClaimed(Exception):
    """This version was already sent or is being sent."""


def connect(path: str) -> sqlite3.Connection:
    db = sqlite3.connect(path, isolation_level=None, timeout=5)   # explicit transactions below
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript(SCHEMA)
    return db


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def file_draft(db: sqlite3.Connection, channel: str, text: str, note: str | None = None) -> int:
    cur = db.execute("INSERT INTO posts(channel,text,sha,note,ts) VALUES(?,?,?,?,?)",
                     (channel, text, sha(text), note, int(time.time())))
    return int(cur.lastrowid)


def edit_draft(db: sqlite3.Connection, post_id: int, new_text: str) -> None:
    """An edit is a new version: any earlier approval stops counting."""
    db.execute("UPDATE posts SET text=?, sha=?, status='drafted' WHERE id=? AND status!='sent'",
               (new_text, sha(new_text), post_id))


def approve(db: sqlite3.Connection, post_id: int, shown_sha: str, who: str) -> None:
    """``shown_sha`` is the hash the reviewer saw next to the text (show its first 8 chars)."""
    db.execute("BEGIN IMMEDIATE")
    try:
        row = db.execute("SELECT sha, status FROM posts WHERE id=?", (post_id,)).fetchone()
        if not row or row["sha"] != shown_sha or row["status"] != "drafted":
            raise NotApproved("the version changed or was already decided")
        db.execute("INSERT OR REPLACE INTO approvals VALUES(?,?,?,?)", (post_id, shown_sha, who, int(time.time())))
        db.execute("UPDATE posts SET status='approved' WHERE id=?", (post_id,))
        db.execute("COMMIT")
    except Exception:
        db.execute("ROLLBACK")
        raise


def claim(db: sqlite3.Connection, post_id: int) -> tuple[str, str]:
    """Return (token, text) to send. Raises NotApproved or AlreadyClaimed: then do not send."""
    db.execute("BEGIN IMMEDIATE")
    try:
        row = db.execute("""SELECT p.text, p.sha FROM posts p JOIN approvals a
                            ON a.post_id = p.id AND a.sha = p.sha
                            WHERE p.id = ? AND p.status = 'approved'""", (post_id,)).fetchone()
        if not row or sha(row["text"]) != row["sha"]:
            raise NotApproved("no valid approval for this version")
        token = secrets.token_hex(16)
        db.execute("INSERT INTO send_claims VALUES(?,?,?,'claimed',NULL,?)",
                   (post_id, row["sha"], token, int(time.time())))
        db.execute("COMMIT")
        return token, row["text"]
    except sqlite3.IntegrityError:
        db.execute("ROLLBACK")
        raise AlreadyClaimed(post_id) from None
    except Exception:
        db.execute("ROLLBACK")
        raise


def finish(db: sqlite3.Connection, token: str, external_id: str) -> None:
    """Call only after the platform confirmed the publication."""
    db.execute("BEGIN IMMEDIATE")
    try:
        cur = db.execute("UPDATE send_claims SET state='sent', external_id=? WHERE token=? AND state='claimed'",
                         (external_id, token))
        if cur.rowcount == 1:
            db.execute("UPDATE posts SET status='sent' WHERE id=(SELECT post_id FROM send_claims WHERE token=?)",
                       (token,))
        db.execute("COMMIT")
    except Exception:
        db.execute("ROLLBACK")
        raise


def mark_unknown(db: sqlite3.Connection, token: str) -> None:
    """Timeout or exception after the send started: a human checks the platform, no auto-retry."""
    db.execute("UPDATE send_claims SET state='unknown' WHERE token=? AND state='claimed'", (token,))
