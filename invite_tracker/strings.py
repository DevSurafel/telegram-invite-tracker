"""All user-facing text in one place: Afaan Oromo ("om") and English ("en").

Every key must exist in every language (tests/test_strings.py checks this).
Messages are sent with parse_mode=HTML, so user-supplied values are escaped
by the caller before formatting.
"""

from __future__ import annotations

SUPPORTED = ("om", "en")

STRINGS: dict[str, dict[str, str]] = {
    "om": {
        "welcome": (
            "Baga nagaan dhuftan, {name}! 👋\n\n"
            "Bot kun namoota liinkii keessaniin garee seenan dhugaan lakkaa'a.\n\n"
            "🔗 /mylink - liinkii afeerraa keessan\n"
            "📊 /stats - nama meeqa afeertan\n"
            "🏆 /top - afeertota olaanoo\n"
            "🌐 /language - afaan jijjiiruu"
        ),
        "mylink": (
            "🔗 <b>Liinkii afeerraa keessan:</b>\n{link}\n\n"
            "Liinkii kana hiriyoota keessaniif qoodaa. Namni liinkii kanaan "
            "garee seenu hundi isiniif lakkaa'ama."
        ),
        "stats": (
            "📊 <b>Afeerraa keessan</b>\n"
            "-----------------------\n"
            "👤 {name}\n"
            "👥 Nama afeertan: <b>{total}</b>\n"
            "✅ Amma garee keessa jiran: <b>{active}</b>\n"
            "🚪 Kan bahan: {left}\n"
            "🏅 Sadarkaa: {rank}\n"
            "-----------------------"
        ),
        "no_rank": "-",
        "top_header": "🏆 <b>Afeertota olaanoo</b>\n",
        "top_row": "{pos}. {name} - {active}",
        "top_empty": "Ammaaf namni liinkii afeerraatiin seene hin jiru.",
        "joined_notify": "🎉 {member} liinkii keessaniin garee seene! Amma nama {active} afeertaniittu.",
        "link_error": (
            "❌ Liinkii uumuun hin danda'amne. Botiin garee keessatti bulchaa "
            "(admin) ta'ee hayyama 'Invite users via link' qabaachuu qaba."
        ),
        "not_configured": "⚙️ Bot kun ammaaf garee hin qabu (TARGET_CHAT_ID hin qindoofne).",
        "private_only": "📩 Ajaja kana chaatii dhuunfaa bot kanaa keessatti fayyadamaa.",
        "not_admin": "⛔ Ajajni kun bulchitootaaf qofa.",
        "reset_confirm": "⚠️ Lakkoofsa afeerraa hunda haquuf <code>/reset confirm</code> barreessaa.",
        "reset_done": "✅ Galmeen afeerraa {count} haqameera. Liinkiiwwan hin haqamne.",
        "export_empty": "Ammaaf deetaan hin jiru.",
        "export_caption": "📄 Gabaasa afeerraa",
        "language_set": "✅ Afaan: Afaan Oromoo",
    },
    "en": {
        "welcome": (
            "Welcome, {name}! 👋\n\n"
            "This bot counts the real people who join the group through your link.\n\n"
            "🔗 /mylink - your personal invite link\n"
            "📊 /stats - how many people you invited\n"
            "🏆 /top - leaderboard\n"
            "🌐 /language - switch language"
        ),
        "mylink": (
            "🔗 <b>Your invite link:</b>\n{link}\n\n"
            "Share it with friends. Everyone who joins through this link is "
            "credited to you."
        ),
        "stats": (
            "📊 <b>Your invites</b>\n"
            "-----------------------\n"
            "👤 {name}\n"
            "👥 Invited: <b>{total}</b>\n"
            "✅ Still in the group: <b>{active}</b>\n"
            "🚪 Left: {left}\n"
            "🏅 Rank: {rank}\n"
            "-----------------------"
        ),
        "no_rank": "-",
        "top_header": "🏆 <b>Top inviters</b>\n",
        "top_row": "{pos}. {name} - {active}",
        "top_empty": "Nobody has joined through an invite link yet.",
        "joined_notify": "🎉 {member} joined through your link! You now have {active} active invites.",
        "link_error": (
            "❌ Could not create a link. The bot must be an admin of the group "
            "with the 'Invite users via link' permission."
        ),
        "not_configured": "⚙️ This bot has no target group yet (TARGET_CHAT_ID is not set).",
        "private_only": "📩 Please use this command in a private chat with the bot.",
        "not_admin": "⛔ This command is for admins only.",
        "reset_confirm": "⚠️ Send <code>/reset confirm</code> to delete all invite credits.",
        "reset_done": "✅ Deleted {count} invite records. Invite links were kept.",
        "export_empty": "No data yet.",
        "export_caption": "📄 Invite report",
        "language_set": "✅ Language: English",
    },
}


def t(key: str, lang: str = "om", **kwargs: object) -> str:
    """Return the string ``key`` in ``lang`` (falling back to Oromo), formatted."""
    table = STRINGS.get(lang) or STRINGS["om"]
    template = table.get(key) or STRINGS["om"][key]
    return template.format(**kwargs) if kwargs else template
