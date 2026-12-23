---
name: approval-ledger
description: "Human approval before anything leaves the system (social posts, messages, emails, orders), with an atomic claim so each approved version goes out at most once. Use for 'auto-posting', 'approve before publish', 'the post went out twice', 'idempotent send', 'approval flow'."
---

# Approval ledger + atomic send claim

Typical incidents: the same post published three times after a restart; a burst of posts after a queue backed up. The rule that prevents both: **only the exact text a human approved goes out, and at most once.**

## Contract

1. **Draft → hash.** Store `text` and `sha256(text)`. The approval message (with Approve / Reject buttons) shows the first 8 characters of the hash.
2. **Approval is bound to the version hash.** Any edit changes the hash and resets the status to `drafted`; the old approval no longer allows anything.
3. **One claim per (post_id, hash).** Before sending, insert into `send_claims` atomically (primary key). A conflict means it was sent or is being sent: stop, send nothing.
4. **Send what is in the claim.** The text is read from the database at claim time and checked against the hash. Never regenerate it or take a "fresh" copy from memory.
5. **Unknown outcome is not "not sent".** A timeout or crash after the send started marks the claim `unknown`. Do not retry automatically: show it to a human, who checks the platform and closes it.
6. **No gate means a visible flag.** If a checking component is down (moderation, dedup, the approval bot), do not silently skip it and do not auto-approve. Mark the draft `[GATE_UNAVAILABLE]` and send nothing until a human approves by hand.
7. `auto_publish` flags default to `false`. Auto-approval on a timer is forbidden.

## Reference implementation

[`ledger.py`](ledger.py): SQLite, standard library only, covered by tests in this repository.

```python
import logging

from ledger import connect, file_draft, approve, claim, finish, mark_unknown, sha, NotApproved, AlreadyClaimed

log = logging.getLogger(__name__)


def publish(text):
    return "external-id-1"                   # replace with your API call; return the platform's id


def send(db, post):
    try:
        token, text = claim(db, post)
    except (NotApproved, AlreadyClaimed) as exc:
        log.warning("not sending post %s: %r", post, exc)
        return
    try:
        external_id = publish(text)          # the external call; no transaction is open here
        finish(db, token, external_id)
    except Exception:
        log.exception("publish failed")      # never swallow
        mark_unknown(db, token)              # no automatic retry


db = connect("ledger.db")
post = file_draft(db, "social", "Hello world")
approve(db, post, sha("Hello world"), who="reviewer")      # the hash the reviewer saw
send(db, post)
```

## Checks before calling it done

- Two `claim()` calls in a row: the second raises `AlreadyClaimed`. Two processes at once: exactly one wins.
- After `edit_draft`, the old approval does not allow `claim()`.
- `approve()` with a stale hash is rejected.
- A disabled gate is visible as `[GATE_UNAVAILABLE]` on the draft.
- Old `unknown` rows have been reconciled by hand. The database lives outside git, with a backup before migrations.
- Pair it with `autonomous-loop-check` (burst caps, singleton).
