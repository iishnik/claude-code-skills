import threading

import pytest


@pytest.fixture()
def db(ledger, tmp_path):
    return ledger.connect(str(tmp_path / "l.db"))


def approved(ledger, db, text="Hello world"):
    post = ledger.file_draft(db, "social", text)
    ledger.approve(db, post, ledger.sha(text), "reviewer")
    return post


def test_claim_once(ledger, db):
    post = approved(ledger, db)
    token, text = ledger.claim(db, post)
    assert text == "Hello world"
    with pytest.raises(ledger.AlreadyClaimed):
        ledger.claim(db, post)
    ledger.finish(db, token, "ext-1")
    assert db.execute("SELECT status FROM posts WHERE id=?", (post,)).fetchone()[0] == "sent"


def test_unapproved_cannot_be_claimed(ledger, db):
    post = ledger.file_draft(db, "social", "draft")
    with pytest.raises(ledger.NotApproved):
        ledger.claim(db, post)


def test_edit_burns_approval(ledger, db):
    post = approved(ledger, db)
    ledger.edit_draft(db, post, "Hello world, edited")
    with pytest.raises(ledger.NotApproved):
        ledger.claim(db, post)


def test_stale_hash_cannot_approve(ledger, db):
    post = ledger.file_draft(db, "social", "v1")
    ledger.edit_draft(db, post, "v2")
    with pytest.raises(ledger.NotApproved):
        ledger.approve(db, post, ledger.sha("v1"), "reviewer")


def test_unknown_is_not_retried(ledger, db):
    post = approved(ledger, db)
    token, _ = ledger.claim(db, post)
    ledger.mark_unknown(db, token)
    with pytest.raises(ledger.AlreadyClaimed):
        ledger.claim(db, post)
    assert db.execute("SELECT state FROM send_claims").fetchone()[0] == "unknown"


def test_two_senders_race_one_wins(ledger, tmp_path):
    path = str(tmp_path / "race.db")
    db = ledger.connect(path)
    post = approved(ledger, db)
    wins, losses = [], []
    barrier = threading.Barrier(8)

    def sender():
        conn = ledger.connect(path)
        barrier.wait()
        try:
            wins.append(ledger.claim(conn, post))
        except ledger.AlreadyClaimed:
            losses.append(1)

    threads = [threading.Thread(target=sender) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(wins) == 1 and len(losses) == 7
