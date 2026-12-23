"""Telegram handlers. Business logic lives in db.py / membership.py."""

from __future__ import annotations

import html
import io
import logging
from datetime import datetime, timezone

from telegram import Update, User
from telegram.constants import ChatType, ParseMode
from telegram.error import Forbidden, TelegramError
from telegram.ext import (
    Application,
    ChatMemberHandler,
    CommandHandler,
    ContextTypes,
)

from .config import Config
from .db import InviteDB
from .membership import link_name_for, membership_change
from .strings import SUPPORTED, t

logger = logging.getLogger(__name__)


def display_name(first_name: str, username: str | None) -> str:
    if username:
        return f"@{username}"
    return first_name or "?"


class InviteTrackerBot:
    def __init__(self, config: Config, db: InviteDB) -> None:
        self.config = config
        self.db = db

    # ---------------------------------------------------------------- helpers
    def lang_for(self, user: User | None) -> str:
        if user is None:
            return self.config.default_language
        stored = self.db.get_lang(user.id)
        return stored if stored in SUPPORTED else self.config.default_language

    def remember(self, user: User | None) -> None:
        if user is not None and not user.is_bot:
            self.db.upsert_user(user.id, user.first_name, user.username)

    def is_admin(self, user: User | None) -> bool:
        return user is not None and user.id in self.config.admin_ids

    async def reply(self, update: Update, key: str, **kwargs: object) -> None:
        lang = self.lang_for(update.effective_user)
        await update.effective_message.reply_text(
            t(key, lang, **kwargs),
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )

    # --------------------------------------------------------------- commands
    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        user = update.effective_user
        self.remember(user)
        await self.reply(update, "welcome", name=html.escape(user.first_name if user else ""))

    async def mylink(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        user = update.effective_user
        self.remember(user)
        if update.effective_chat.type != ChatType.PRIVATE:
            await self.reply(update, "private_only")
            return
        chat_id = self.config.target_chat_id
        if chat_id is None:
            await self.reply(update, "not_configured")
            return

        link = self.db.get_link(chat_id, user.id)
        if link is None:
            name = link_name_for(user.id)
            try:
                invite = await context.bot.create_chat_invite_link(chat_id=chat_id, name=name)
            except TelegramError as exc:
                logger.warning("create_chat_invite_link failed for %s: %s", user.id, exc)
                await self.reply(update, "link_error")
                return
            link = invite.invite_link
            self.db.save_link(chat_id, user.id, link, name)
        await self.reply(update, "mylink", link=html.escape(link))

    async def stats(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        user = update.effective_user
        self.remember(user)
        chat_id = self.config.target_chat_id
        if chat_id is None:
            await self.reply(update, "not_configured")
            return
        lang = self.lang_for(user)
        s = self.db.stats(chat_id, user.id)
        rank = self.db.rank(chat_id, user.id)
        await self.reply(
            update,
            "stats",
            name=html.escape(user.first_name),
            total=s.total,
            active=s.active,
            left=s.left,
            rank=f"#{rank}" if rank else t("no_rank", lang),
        )

    async def top(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        self.remember(update.effective_user)
        chat_id = self.config.target_chat_id
        if chat_id is None:
            await self.reply(update, "not_configured")
            return
        lang = self.lang_for(update.effective_user)
        rows = self.db.leaderboard(chat_id, self.config.leaderboard_size)
        if not rows:
            await self.reply(update, "top_empty")
            return
        medals = {1: "🥇", 2: "🥈", 3: "🥉"}
        lines = [t("top_header", lang)]
        for pos, row in enumerate(rows, start=1):
            lines.append(
                t(
                    "top_row",
                    lang,
                    pos=medals.get(pos, str(pos)),
                    name=html.escape(display_name(row.first_name, row.username)),
                    active=row.active,
                )
            )
        await update.effective_message.reply_text(
            "\n".join(lines), parse_mode=ParseMode.HTML, disable_web_page_preview=True
        )

    async def language(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        user = update.effective_user
        self.remember(user)
        if context.args and context.args[0].lower() in SUPPORTED:
            new = context.args[0].lower()
        else:  # toggle
            new = "en" if self.lang_for(user) == "om" else "om"
        self.db.set_lang(user.id, new)
        await self.reply(update, "language_set")

    # ------------------------------------------------------------ admin only
    async def export(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self.is_admin(update.effective_user):
            await self.reply(update, "not_admin")
            return
        chat_id = self.config.target_chat_id
        if chat_id is None:
            await self.reply(update, "not_configured")
            return
        data = self.db.export_csv(chat_id)
        if data.count("\n") <= 1:
            await self.reply(update, "export_empty")
            return
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
        await update.effective_message.reply_document(
            document=io.BytesIO(data.encode("utf-8")),
            filename=f"invites-{stamp}.csv",
            caption=t("export_caption", self.lang_for(update.effective_user)),
        )

    async def reset(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self.is_admin(update.effective_user):
            await self.reply(update, "not_admin")
            return
        chat_id = self.config.target_chat_id
        if chat_id is None:
            await self.reply(update, "not_configured")
            return
        if not context.args or context.args[0].lower() != "confirm":
            await self.reply(update, "reset_confirm")
            return
        count = self.db.reset(chat_id)
        logger.info("Admin %s reset %d invite records", update.effective_user.id, count)
        await self.reply(update, "reset_done", count=count)

    # ------------------------------------------------------- member updates
    async def on_chat_member(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        cmu = update.chat_member
        if cmu is None:
            return
        chat_id = cmu.chat.id
        if self.config.target_chat_id is not None and chat_id != self.config.target_chat_id:
            return
        old, new = cmu.old_chat_member, cmu.new_chat_member
        member = new.user
        if member.is_bot:
            return
        change = membership_change(
            old.status,
            new.status,
            getattr(old, "is_member", None),
            getattr(new, "is_member", None),
        )
        if change == "join":
            inviter_id = None
            if cmu.invite_link is not None:
                inviter_id = self.db.owner_of_link(
                    chat_id, cmu.invite_link.invite_link, cmu.invite_link.name
                )
            credited = self.db.record_join(chat_id, member.id, inviter_id, member.full_name)
            if credited:
                logger.info("Member %s joined via link of %s", member.id, inviter_id)
                await self._notify_inviter(context, chat_id, inviter_id, member)
        elif change == "leave":
            inviter_id = self.db.record_leave(chat_id, member.id)
            if inviter_id is not None:
                logger.info("Member %s (invited by %s) left", member.id, inviter_id)

    async def _notify_inviter(
        self, context: ContextTypes.DEFAULT_TYPE, chat_id: int, inviter_id: int, member: User
    ) -> None:
        if not self.config.notify_inviters:
            return
        lang = self.db.get_lang(inviter_id) or self.config.default_language
        active = self.db.stats(chat_id, inviter_id).active
        try:
            await context.bot.send_message(
                chat_id=inviter_id,
                text=t(
                    "joined_notify",
                    lang,
                    member=html.escape(display_name(member.first_name, member.username)),
                    active=active,
                ),
                parse_mode=ParseMode.HTML,
            )
        except Forbidden:
            pass  # the inviter never started the bot or blocked it
        except TelegramError as exc:
            logger.warning("Could not notify %s: %s", inviter_id, exc)

    # ----------------------------------------------------------------- wiring
    def register(self, app: Application) -> None:
        app.add_handler(CommandHandler("start", self.start))
        app.add_handler(CommandHandler("mylink", self.mylink))
        app.add_handler(CommandHandler("stats", self.stats))
        app.add_handler(CommandHandler("top", self.top))
        app.add_handler(CommandHandler("language", self.language))
        app.add_handler(CommandHandler("export", self.export))
        app.add_handler(CommandHandler("reset", self.reset))
        app.add_handler(ChatMemberHandler(self.on_chat_member, ChatMemberHandler.CHAT_MEMBER))
