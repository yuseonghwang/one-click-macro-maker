"""키보드 입력 기록기.

- pynput 키 객체를 프로그램 내부 키 이름으로 정규화
- 조합키(Ctrl+C 등) 처리
- 연속으로 친 문자를 하나의 텍스트 입력(KEY_TYPE)으로 묶기(한글 자모 조합 포함)
- 녹화 제외 키, 키 떼기 기록 옵션 처리
"""
from __future__ import annotations

from typing import Callable, Iterable

from models.action import Action, ActionType, MODIFIER_NAMES, new_id
from models.config import RecordingOptions

#: 조합키 표시 순서
MOD_ORDER = ("ctrl", "alt", "shift", "win")

#: pynput 특수키 이름 → 내부 표준 이름
SPECIAL_ALIASES = {
    "return": "enter",
    "escape": "esc",
    "shift_r": "shift",
    "shift_l": "shift",
    "ctrl_l": "ctrl",
    "ctrl_r": "ctrl",
    "alt_l": "alt",
    "alt_r": "alt",
    "alt_gr": "alt",
    "cmd": "win",
    "cmd_l": "win",
    "cmd_r": "win",
    "win_l": "win",
    "win_r": "win",
    "page_up": "pageup",
    "page_down": "pagedown",
    "caps_lock": "capslock",
    "num_lock": "numlock",
    "scroll_lock": "scrolllock",
    "print_screen": "printscreen",
    "menu": "apps",
    "media_volume_up": "volumeup",
    "media_volume_down": "volumedown",
    "media_volume_mute": "volumemute",
    "media_play_pause": "playpause",
    "media_next": "nexttrack",
    "media_previous": "prevtrack",
    "decimal_point": "decimal",
    "spacebar": "space",
    "back_space": "backspace",
}

#: 내부 표준 이름으로 허용하는 특수키(조합키 포함)
SPECIAL_KEYS = frozenset({
    "enter", "tab", "space", "backspace", "delete", "insert", "esc",
    "shift", "ctrl", "alt", "win",
    "up", "down", "left", "right", "home", "end", "pageup", "pagedown",
    "capslock", "numlock", "scrolllock", "pause", "printscreen", "apps",
    "volumeup", "volumedown", "volumemute", "playpause", "nexttrack", "prevtrack",
    "multiply", "add", "subtract", "decimal", "divide",
    *[f"f{n}" for n in range(1, 25)],
})

MODIFIER_KEYS = frozenset(MODIFIER_NAMES)


def is_printable_char(ch: str | None) -> bool:
    """화면에 찍히는 단일 문자인지."""
    return isinstance(ch, str) and len(ch) == 1 and ch.isprintable()


def normalize_key_token(token: str) -> str:
    """문자열 키 이름을 내부 표준 이름으로 바꾼다."""
    tok = token.strip()
    if not tok:
        return ""
    if len(tok) == 1:
        return tok.lower() if tok.isascii() and tok.isalpha() else tok
    low = tok.lower()
    low = SPECIAL_ALIASES.get(low, low)
    return low


def normalize_pynput_key(key) -> tuple[str | None, str | None, bool]:
    """pynput 키 객체(또는 문자열)를 (표준 이름, 문자, 조합키 여부)로 바꾼다.

    표준 이름을 만들 수 없으면 (None, None, False).
    """
    if key is None:
        return None, None, False
    if isinstance(key, str):
        tok = normalize_key_token(key)
        if not tok:
            return None, None, False
        if len(tok) == 1 and is_printable_char(tok):
            return tok, key, False
        if tok in MODIFIER_KEYS:
            return tok, None, True
        if tok in SPECIAL_KEYS:
            return tok, None, False
        return None, None, False

    name = getattr(key, "name", None)
    if isinstance(name, str) and name:
        canon = SPECIAL_ALIASES.get(name.lower(), name.lower())
        if canon in MODIFIER_KEYS:
            return canon, None, True
        if canon in SPECIAL_KEYS:
            return canon, None, False
        return None, None, False

    char = getattr(key, "char", None)
    if isinstance(char, str) and char:
        if len(char) == 1 and is_printable_char(char):
            cname = char.lower() if char.isascii() and char.isalpha() else char
            return cname, char, False
        # Ctrl 조합 등에서 오는 제어 문자(\x01~\x1a) → 영문자로 복원
        code = ord(char[0])
        if 1 <= code <= 26:
            return chr(code + 96), None, False

    vk = getattr(key, "vk", None)
    if isinstance(vk, int):
        mapped = _vk_to_key(vk)
        if mapped:
            return mapped, None, False
    return None, None, False


_VK_SPECIAL = {
    0x08: "backspace", 0x09: "tab", 0x0D: "enter", 0x13: "pause", 0x14: "capslock",
    0x1B: "esc", 0x20: "space", 0x21: "pageup", 0x22: "pagedown", 0x23: "end",
    0x24: "home", 0x25: "left", 0x26: "up", 0x27: "right", 0x28: "down",
    0x2C: "printscreen", 0x2D: "insert", 0x2E: "delete", 0x5B: "win",
    0x5C: "win", 0x5D: "apps", 0x6A: "multiply", 0x6B: "add", 0x6D: "subtract",
    0x6E: "decimal", 0x6F: "divide", 0x90: "numlock", 0x91: "scrolllock",
}
for _vk, _name in _VK_SPECIAL.items():
    pass
