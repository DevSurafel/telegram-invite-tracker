"""Configuration loaded from environment variables (see .env.example)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Optional

from .strings import SUPPORTED


def parse_admin_ids(raw: Optional[str]) -> frozenset[int]:
    """Parse "123, 456" into {123, 456}; invalid entries raise ValueError."""
    if not raw:
        return frozenset()
    return frozenset(int(part) for part in raw.replace(";", ",").split(",") if part.strip())


def _bool(raw: Optional[str], default: bool) -> bool:
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Config:
    token: str
    target_chat_id: Optional[int]
    admin_ids: frozenset[int] = field(default_factory=frozenset)
    database_path: str = "invites.db"
    default_language: str = "om"
    notify_inviters: bool = True
    leaderboard_size: int = 10

    @classmethod
    def from_env(cls, env: Optional[dict[str, str]] = None) -> "Config":
        env = dict(os.environ) if env is None else env
        token = env.get("TELEGRAM_BOT_TOKEN", "").strip()
        if not token:
            raise ValueError("TELEGRAM_BOT_TOKEN is not set")
        chat = env.get("TARGET_CHAT_ID", "").strip()
        lang = env.get("DEFAULT_LANGUAGE", "om").strip().lower() or "om"
        if lang not in SUPPORTED:
            raise ValueError(f"DEFAULT_LANGUAGE must be one of {SUPPORTED}")
        return cls(
            token=token,
            target_chat_id=int(chat) if chat else None,
            admin_ids=parse_admin_ids(env.get("ADMIN_IDS")),
            database_path=env.get("DATABASE_PATH", "invites.db").strip() or "invites.db",
            default_language=lang,
            notify_inviters=_bool(env.get("NOTIFY_INVITERS"), True),
            leaderboard_size=int(env.get("LEADERBOARD_SIZE", "10") or 10),
        )
