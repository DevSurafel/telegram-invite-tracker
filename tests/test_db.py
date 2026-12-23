import csv
import io

import pytest

from invite_tracker.db import InviteDB

CHAT = -1001234567890
OTHER_CHAT = -1009999999999
ALICE, BOB, CAROL = 1, 2, 3


@pytest.fixture()
def db():
    d = InviteDB(":memory:")
    d.upsert_user(ALICE, "Alice", "alice")
    d.upsert_user(BOB, "Bob", None)
    d.save_link(CHAT, ALICE, "https://t.me/+alice", "inv-1")
    d.save_link(CHAT, BOB, "https://t.me/+bob", "inv-2")
    yield d
    d.close()


def test_link_lookup_by_url_and_name(db):
    assert db.get_link(CHAT, ALICE) == "https://t.me/+alice"
    assert db.get_link(OTHER_CHAT, ALICE) is None
    assert db.owner_of_link(CHAT, "https://t.me/+bob") == BOB
    # Telegram may mask links; fall back to the link name
    assert db.owner_of_link(CHAT, "https://t.me/+bo...", "inv-2") == BOB
    assert db.owner_of_link(CHAT, "https://t.me/+unknown") is None
    assert db.owner_of_link(OTHER_CHAT, "https://t.me/+alice") is None


def test_join_is_credited_once(db):
    assert db.record_join(CHAT, 100, ALICE, "M1") is True
    assert db.record_join(CHAT, 100, ALICE, "M1") is False
    s = db.stats(CHAT, ALICE)
    assert (s.total, s.active, s.left) == (1, 1, 0)


def test_self_invite_and_unknown_link_not_counted(db):
    assert db.record_join(CHAT, ALICE, ALICE) is False
    assert db.record_join(CHAT, 200, None) is False
    assert db.stats(CHAT, ALICE).total == 0


def test_leave_and_rejoin_keeps_original_inviter(db):
    db.record_join(CHAT, 100, ALICE)
    assert db.record_leave(CHAT, 100) == ALICE
    s = db.stats(CHAT, ALICE)
    assert (s.total, s.active, s.left) == (1, 0, 1)
    # leaving twice is a no-op
    assert db.record_leave(CHAT, 100) is None
    # rejoining via Bob's link does not steal or duplicate the credit
    assert db.record_join(CHAT, 100, BOB) is False
    assert db.stats(CHAT, ALICE).active == 1
    assert db.stats(CHAT, BOB).total == 0


def test_leave_of_untracked_member(db):
    assert db.record_leave(CHAT, 555) is None


def test_leaderboard_and_rank(db):
    for m in (10, 11, 12):
        db.record_join(CHAT, m, ALICE)
    for m in (20, 21):
        db.record_join(CHAT, m, BOB)
    db.record_leave(CHAT, 10)
    db.record_leave(CHAT, 11)
    rows = db.leaderboard(CHAT)
    assert [(r.user_id, r.active, r.total) for r in rows] == [(BOB, 2, 2), (ALICE, 1, 3)]
    assert rows[0].first_name == "Bob"
    assert db.rank(CHAT, BOB) == 1
    assert db.rank(CHAT, ALICE) == 2
    assert db.rank(CHAT, CAROL) is None
    assert db.leaderboard(CHAT, limit=1)[0].user_id == BOB


def test_chats_are_isolated(db):
    db.record_join(CHAT, 10, ALICE)
    db.record_join(OTHER_CHAT, 10, ALICE)
    assert db.stats(CHAT, ALICE).total == 1
    assert db.stats(OTHER_CHAT, ALICE).total == 1
    assert db.reset(CHAT) == 1
    assert db.stats(CHAT, ALICE).total == 0
    assert db.stats(OTHER_CHAT, ALICE).total == 1
    # links survive a reset
    assert db.get_link(CHAT, ALICE) == "https://t.me/+alice"


def test_export_csv(db):
    db.record_join(CHAT, 10, ALICE)
    db.record_join(CHAT, 11, ALICE)
    db.record_leave(CHAT, 11)
    rows = list(csv.DictReader(io.StringIO(db.export_csv(CHAT))))
    assert [r["user_id"] for r in rows] == [str(ALICE), str(BOB)]
    alice = rows[0]
    assert alice["username"] == "alice"
    assert alice["invite_link"] == "https://t.me/+alice"
    assert (alice["total"], alice["active"], alice["left"]) == ("2", "1", "1")
    assert rows[1]["total"] == "0"


def test_language_preference(db):
    assert db.get_lang(ALICE) is None
    db.set_lang(ALICE, "en")
    assert db.get_lang(ALICE) == "en"
    db.set_lang(CAROL, "om")  # creates the user row
    assert db.get_lang(CAROL) == "om"
    db.upsert_user(ALICE, "Alice R", "alice")  # does not wipe language
    assert db.get_lang(ALICE) == "en"


def test_persists_to_file(tmp_path):
    path = str(tmp_path / "inv.db")
    d = InviteDB(path)
    d.save_link(CHAT, ALICE, "https://t.me/+a", "inv-1")
    d.record_join(CHAT, 10, ALICE)
    d.close()
    d2 = InviteDB(path)
    assert d2.stats(CHAT, ALICE).total == 1
    d2.close()
