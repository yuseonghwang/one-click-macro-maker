"""전역 단축키 관리 테스트."""
from __future__ import annotations

import pytest

from core.hotkey_manager import (
    HotkeyError,
    HotkeyManager,
    default_hotkeys,
    find_conflicts,
    format_hotkey,
    hotkey_display,
    normalize_hotkey,
    parse_hotkey,
)
from models.config import DEFAULT_HOTKEYS, HOTKEY_ORDER, HotkeySettings


def test_default_hotkeys_match_spec():
    hk = default_hotkeys()
    assert hk == {
        "record_start": "f6",
        "record_stop": "f7",
        "play": "f8",
        "pause": "f9",
        "stop": "f10",
        "emergency_stop": "esc",
        "privacy_toggle": "f12",
    }
    assert find_conflicts(hk) == []


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("F6", "f6"),
        ("esc", "esc"),
        ("Escape", "esc"),
        ("Ctrl+F8", "ctrl+f8"),
        ("shift + ctrl + a", "ctrl+shift+a"),
        ("alt+enter", "alt+enter"),
        ("win+space", "win+space"),
    ],
)
def test_normalize_hotkey(raw, expected):
    assert normalize_hotkey(raw) == expected


def test_parse_hotkey_returns_mods_and_key():
    mods, key = parse_hotkey("shift+ctrl+f9")
    assert mods == ("ctrl", "shift")
    assert key == "f9"


@pytest.mark.parametrize("bad", ["", "   ", "a", "ctrl+a+b", "ctrl", "hyper+f8", "f0", "notakey"])
def test_invalid_hotkeys_raise(bad):
    with pytest.raises(HotkeyError):
        parse_hotkey(bad)


def test_find_conflicts_reports_duplicates_and_invalid():
    mapping = dict(DEFAULT_HOTKEYS)
    mapping["play"] = "f6"   # record_start와 겹침
    problems = find_conflicts(mapping)
    assert any("겹칩니다" in p for p in problems)
    mapping = dict(DEFAULT_HOTKEYS)
    mapping["stop"] = "q"    # 수정자 없는 단독 문자 → 불가
    problems = find_conflicts(mapping)
    assert any("F1~F24" in p for p in problems)


def test_hotkey_display_korean_friendly():
    assert hotkey_display("f6") == "F6"
    assert hotkey_display("esc") == "Esc"
    assert hotkey_display("ctrl+f8") == "Ctrl + F8"
    assert hotkey_display("alt+shift+pageup") == "Alt + Shift + Page Up"
    assert hotkey_display("ctrl+c") == "Ctrl + C"
    assert hotkey_display("invalid!!") == "invalid!!"


def test_format_hotkey_orders_modifiers():
    assert format_hotkey(["win", "shift", "ctrl"], "f8") == "ctrl+shift+win+f8"


def test_handle_key_single_key_triggers():
    mgr = HotkeyManager()
    assert mgr.handle_key("f6", True) == ["record_start"]
    assert mgr.handle_key("f6", False) == []
    assert mgr.handle_key("f8", True) == ["play"]
    assert mgr.handle_key("f9", True) == ["pause"]
    assert mgr.handle_key("f10", True) == ["stop"]
    assert mgr.handle_key("esc", True) == ["emergency_stop"]
    assert mgr.handle_key("f12", True) == ["privacy_toggle"]
    assert mgr.handle_key("a", True) == []


def test_single_key_not_triggered_with_modifier_held():
    mgr = HotkeyManager()
    mgr.handle_key("ctrl", True)
    assert mgr.handle_key("f8", True) == []
    mgr.handle_key("ctrl", False)
    assert mgr.handle_key("f8", True) == ["play"]


def test_modifier_combo_binding():
    settings = HotkeySettings()
    settings.play = "ctrl+f8"
    mgr = HotkeyManager(settings)
    assert mgr.handle_key("f8", True) == []
    mgr.handle_key("ctrl", True)
    assert mgr.handle_key("f8", True) == ["play"]
    mgr.handle_key("ctrl", False)
    assert mgr.handle_key("f8", True) == []


def test_explicit_modifiers_argument():
    settings = HotkeySettings()
    settings.play = "ctrl+f8"
    mgr = HotkeyManager(settings)
    assert mgr.handle_key("f8", True, modifiers_held=["ctrl"]) == ["play"]


def test_single_keys_for_recording_exclusion():
    mgr = HotkeyManager()
    assert mgr.single_keys() == {"f6", "f7", "f8", "f9", "f10", "esc", "f12"}
    settings = HotkeySettings()
    settings.play = "ctrl+f8"
    mgr2 = HotkeyManager(settings)
    assert "f8" not in mgr2.single_keys()


def test_disabled_hotkeys_do_not_trigger():
    settings = HotkeySettings(enabled=False)
    mgr = HotkeyManager(settings)
    assert mgr.handle_key("f6", True) == []


def test_set_hotkeys_updates_bindings():
    mgr = HotkeyManager()
    mapping = mgr.mapping()
    mapping["play"] = "f1"
    mgr.set_hotkeys(mapping)
    assert mgr.handle_key("f1", True) == ["play"]
    assert mgr.handle_key("f8", True) == []


def test_start_without_pynput_returns_false():
    try:
        import pynput  # noqa: F401
        has_pynput = True
    except Exception:
        has_pynput = False
    mgr = HotkeyManager()
    fired: list[str] = []
    ok = mgr.start(fired.append)
    if has_pynput:
        assert ok in (True, False)
        mgr.stop()
    else:
        assert ok is False
        assert mgr.is_listening is False


def test_hotkey_order_covers_defaults():
    assert set(HOTKEY_ORDER) == set(DEFAULT_HOTKEYS.keys())