for _i in range(24):
    _VK_SPECIAL[0x70 + _i] = f"f{_i + 1}"


def _vk_to_key(vk: int) -> str | None:
    if vk in _VK_SPECIAL:
        return _VK_SPECIAL[vk]
    if 0x30 <= vk <= 0x39:  # 0~9
        return chr(vk)
    if 0x41 <= vk <= 0x5A:  # A~Z
        return chr(vk + 32)
    return None


# --------------------------------------------------------------- 한글 자모 조합
_CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
_JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
_JONG_LIST = [
    "", "ㄱ", "ㄲ", "ㄳ", "ㄴ", "ㄵ", "ㄶ", "ㄷ", "ㄹ", "ㄺ", "ㄻ", "ㄼ", "ㄽ", "ㄾ",
    "ㄿ", "ㅀ", "ㅁ", "ㅂ", "ㅄ", "ㅅ", "ㅆ", "ㅇ", "ㅈ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ",
]
_COMPOUND_VOWELS = {
    "ㅗㅏ": "ㅘ", "ㅗㅐ": "ㅙ", "ㅗㅣ": "ㅚ", "ㅜㅓ": "ㅝ", "ㅜㅔ": "ㅞ", "ㅜㅣ": "ㅟ", "ㅡㅣ": "ㅢ",
}
_COMPOUND_JONG = {
    "ㄱㅅ": "ㄳ", "ㄴㅈ": "ㄵ", "ㄴㅎ": "ㄶ", "ㄹㄱ": "ㄺ", "ㄹㅁ": "ㄻ", "ㄹㅂ": "ㄼ",
    "ㄹㅅ": "ㄽ", "ㄹㅌ": "ㄾ", "ㄹㅍ": "ㄿ", "ㄹㅎ": "ㅀ", "ㅂㅅ": "ㅄ",
}
_JONG_SPLIT = {
    "ㄳ": ("ㄱ", "ㅅ"), "ㄵ": ("ㄴ", "ㅈ"), "ㄶ": ("ㄴ", "ㅎ"), "ㄺ": ("ㄹ", "ㄱ"),
    "ㄻ": ("ㄹ", "ㅁ"), "ㄼ": ("ㄹ", "ㅂ"), "ㄽ": ("ㄹ", "ㅅ"), "ㄾ": ("ㄹ", "ㅌ"),
    "ㄿ": ("ㄹ", "ㅍ"), "ㅀ": ("ㄹ", "ㅎ"), "ㅄ": ("ㅂ", "ㅅ"),
}


def is_hangul_jamo(ch: str) -> bool:
    """호환용 한글 자모(ㄱ~ㅣ, U+3131~U+318E)인지."""
    return len(ch) == 1 and "\u3131" <= ch <= "\u318e"


def compose_hangul(text: str) -> str:
    """자모가 하나씩 들어온 문자열을 한글 음절로 조합한다('ㅎㅏㄴ' → '한')."""
    if not any(is_hangul_jamo(c) for c in text):
        return text
    out: list[str] = []
    cho: str | None = None
    jung: str | None = None
    jong: str | None = None

    def flush() -> None:
        nonlocal cho, jung, jong
        if cho is not None and jung is not None:
            code = 0xAC00 + _CHO.index(cho) * 588 + _JUNG.index(jung) * 28 + _JONG_LIST.index(jong or "")
            out.append(chr(code))
        elif cho is not None:
            out.append(cho)
        elif jung is not None:
            out.append(jung)
        cho = jung = jong = None

    for ch in text:
        if ch in _CHO:
            if cho is None and jung is None:
                cho = ch
            elif cho is not None and jung is None:
                out.append(cho)
                cho, jung, jong = ch, None, None
            elif jung is not None and jong is None:
                if ch in _JONG_LIST:
                    jong = ch
                else:  # ㄸ, ㅃ, ㅉ 는 받침이 될 수 없다
                    flush()
                    cho = ch
            else:
                comp = _COMPOUND_JONG.get((jong or "") + ch)
                if comp:
                    jong = comp
                else:
                    flush()
                    cho = ch
        elif ch in _JUNG:
            if cho is None:
                if jung is None:
                    jung = ch
                else:
                    comp = _COMPOUND_VOWELS.get(jung + ch)
                    if comp:
                        jung = comp
                    else:
                        flush()
                        jung = ch
            elif jung is None:
                jung = ch
            elif jong is None:
                comp = _COMPOUND_VOWELS.get(jung + ch)
                if comp:
                    jung = comp
                else:
                    flush()
                    jung = ch
            else:
                if jong in _JONG_SPLIT:
                    stay, move = _JONG_SPLIT[jong]
                else:
                    stay, move = "", jong
                code = 0xAC00 + _CHO.index(cho) * 588 + _JUNG.index(jung) * 28 + _JONG_LIST.index(stay)
                out.append(chr(code))
                cho, jung, jong = move, ch, None
        else:
            flush()
            out.append(ch)
    flush()
    return "".join(out)


