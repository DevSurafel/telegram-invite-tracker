import string

import pytest

from invite_tracker.config import Config, parse_admin_ids
from invite_tracker.membership import is_in_chat, link_name_for, membership_change
from invite_tracker.strings import STRINGS, SUPPORTED, t


@pytest.mark.parametrize(
    "old,new,old_m,new_m,expected",
    [
        ("left", "member", None, None, "join"),
        ("kicked", "member", None, None, "join"),
        ("left", "restricted", None, True, "join"),
        ("member", "left", None, None, "leave"),
        ("member", "kicked", None, None, "leave"),
        ("restricted", "left", True, None, "leave"),
        ("member", "administrator", None, None, None),
        ("member", "restricted", None, True, None),
        ("left", "restricted", None, False, None),
        ("left", "kicked", None, None, None),
    ],
)
def test_membership_change(old, new, old_m, new_m, expected):
    assert membership_change(old, new, old_m, new_m) == expected


def test_is_in_chat():
    assert is_in_chat("owner") and is_in_chat("creator") and is_in_chat("administrator")
    assert not is_in_chat("left")
    assert not is_in_chat("restricted", False)


def test_link_name_fits_telegram_limit():
    assert link_name_for(123) == "inv-123"
    assert len(link_name_for(10**15)) <= 32


def _fields(template):
    return {f for _, f, _, _ in string.Formatter().parse(template) if f}


def test_every_string_exists_in_every_language_with_same_placeholders():
    keys = set(STRINGS["om"])
    for lang in SUPPORTED:
        assert set(STRINGS[lang]) == keys, lang
        for key in keys:
            assert _fields(STRINGS[lang][key]) == _fields(STRINGS["om"][key]), (lang, key)


def test_no_money_claims_left():
    text = " ".join(v for table in STRINGS.values() for v in table.values()).lower()
    for word in ("etb", "birr", "balance", "withdraw", "baafachuu", "prize"):
        assert word not in text


def test_t_formats_and_falls_back():
    assert "Ada" in t("welcome", "en", name="Ada")
    assert t("not_admin", "xx") == STRINGS["om"]["not_admin"]


def test_parse_admin_ids():
    assert parse_admin_ids(None) == frozenset()
    assert parse_admin_ids("1, 2;3,") == {1, 2, 3}
    with pytest.raises(ValueError):
        parse_admin_ids("abc")


def test_config_from_env():
    cfg = Config.from_env(
        {
            "TELEGRAM_BOT_TOKEN": "x",
            "TARGET_CHAT_ID": "-100123",
            "ADMIN_IDS": "5,6",
            "DEFAULT_LANGUAGE": "EN",
            "NOTIFY_INVITERS": "false",
        }
    )
    assert cfg.target_chat_id == -100123
    assert cfg.admin_ids == {5, 6}
    assert cfg.default_language == "en"
    assert cfg.notify_inviters is False
    assert cfg.database_path == "invites.db"
    with pytest.raises(ValueError):
        Config.from_env({})
    with pytest.raises(ValueError):
        Config.from_env({"TELEGRAM_BOT_TOKEN": "x", "DEFAULT_LANGUAGE": "fr"})
