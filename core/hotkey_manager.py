"""전역 단축키 관리.

- 단축키 문자열('f6', 'esc', 'ctrl+f8') 파싱·정규화
- 중복/잘못된 단축키 검사
- pynput 전역 키보드 리스너로 창이 비활성화되어 있어도 동작
- pynput 이 없는 환경(헤드리스 테스트 등)에서는 리스너 없이 규칙만 검사
"""
from __future__ import annotations

from typing import Callable, Iterable

from models.action import key_display as _key_display
from models.config import DEFAULT_HOTKEYS, HOTKEY_ACTION_LABELS, HOTKEY_ORDER, HotkeySettings

from .keyboard_recorder import MODIFIER_KEYS, SPECIAL_ALIASES, normalize_key_token

#: 수정자 없이 단독으로 단축키에 쓸 수 있는 키
SINGLE_HOTKEY_KEYS = frozenset({
    "esc", "pause", "printscreen", "scrolllock", "insert", "delete", "home", "end",
    "pageup", "pagedown", "up", "down", "left", "right",
    *[f"f{n}" for n in range(1, 25)],
})

#: 수정자와 함께 쓸 수 있는 키(문자·숫자 포함)
COMBO_KEYS = SINGLE_HOTKEY_KEYS | frozenset(
    list("abcdefghijklmnopqrstuvwxyz0123456789") + ["enter", "tab", "space", "backspace"]
)

MOD_ORDER = ("ctrl", "alt", "shift", "win")


class HotkeyError(ValueError):
    """잘못된 단축키 설정."""


def parse_hotkey(text: str) -> tuple[tuple[str, ...], str]:
    """'ctrl+f8' → (('ctrl',), 'f8'). 잘못되면 HotkeyError."""
    if not isinstance(text, str) or not text.strip():
        raise HotkeyError("단축키가 비어 있습니다.")
    parts = [p.strip().lower() for p in text.split("+") if p.strip()]
    if not parts:
        raise HotkeyError("단축키가 비어 있습니다.")
    key = None
    mods: list[str] = []
    for p in parts:
        p = SPECIAL_ALIASES.get(p, p)
        if p in MODIFIER_KEYS:
            if p in mods:
                raise HotkeyError(f"같은 수정자가 두 번 들어 있습니다: {text}")
            mods.append(p)
        else:
            if key is not None:
                raise HotkeyError(f"키는 하나만 지정할 수 있습니다: {text}")
            key = normalize_key_token(p)
    if key is None:
        raise HotkeyError(f"단축키에 키가 없습니다: {text}")
    if mods:
        if key not in COMBO_KEYS:
            raise HotkeyError(f"조합키로 쓸 수 없는 키입니다: {text}")
    else:
        if key not in SINGLE_HOTKEY_KEYS:
            raise HotkeyError(
                "수정자 없이 쓰는 단축키는 F1~F24, Esc, Pause, Print Screen, Insert, Delete, "
                "Home, End, Page Up/Down, 화살표 키만 가능합니다."
            )
    ordered_mods = tuple(m for m in MOD_ORDER if m in mods)
    return ordered_mods, key


def format_hotkey(mods: Iterable[str], key: str) -> str:
    ordered = [m for m in MOD_ORDER if m in set(mods)]
    return "+".join([*ordered, key])


def normalize_hotkey(text: str) -> str:
    mods, key = parse_hotkey(text)
    return format_hotkey(mods, key)


def _hotkey_key_display(key: str) -> str:
    if len(key) == 1:
        return key.upper() if key.isalpha() else key
    label = _key_display(key)
    return label if label != key else key.capitalize()


def hotkey_display(text: str) -> str:
    """화면 표시용(예: 'Ctrl + F8', 'Esc')."""
    try:
        mods, key = parse_hotkey(text)
    except HotkeyError:
        return text
    names = {"ctrl": "Ctrl", "alt": "Alt", "shift": "Shift", "win": "Win"}
    parts = [names[m] for m in mods]
    parts.append(_hotkey_key_display(key))
    return " + ".join(parts)


def default_hotkeys() -> dict[str, str]:
    return dict(DEFAULT_HOTKEYS)


def find_conflicts(mapping: dict[str, str]) -> list[str]:
    """단축키 설정의 오류·중복을 찾아 한국어 메시지 목록을 돌려준다."""
    problems: list[str] = []
    seen: dict[str, str] = {}
    for action in HOTKEY_ORDER:
        raw = mapping.get(action, "")
        label = HOTKEY_ACTION_LABELS.get(action, action)
        try:
            norm = normalize_hotkey(raw)
        except HotkeyError as exc:
            problems.append(f"[{label}] {exc}")
            continue
        if norm in seen:
            other = HOTKEY_ACTION_LABELS.get(seen[norm], seen[norm])
            problems.append(f"[{label}] 단축키 {hotkey_display(norm)}가 '{other}'와 겹칩니다.")
        else:
            seen[norm] = action
    return problems