EmitFn = Callable[[Action, float], None]


class KeyboardRecorder:
    """키 이벤트를 받아 Action 목록으로 바꾸는 상태 기계."""

    def __init__(self, options: RecordingOptions, excluded_keys: Iterable[str] = ()):
        self.options = options
        self.excluded = {normalize_key_token(k) for k in excluded_keys if k}
        self.merge_gap_s = 1.5  # 이 간격보다 오래 쉬면 텍스트 입력을 나눈다
        self.reset()

    def reset(self) -> None:
        self.held_mods: list[str] = []
        self.emitted_mods: set[str] = set()
        self.held_keys: set[str] = set()
        self.keys_down: set[str] = set()
        self.text_buf: list[str] = []
        self.text_start: float = 0.0
        self.last_char_t: float = 0.0

    # ------------------------------------------------------------ 도우미
    def _ordered_mods(self) -> list[str]:
        return [m for m in MOD_ORDER if m in self.held_mods]

    def add_excluded(self, keys: Iterable[str]) -> None:
        for k in keys:
            tok = normalize_key_token(k)
            if tok:
                self.excluded.add(tok)

    def flush_text(self, emit: EmitFn) -> None:
        """모아 둔 문자를 텍스트 입력 동작 하나로 내보낸다."""
        if not self.text_buf:
            return
        raw = "".join(self.text_buf)
        self.text_buf.clear()
        text = compose_hangul(raw)
        emit(Action(id=new_id(), type=ActionType.KEY_TYPE.value, text=text), self.text_start)

    # ------------------------------------------------------------ 이벤트
    def handle_press(self, t: float, name: str | None, char: str | None, is_modifier: bool, emit: EmitFn) -> None:
        if not name:
            return
        if name in self.excluded:
            return
        if is_modifier or name in MODIFIER_KEYS:
            if name not in self.held_mods:
                self.held_mods.append(name)
            return
        if not self.options.record_keyboard:
            return
        # 키를 계속 누를 때 들어오는 반복 press 이벤트는 한 번만 기록
        if name in self.held_keys:
            return
        self.held_keys.add(name)

        mods = self._ordered_mods()
        char_ok = is_printable_char(char)
        ctrl_alt_win = any(m in mods for m in ("ctrl", "alt", "win"))

        if char_ok and not ctrl_alt_win:
            if self.options.merge_typed_text:
                if self.text_buf and (t - self.last_char_t) > self.merge_gap_s:
                    self.flush_text(emit)
                if not self.text_buf:
                    self.text_start = t
                self.text_buf.append(char or "")
                self.last_char_t = t
                return
            key_val = char or name
            if self.options.record_key_release:
                self.keys_down.add(name)
                emit(Action(id=new_id(), type=ActionType.KEY_DOWN.value, key=key_val), t)
            else:
                emit(Action(id=new_id(), type=ActionType.KEY_PRESS.value, key=key_val), t)
            return

        # 특수키 또는 Ctrl/Alt/Win 조합
        self.flush_text(emit)
        key_val = char if (char_ok and char) else name
        if self.options.record_key_release:
            for m in mods:
                if m not in self.emitted_mods:
                    self.emitted_mods.add(m)
                    others = [x for x in mods if x != m]
                    emit(Action(id=new_id(), type=ActionType.KEY_DOWN.value, key=m, modifiers=others), t)
            self.keys_down.add(name)
            emit(Action(id=new_id(), type=ActionType.KEY_DOWN.value, key=key_val, modifiers=mods), t)
        else:
            emit(Action(id=new_id(), type=ActionType.KEY_PRESS.value, key=key_val, modifiers=mods), t)

    def handle_release(self, t: float, name: str | None, char: str | None, is_modifier: bool, emit: EmitFn) -> None:
        if not name:
            return
        if name in self.excluded:
            return
        if is_modifier or name in MODIFIER_KEYS:
            if name in self.held_mods:
                self.held_mods.remove(name)
            if name in self.emitted_mods:
                self.emitted_mods.discard(name)
                emit(Action(id=new_id(), type=ActionType.KEY_UP.value, key=name), t)
            return
        if not self.options.record_keyboard:
            return
        was_held = name in self.held_keys
        self.held_keys.discard(name)
        if not was_held:
            return
        char_ok = is_printable_char(char)
        if name in self.keys_down:
            # KEY_DOWN 으로 기록한 키(조합키·특수키·글자)의 떼기
            self.keys_down.discard(name)
            key_val = char if (char_ok and char) else name
            emit(Action(id=new_id(), type=ActionType.KEY_UP.value, key=key_val), t)
            return
        if char_ok and self.options.merge_typed_text:
            return  # 텍스트 버퍼가 처리
        if not self.options.record_key_release:
            return  # KEY_PRESS 로 이미 기록됨

    def finalize(self, emit: EmitFn) -> None:
        self.flush_text(emit)
