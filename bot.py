"""Entry point: python bot.py"""

from __future__ import annotations

import logging
import sys

from dotenv import load_dotenv
from telegram import BotCommand, Update
from telegram.ext import Application

from invite_tracker.config import Config
from invite_tracker.db import InviteDB
from invite_tracker.handlers import InviteTrackerBot

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("invite_tracker")


async def _post_init(app: Application) -> None:
    await app.bot.set_my_commands(
        [
            BotCommand("start", "Start / Jalqabi"),
            BotCommand("mylink", "My invite link / Liinkii koo"),
            BotCommand("stats", "My invites / Afeerraa koo"),
            BotCommand("top", "Leaderboard / Afeertota olaanoo"),
            BotCommand("language", "Afaan Oromoo / English"),
        ]
    )


def main() -> int:
    load_dotenv()
    try:
        config = Config.from_env()
    except ValueError as exc:
        logger.error("Configuration error: %s", exc)
        return 1
    if config.target_chat_id is None:
        logger.warning("TARGET_CHAT_ID is not set: /mylink, /stats and /top will not work.")
    if not config.admin_ids:
        logger.warning("ADMIN_IDS is empty: /export and /reset are disabled.")

    db = InviteDB(config.database_path)
    bot = InviteTrackerBot(config, db)
    app = Application.builder().token(config.token).post_init(_post_init).build()
    bot.register(app)

    logger.info("Bot started; tracking chat %s", config.target_chat_id)
    # chat_member updates are only delivered when explicitly requested.
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)
    db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