class HotkeyManager:
    """단축키 설정과 전역 리스너를 관리한다."""

    def __init__(self, settings: HotkeySettings | dict[str, str] | None = None):
        if isinstance(settings, HotkeySettings):
            self._map = settings.mapping()
            self.enabled = settings.enabled
        elif isinstance(settings, dict):
            self._map = {k: str(settings.get(k, DEFAULT_HOTKEYS[k])) for k in HOTKEY_ORDER}
            self.enabled = True
        else:
            self._map = dict(DEFAULT_HOTKEYS)
            self.enabled = True
        self._bindings: dict[str, tuple[frozenset[str], str]] = {}
        self._rebuild()
        self._held_mods: set[str] = set()
        self._listener = None
        self._callback: Callable[[str], None] | None = None
        self._listening = False

    # ------------------------------------------------------------ 설정
    def _rebuild(self) -> None:
        self._bindings = {}
        for action, raw in self._map.items():
            try:
                mods, key = parse_hotkey(raw)
                self._bindings[action] = (frozenset(mods), key)
            except HotkeyError:
                continue

    def set_hotkeys(self, mapping: dict[str, str]) -> None:
        self._map = {k: str(mapping.get(k, self._map.get(k, DEFAULT_HOTKEYS[k]))) for k in HOTKEY_ORDER}
        self._rebuild()

    def set_settings(self, settings: HotkeySettings) -> None:
        self.set_hotkeys(settings.mapping())
        self.enabled = settings.enabled

    def mapping(self) -> dict[str, str]:
        return dict(self._map)

    def single_keys(self) -> set[str]:
        """수정자 없이 단독으로 쓰이는 단축키들의 키 이름(녹화 제외용)."""
        out: set[str] = set()
        for mods, key in self._bindings.values():
            if not mods:
                out.add(key)
        return out

    # ------------------------------------------------------------ 키 판정
    def handle_key(self, key_name: str, pressed: bool, modifiers_held: Iterable[str] = ()) -> list[str]:
        """키 이벤트 하나를 판정해 실행할 동작 이름 목록을 돌려준다(누를 때만)."""
        name = normalize_key_token(key_name)
        if not name:
            return []
        if name in MODIFIER_KEYS:
            if pressed:
                self._held_mods.add(name)
            else:
                self._held_mods.discard(name)
            return []
        if not pressed or not self.enabled:
            return []
        held = set(modifiers_held) | self._held_mods
        triggered: list[str] = []
        for action, (mods, key) in self._bindings.items():
            if key != name:
                continue
            if mods:
                if mods <= held:
                    triggered.append(action)
            else:
                # 단독 단축키는 수정자가 눌려 있지 않을 때만
                if not held:
                    triggered.append(action)
        return triggered

    # ------------------------------------------------------------ 전역 리스너
    def start(self, callback: Callable[[str], None]) -> bool:
        """전역 키보드 리스너를 시작한다. pynput 이 없으면 False."""
        self._callback = callback
        if self._listening:
            return True
        try:
            from pynput import keyboard  # 지연 import (헤드리스 환경 보호)
        except Exception:
            return False
        try:
            self._listener = keyboard.Listener(on_press=self._on_pynput_press, on_release=self._on_pynput_release)
            self._listener.daemon = True
            self._listener.start()
        except Exception:
            self._listener = None
            return False
        self._listening = True
        return True

    def stop(self) -> None:
        listener = self._listener
        self._listener = None
        self._listening = False
        if listener is not None:
            try:
                listener.stop()
            except Exception:
                pass

    @property
    def is_listening(self) -> bool:
        return self._listening

    def _on_pynput_press(self, key) -> None:
        from .keyboard_recorder import normalize_pynput_key

        name, _char, is_mod = normalize_pynput_key(key)
        if is_mod and name:
            self._held_mods.add(name)
            return
        if not name:
            return
        for action in self.handle_key(name, True):
            self._fire(action)

    def _on_pynput_release(self, key) -> None:
        from .keyboard_recorder import normalize_pynput_key

        name, _char, is_mod = normalize_pynput_key(key)
        if is_mod and name:
            self._held_mods.discard(name)

    def _fire(self, action: str) -> None:
        cb = self._callback
        if cb is not None:
            try:
                cb(action)
            except Exception:
                pass
