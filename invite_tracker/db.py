"""SQLite storage for users, personal invite links and attributed joins.

Attribution rules:

* A join counts for the owner of the invite link the member used.
* A member is credited at most once per chat: if they leave and later rejoin
  (with any link) the original inviter keeps the credit and the member is
  simply marked as active again. This stops leave/rejoin farming.
* People who join through their own link are not counted.
"""

from __future__ import annotations

import csv
import io
import sqlite3
import time
from dataclasses import dataclass
from typing import Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id     INTEGER PRIMARY KEY,
    first_name  TEXT NOT NULL DEFAULT '',
    username    TEXT,
    lang        TEXT,
    created_at  INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS invite_links (
    chat_id     INTEGER NOT NULL,
    user_id     INTEGER NOT NULL,
    link        TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    created_at  INTEGER NOT NULL,
    PRIMARY KEY (chat_id, user_id)
);

CREATE TABLE IF NOT EXISTS joins (
    chat_id     INTEGER NOT NULL,
    member_id   INTEGER NOT NULL,
    inviter_id  INTEGER NOT NULL,
    member_name TEXT NOT NULL DEFAULT '',
    joined_at   INTEGER NOT NULL,
    left_at     INTEGER,
    PRIMARY KEY (chat_id, member_id)
);

CREATE INDEX IF NOT EXISTS idx_joins_inviter ON joins (chat_id, inviter_id);
"""


@dataclass(frozen=True)
class InviterStats:
    user_id: int
    total: int  # everyone ever credited to this inviter
    active: int  # credited members still in the chat
    left: int  # credited members who left

    @property
    def net(self) -> int:
        return self.active


@dataclass(frozen=True)
class LeaderboardRow:
    user_id: int
    first_name: str
    username: Optional[str]
    active: int
    total: int


class InviteDB:
    def __init__(self, path: str = "invites.db") -> None:
        self.path = path
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        if path != ":memory:":
            self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    # ------------------------------------------------------------------ users
    def upsert_user(
        self, user_id: int, first_name: str, username: Optional[str] = None
    ) -> None:
        self.conn.execute(
            """
            INSERT INTO users (user_id, first_name, username, created_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                first_name = excluded.first_name,
                username = excluded.username
            """,
            (user_id, first_name or "", username, int(time.time())),
        )
        self.conn.commit()

    def get_lang(self, user_id: int) -> Optional[str]:
        row = self.conn.execute(
            "SELECT lang FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()
        return row["lang"] if row else None

    def set_lang(self, user_id: int, lang: str) -> None:
        self.conn.execute(
            """
            INSERT INTO users (user_id, lang, created_at) VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET lang = excluded.lang
            """,
            (user_id, lang, int(time.time())),
        )
        self.conn.commit()

    # ------------------------------------------------------------ invite links
    def get_link(self, chat_id: int, user_id: int) -> Optional[str]:
        row = self.conn.execute(
            "SELECT link FROM invite_links WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        ).fetchone()
        return row["link"] if row else None

    def save_link(self, chat_id: int, user_id: int, link: str, name: str) -> None:
        self.conn.execute(
            """
            INSERT INTO invite_links (chat_id, user_id, link, name, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(chat_id, user_id) DO UPDATE SET
                link = excluded.link, name = excluded.name
            """,
            (chat_id, user_id, link, name, int(time.time())),
        )
        self.conn.commit()

    def owner_of_link(
        self, chat_id: int, link: Optional[str], name: Optional[str] = None
    ) -> Optional[int]:
        """Return the user who owns an invite link, matching by URL then by name."""
        if link:
            row = self.conn.execute(
                "SELECT user_id FROM invite_links WHERE chat_id = ? AND link = ?",
                (chat_id, link),
            ).fetchone()
            if row:
                return row["user_id"]
        if name:
            row = self.conn.execute(
                "SELECT user_id FROM invite_links WHERE chat_id = ? AND name = ?",
                (chat_id, name),
            ).fetchone()
            if row:
                return row["user_id"]
        return None

    # ------------------------------------------------------------------ joins
    def record_join(
        self,
        chat_id: int,
        member_id: int,
        inviter_id: Optional[int],
        member_name: str = "",
        now: Optional[int] = None,
    ) -> bool:
        """Record that ``member_id`` joined ``chat_id``.

        Returns True only when this join produced a *new* credit for the inviter.
        A rejoin of a member we already know just clears ``left_at``.
        """
        now = int(time.time()) if now is None else now
        existing = self.conn.execute(
            "SELECT inviter_id FROM joins WHERE chat_id = ? AND member_id = ?",
            (chat_id, member_id),
        ).fetchone()
        if existing:
            self.conn.execute(
                "UPDATE joins SET left_at = NULL WHERE chat_id = ? AND member_id = ?",
                (chat_id, member_id),
            )
            self.conn.commit()
            return False
        if inviter_id is None or inviter_id == member_id:
            return False
        self.conn.execute(
            """
            INSERT INTO joins (chat_id, member_id, inviter_id, member_name, joined_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (chat_id, member_id, inviter_id, member_name or "", now),
        )
        self.conn.commit()
        return True

    def record_leave(
        self, chat_id: int, member_id: int, now: Optional[int] = None
    ) -> Optional[int]:
        """Mark a credited member as gone. Returns the inviter id, if any."""
        now = int(time.time()) if now is None else now
        row = self.conn.execute(
            "SELECT inviter_id FROM joins WHERE chat_id = ? AND member_id = ? AND left_at IS NULL",
            (chat_id, member_id),
        ).fetchone()
        if not row:
            return None
        self.conn.execute(
            "UPDATE joins SET left_at = ? WHERE chat_id = ? AND member_id = ?",
            (now, chat_id, member_id),
        )
        self.conn.commit()
        return row["inviter_id"]

    # ------------------------------------------------------------------ stats
    def stats(self, chat_id: int, user_id: int) -> InviterStats:
        row = self.conn.execute(
            """
            SELECT COUNT(*) AS total,
                   COALESCE(SUM(CASE WHEN left_at IS NULL THEN 1 ELSE 0 END), 0) AS active
            FROM joins WHERE chat_id = ? AND inviter_id = ?
            """,
            (chat_id, user_id),
        ).fetchone()
        total, active = row["total"], row["active"]
        return InviterStats(user_id, total, active, total - active)

    def leaderboard(self, chat_id: int, limit: int = 10) -> list[LeaderboardRow]:
        rows = self.conn.execute(
            """
            SELECT j.inviter_id AS user_id,
                   COALESCE(u.first_name, '') AS first_name,
                   u.username AS username,
                   SUM(CASE WHEN j.left_at IS NULL THEN 1 ELSE 0 END) AS active,
                   COUNT(*) AS total
            FROM joins j LEFT JOIN users u ON u.user_id = j.inviter_id
            WHERE j.chat_id = ?
            GROUP BY j.inviter_id
            HAVING active > 0
            ORDER BY active DESC, total DESC, MIN(j.joined_at) ASC
            LIMIT ?
            """,
            (chat_id, limit),
        ).fetchall()
        return [
            LeaderboardRow(r["user_id"], r["first_name"], r["username"], r["active"], r["total"])
            for r in rows
        ]

    def rank(self, chat_id: int, user_id: int) -> Optional[int]:
        """1-based position of ``user_id`` by active invites, or None if zero."""
        mine = self.stats(chat_id, user_id).active
        if mine == 0:
            return None
        row = self.conn.execute(
            """
            SELECT COUNT(*) AS ahead FROM (
                SELECT inviter_id,
                       SUM(CASE WHEN left_at IS NULL THEN 1 ELSE 0 END) AS active
                FROM joins WHERE chat_id = ? GROUP BY inviter_id
            ) WHERE active > ?
            """,
            (chat_id, mine),
        ).fetchone()
        return row["ahead"] + 1

    # ------------------------------------------------------------------ admin
    def export_csv(self, chat_id: int) -> str:
        """CSV with one row per inviter who has a link or at least one credit."""
        rows = self.conn.execute(
            """
            SELECT l.user_id AS user_id FROM invite_links l WHERE l.chat_id = ?
            UNION
            SELECT j.inviter_id FROM joins j WHERE j.chat_id = ?
            """,
            (chat_id, chat_id),
        ).fetchall()
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            ["user_id", "first_name", "username", "invite_link", "total", "active", "left"]
        )
        data = []
        for r in rows:
            uid = r["user_id"]
            user = self.conn.execute(
                "SELECT first_name, username FROM users WHERE user_id = ?", (uid,)
            ).fetchone()
            s = self.stats(chat_id, uid)
            data.append(
                [
                    uid,
                    user["first_name"] if user else "",
                    (user["username"] or "") if user else "",
                    self.get_link(chat_id, uid) or "",
                    s.total,
                    s.active,
                    s.left,
                ]
            )
        data.sort(key=lambda row: (-row[5], -row[4], row[0]))
        writer.writerows(data)
        return buf.getvalue()

    def reset(self, chat_id: int) -> int:
        """Delete all join credits for a chat. Invite links are kept."""
        cur = self.conn.execute("DELETE FROM joins WHERE chat_id = ?", (chat_id,))
        self.conn.commit()
        return cur.rowcount
