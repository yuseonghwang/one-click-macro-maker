"""매크로의 개별 동작(Action) 데이터 모델.

동작 하나는 마우스 이동·클릭·휠, 키 누름/뗌/입력, 텍스트 입력, 대기 중 하나를 나타낸다.
모든 동작은 JSON으로 직렬화할 수 있으며, 외부 파일에서 읽은 값은
storage/validator.py 에서 검증한 뒤에만 이 모델로 변환한다.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ActionType(str, Enum):
    """지원하는 동작 유형."""

    MOVE = "move"                    # 마우스 이동
    CLICK = "click"                  # 마우스 클릭
    DOUBLE_CLICK = "double_click"    # 마우스 더블클릭
    MOUSE_DOWN = "mouse_down"        # 마우스 버튼 누르기
    MOUSE_UP = "mouse_up"            # 마우스 버튼 놓기
    SCROLL = "scroll"                # 마우스 휠 스크롤
    KEY_DOWN = "key_down"            # 키 누르기
    KEY_UP = "key_up"                # 키 떼기
    KEY_PRESS = "key_press"          # 키 한 번 누르기(조합키 포함)
    KEY_TYPE = "key_type"            # 문자열 입력(붙여넣기 방식)
    WAIT = "wait"                    # 대기

    @classmethod
    def values(cls) -> list[str]:
        return [m.value for m in cls]


#: 좌표(x, y)를 사용하는 동작 유형
COORD_ACTION_TYPES = frozenset({
    ActionType.MOVE,
    ActionType.CLICK,
    ActionType.DOUBLE_CLICK,
    ActionType.MOUSE_DOWN,
    ActionType.MOUSE_UP,
    ActionType.SCROLL,
})

#: 키(key)를 사용하는 동작 유형
KEY_ACTION_TYPES = frozenset({
    ActionType.KEY_DOWN,
    ActionType.KEY_UP,
    ActionType.KEY_PRESS,
})

#: 마우스 버튼 종류
BUTTONS = ("left", "right", "middle")

#: 조합키 수정자 이름
MODIFIER_NAMES = ("ctrl", "alt", "shift", "win")

#: 동작 유형별 한국어 표시 이름
TYPE_LABELS = {
    ActionType.MOVE.value: "마우스 이동",
    ActionType.CLICK.value: "마우스 클릭",
    ActionType.DOUBLE_CLICK.value: "더블클릭",
    ActionType.MOUSE_DOWN.value: "마우스 누르기",
    ActionType.MOUSE_UP.value: "마우스 놓기",
    ActionType.SCROLL.value: "휠 스크롤",
    ActionType.KEY_DOWN.value: "키 누르기",
    ActionType.KEY_UP.value: "키 떼기",
    ActionType.KEY_PRESS.value: "키 입력",
    ActionType.KEY_TYPE.value: "텍스트 입력",
    ActionType.WAIT.value: "대기",
}

BUTTON_LABELS = {"left": "왼쪽", "right": "오른쪽", "middle": "가운데"}

MODIFIER_LABELS = {"ctrl": "Ctrl", "alt": "Alt", "shift": "Shift", "win": "Win"}

#: 키 이름 → 화면에 보여 줄 짧은 이름
KEY_LABELS = {
    "enter": "Enter",
    "tab": "Tab",
    "space": "Space",
    "backspace": "Backspace",
    "delete": "Delete",
    "insert": "Insert",
    "esc": "Esc",
    "shift": "Shift",
    "ctrl": "Ctrl",
    "alt": "Alt",
    "win": "Win",
    "up": "↑",
    "down": "↓",
    "left": "←",
    "right": "→",
    "home": "Home",
    "end": "End",
    "pageup": "Page Up",
    "pagedown": "Page Down",
    "capslock": "Caps Lock",
    "numlock": "Num Lock",
    "scrolllock": "Scroll Lock",
    "pause": "Pause",
    "printscreen": "Print Screen",
    "apps": "메뉴 키",
    "volumeup": "볼륨 ↑",
    "volumedown": "볼륨 ↓",
    "volumemute": "음소거",
    "playpause": "재생/일시정지",
    "nexttrack": "다음 곡",
    "prevtrack": "이전 곡",
    "multiply": "곱하기(*)",
    "add": "더하기(+)",
    "subtract": "빼기(-)",
    "decimal": "소수점(.)",
    "divide": "나누기(/)",
}
for _n in range(1, 25):
    KEY_LABELS[f"f{_n}"] = f"F{_n}"

#: 키보드 동작의 key 값으로 허용되는 특수키 이름 모음
ALLOWED_SPECIAL_KEYS = frozenset(KEY_LABELS.keys())


def new_id() -> str:
    """동작 고유 ID(10자리 hex)를 만든다."""
    return uuid.uuid4().hex[:10]


def key_display(name: str | None) -> str:
    """키 이름을 사람이 읽기 쉬운 이름으로 바꾼다."""
    if not name:
        return "—"
    if name in KEY_LABELS:
        return KEY_LABELS[name]
    if len(name) == 1:
        return name
    return name


def modifiers_display(modifiers: list[str] | None) -> str:
    if not modifiers:
        return ""
    return " + ".join(MODIFIER_LABELS.get(m, m) for m in modifiers)


def combo_display(key: str | None, modifiers: list[str] | None) -> str:
    """'Ctrl + C' 형태의 조합키 문자열."""
    mods = modifiers_display(modifiers)
    k = key_display(key)
    return f"{mods} + {k}" if mods else k


@dataclass
class Action:
    """매크로 동작 1개."""

    id: str = field(default_factory=new_id)
    type: str = ActionType.CLICK.value
    time_ms: int = 0          # 녹화 시작 시각 기준 경과 시간(ms)
    delay_ms: int = 0         # 이 동작을 하기 전에 기다릴 시간(ms)
    x: int | None = None
    y: int | None = None
    button: str | None = None
    key: str | None = None
    text: str | None = None
    scroll_amount: int | None = None
    modifiers: list[str] = field(default_factory=list)
    label: str = ""           # 사용자가 붙인 이름(선택)

    # ------------------------------------------------------------------ 직렬화
    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "id": self.id,
            "type": self.type,
            "time_ms": int(self.time_ms),
            "delay_ms": int(self.delay_ms),
        }
        if self.x is not None:
            data["x"] = int(self.x)
        if self.y is not None:
            data["y"] = int(self.y)
        if self.button is not None:
            data["button"] = self.button
        if self.key is not None:
            data["key"] = self.key
        if self.text is not None:
            data["text"] = self.text
        if self.scroll_amount is not None:
            data["scroll_amount"] = int(self.scroll_amount)
        if self.modifiers:
            data["modifiers"] = list(self.modifiers)
        if self.label:
            data["label"] = self.label
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Action":
        """검증을 마친 dict를 Action으로 바꾼다(타입 변환만 담당)."""
        return cls(
            id=str(data.get("id") or new_id()),
            type=str(data.get("type", ActionType.CLICK.value)),
            time_ms=int(data.get("time_ms", 0)),
            delay_ms=int(data.get("delay_ms", 0)),
            x=data.get("x"),
            y=data.get("y"),
            button=data.get("button"),
            key=data.get("key"),
            text=data.get("text"),
            scroll_amount=data.get("scroll_amount"),
            modifiers=list(data.get("modifiers") or []),
            label=str(data.get("label") or ""),
        )

    def clone(self, *, fresh_id: bool = True) -> "Action":
        copy = Action.from_dict(self.to_dict())
        if fresh_id:
            copy.id = new_id()
        return copy

    # -------------------------------------------------------------- 표시 문구
    @property
    def type_enum(self) -> ActionType:
        return ActionType(self.type)

    @property
    def type_label(self) -> str:
        return TYPE_LABELS.get(self.type, self.type)

    def detail_text(self) -> str:
        """목록의 '입력 내용' 칸에 들어갈 문구."""
        t = self.type
        if t == ActionType.MOVE.value:
            return "마우스 이동"
        if t in (ActionType.CLICK.value, ActionType.DOUBLE_CLICK.value):
            what = "클릭" if t == ActionType.CLICK.value else "더블클릭"
            return f"{BUTTON_LABELS.get(self.button or 'left', self.button or '')} {what}"
        if t in (ActionType.MOUSE_DOWN.value, ActionType.MOUSE_UP.value):
            what = "누르기" if t == ActionType.MOUSE_DOWN.value else "놓기"
            return f"{BUTTON_LABELS.get(self.button or 'left', self.button or '')} 버튼 {what}"
        if t == ActionType.SCROLL.value:
            amount = self.scroll_amount or 0
            arrow = "↑" if amount > 0 else ("↓" if amount < 0 else "•")
            return f"휠 {arrow} {abs(amount)}칸"
        if t == ActionType.KEY_DOWN.value:
            return f"{combo_display(self.key, self.modifiers)} 누르기"
        if t == ActionType.KEY_UP.value:
            mods = modifiers_display(self.modifiers)
            k = key_display(self.key)
            return f"{mods} + {k} 떼기" if mods else f"{k} 떼기"
        if t == ActionType.KEY_PRESS.value:
            return combo_display(self.key, self.modifiers)
        if t == ActionType.KEY_TYPE.value:
            text = (self.text or "").replace("\n", "⏎")
            preview = text if len(text) <= 24 else text[:24] + "…"
            return f"‘{preview}’ ({len(self.text or '')}자)"
        if t == ActionType.WAIT.value:
            return f"{self.delay_ms:,} ms 대기"
        return ""

    def coord_text(self) -> str:
        if self.x is not None and self.y is not None:
            return f"({self.x}, {self.y})"
        return "—"

    def describe(self) -> str:
        """한 줄 설명(로그·툴팁용)."""
        parts = [self.type_label]
        detail = self.detail_text()
        if detail and detail != self.type_label:
            parts.append(detail)
        if self.x is not None and self.y is not None and self.type not in (
            ActionType.MOVE.value,
        ):
            parts.append(f"@ {self.coord_text()}")
        if self.label:
            parts.append(f"[{self.label}]")
        return " · ".join(parts)
