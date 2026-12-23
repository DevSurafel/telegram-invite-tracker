"""Pure helpers that decide whether a chat_member update is a join or a leave."""

from __future__ import annotations

from typing import Literal, Optional

MEMBER_STATUSES = {"creator", "owner", "administrator", "member"}
GONE_STATUSES = {"left", "kicked", "banned"}

Change = Optional[Literal["join", "leave"]]


def is_in_chat(status: str, is_member: Optional[bool] = None) -> bool:
    """True if a ChatMember status means the user is inside the chat.

    A "restricted" user may or may not be a member; Telegram tells us with
    ``is_member``.
    """
    if status in MEMBER_STATUSES:
        return True
    if status == "restricted":
        return bool(is_member)
    return False


def membership_change(
    old_status: str,
    new_status: str,
    old_is_member: Optional[bool] = None,
    new_is_member: Optional[bool] = None,
) -> Change:
    was = is_in_chat(old_status, old_is_member)
    now = is_in_chat(new_status, new_is_member)
    if not was and now:
        return "join"
    if was and not now:
        return "leave"
    return None


def link_name_for(user_id: int) -> str:
    """Name given to a user's personal invite link (Telegram limit: 32 chars)."""
    return f"inv-{user_id}"
