# Telegram Invite Tracker

**A Telegram bot that gives every member a personal invite link and counts the real people who join a group or channel through it.**

[![CI](https://github.com/DevSurafel/telegram-invite-tracker/actions/workflows/ci.yml/badge.svg)](https://github.com/DevSurafel/telegram-invite-tracker/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![python-telegram-bot](https://img.shields.io/badge/python--telegram--bot-21%2B-26A5E4?logo=telegram&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-storage-003B57?logo=sqlite&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

---

## Overview

Community admins often want to know who is actually bringing new people in. This bot answers that with data Telegram itself provides:

1. A user sends `/mylink` and gets a personal invite link to your group or channel.
2. When someone joins through that link, Telegram sends the bot a `chat_member` update that includes the invite link used.
3. The bot credits the join to the link owner, stores it in SQLite, and (optionally) sends the inviter a short "someone joined" message.
4. If the member later leaves, the bot records that too, so stats show both **total** and **still in the group**.

Nothing is typed in by users and nothing is estimated: every number comes from a real join event.

The interface is bilingual: **Afaan Oromoo** (default) and **English**, switchable per user with `/language`.

## Features

- **Personal invite links** created with `createChatInviteLink`, one per user, named `inv-<user_id>` and reused on every `/mylink`.
- **Real join attribution** through `ChatMemberHandler`; joins without a tracked link, bots and self-invites are ignored.
- **Net invites**: leaves are tracked, `/stats` shows total, active and left.
- **Anti-farming**: a member is credited once per chat. Leaving and rejoining (even through another person's link) does not create a second credit.
- **Leaderboard** with `/top`, ranked by active invites.
- **Admin tools**: `/export` sends a CSV report, `/reset confirm` clears all credits (links are kept). Admins are set with `ADMIN_IDS`.
- **Inviter notifications** when someone joins through their link (can be turned off).
- **Persistent SQLite storage**, safe to mount as a Docker volume.
- **Bilingual strings in one file** (`invite_tracker/strings.py`), with a test that keeps both languages in sync.
- **Tests and CI**: pytest suite covering the database, attribution rules and the handler, run on GitHub Actions.

## How it works

```mermaid
sequenceDiagram
    participant U as Inviter
    participant B as Bot
    participant T as Telegram
    participant F as Friend
    participant D as SQLite

    U->>B: /mylink
    B->>T: createChatInviteLink(name="inv-ID")
    T-->>B: https://t.me/+abc...
    B->>D: save link -> owner
    B-->>U: your personal link
    U->>F: shares link
    F->>T: joins the group via link
    T-->>B: chat_member update (invite_link)
    B->>D: owner_of_link() + record_join()
    B-->>U: "Friend joined through your link"
```

| Event | Effect |
|---|---|
| New member joins via a tracked link | +1 total, +1 active for the link owner |
| Same member leaves | active -1, left +1 |
| Same member rejoins (any link) | active +1 again for the original inviter, no new credit |
| Join via a link the bot did not create, or no link | ignored |
| User joins with their own link, or a bot joins | ignored |

## Requirements

- Python 3.10+
- A bot token from [@BotFather](https://t.me/BotFather)
- **The bot must be an administrator of the group or channel** with the *Invite users via link* permission. Telegram only sends `chat_member` updates to bots that are admins, and only admins can create invite links. Without this, `/mylink` shows an error and no joins are counted.

To find `TARGET_CHAT_ID`, add the bot to the group, send a message there and open `https://api.telegram.org/bot<TOKEN>/getUpdates`, or forward a group message to a bot such as @RawDataBot. Supergroup and channel IDs start with `-100`.

## Setup

```bash
git clone https://github.com/DevSurafel/telegram-invite-tracker.git
cd telegram-invite-tracker
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then edit .env
python bot.py
```

### Environment variables

| Variable | Required | Description |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | yes | Token from @BotFather |
| `TARGET_CHAT_ID` | yes | ID of the group/channel to track |
| `ADMIN_IDS` | for admin commands | Comma-separated Telegram user IDs allowed to use `/export` and `/reset` |
| `DATABASE_PATH` | no | SQLite file, default `invites.db` |
| `DEFAULT_LANGUAGE` | no | `om` (default) or `en` |
| `NOTIFY_INVITERS` | no | `true` (default) / `false` |
| `LEADERBOARD_SIZE` | no | Rows shown by `/top`, default `10` |

## Commands

| Command | Who | Description |
|---|---|---|
| `/start` | everyone | Welcome message and command list |
| `/mylink` | everyone (private chat) | Get or reuse your personal invite link |
| `/stats` | everyone | Your total, active and left invites plus your rank |
| `/top` | everyone | Leaderboard by active invites |
| `/language [om\|en]` | everyone | Switch language (no argument toggles) |
| `/export` | admins | CSV with `user_id, first_name, username, invite_link, total, active, left` |
| `/reset confirm` | admins | Delete all invite credits for the tracked chat |

## Deployment

**Docker**

```bash
docker build -t invite-tracker .
docker run -d --name invite-tracker --env-file .env -v invite-data:/data invite-tracker
```

The image runs as a non-root user and stores the database at `/data/invites.db`.

**Heroku / Railway style platforms**

The `Procfile` declares a `worker` process (`python bot.py`). The bot uses long polling, so it does not need a web port. On platforms with an ephemeral filesystem, point `DATABASE_PATH` at a persistent volume or the counts will reset on redeploy.

## Project structure

```
.
├── bot.py                    # entry point: config, DB, polling
├── invite_tracker/
│   ├── config.py             # env var parsing (ADMIN_IDS, TARGET_CHAT_ID, ...)
│   ├── db.py                 # SQLite schema, attribution, stats, CSV export
│   ├── handlers.py           # Telegram command and chat_member handlers
│   ├── membership.py         # pure join/leave detection helpers
│   └── strings.py            # Afaan Oromoo + English messages
├── tests/                    # pytest suite
├── .github/workflows/ci.yml  # GitHub Actions: compile + tests
├── .env.example
├── Dockerfile
├── Procfile
└── requirements.txt
```

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

The suite covers link lookup, single crediting, self-invites, leave/rejoin handling, leaderboard and rank, per-chat isolation, CSV export, config parsing, string completeness, and the `chat_member` handler fed with real `python-telegram-bot` objects.

## Roadmap

- Multiple tracked chats per bot instance
- Time-boxed contests (leaderboard for a date range)
- Optional webhook mode

## License

[MIT](LICENSE) © Surafel Diriba

## Author

**Surafel Diriba**
- GitHub: [@DevSurafel](https://github.com/DevSurafel)
- Portfolio: [devsurafel.github.io](https://devsurafel.github.io/?utm_source=telegram-invite-tracker)
