"""Feed real python-telegram-bot ChatMemberUpdated objects through the handler."""

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

from telegram import (
    Chat,
    ChatInviteLink,
    ChatMemberLeft,
    ChatMemberMember,
    ChatMemberUpdated,
    Update,
    User,
)

from invite_tracker.config import Config
from invite_tracker.db import InviteDB
from invite_tracker.handlers import InviteTrackerBot

CHAT_ID = -100555
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
INVITER = User(1, "Alice", False, username="alice")


class FakeBot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text, **kwargs):
        self.sent.append((chat_id, text))


def make_bot(**overrides):
    cfg = Config(token="x", target_chat_id=CHAT_ID, admin_ids=frozenset({9}), **overrides)
    db = InviteDB(":memory:")
    db.upsert_user(INVITER.id, INVITER.first_name, INVITER.username)
    db.save_link(CHAT_ID, INVITER.id, "https://t.me/+alice", "inv-1")
    return InviteTrackerBot(cfg, db), db


def member_update(user, joined, link=None, chat_id=CHAT_ID, update_id=1):
    chat = Chat(chat_id, "supergroup")
    old = ChatMemberLeft(user) if joined else ChatMemberMember(user)
    new = ChatMemberMember(user) if joined else ChatMemberLeft(user)
    invite = None
    if link:
        invite = ChatInviteLink(link, INVITER, False, False, False, name="inv-1")
    cmu = ChatMemberUpdated(chat, user, NOW, old, new, invite_link=invite)
    return Update(update_id, chat_member=cmu)


def run(bot, update, fake):
    asyncio.run(bot.on_chat_member(update, SimpleNamespace(bot=fake)))


def test_join_via_personal_link_is_credited_and_notifies():
    bot, db = make_bot()
    fake = FakeBot()
    run(bot, member_update(User(50, "Ben", False), True, "https://t.me/+alice"), fake)
    assert db.stats(CHAT_ID, INVITER.id).active == 1
    assert fake.sent and fake.sent[0][0] == INVITER.id
    assert "Ben" in fake.sent[0][1]


def test_join_without_link_or_other_chat_is_ignored():
    bot, db = make_bot()
    fake = FakeBot()
    run(bot, member_update(User(50, "Ben", False), True), fake)
    run(bot, member_update(User(51, "Cy", False), True, "https://t.me/+alice", chat_id=-1), fake)
    assert db.stats(CHAT_ID, INVITER.id).total == 0
    assert fake.sent == []


def test_leave_reduces_active_and_notify_can_be_disabled():
    bot, db = make_bot(notify_inviters=False)
    fake = FakeBot()
    ben = User(50, "Ben", False)
    run(bot, member_update(ben, True, "https://t.me/+alice"), fake)
    run(bot, member_update(ben, False), fake)
    s = db.stats(CHAT_ID, INVITER.id)
    assert (s.total, s.active, s.left) == (1, 0, 1)
    assert fake.sent == []


def test_bots_are_not_counted():
    bot, db = make_bot()
    run(bot, member_update(User(60, "SomeBot", True), True, "https://t.me/+alice"), FakeBot())
    assert db.stats(CHAT_ID, INVITER.id).total == 0
