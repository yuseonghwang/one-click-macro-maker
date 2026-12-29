"""매크로 라이브러리 기본 템플릿.

반복 클릭, 특정 키 반복, 문서 작성 보조 등 자주 쓰는 매크로를
현재 화면 해상도에 맞는 좌표로 만들어 준다.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from models.action import Action, ActionType
from models.macro import Macro, PlaybackOptions, RepeatMode


@dataclass
class TemplateInfo:
    key: str
    title: str
    description: str
    category: str
    action_count: int
    repeat_summary: str


def _click(x: int, y: int, delay_ms: int = 0, button: str = "left") -> Action:
    return Action(type=ActionType.CLICK.value, x=x, y=y, button=button, delay_ms=delay_ms)


def _key_press(key: str, delay_ms: int = 0, modifiers: list[str] | None = None) -> Action:
    return Action(type=ActionType.KEY_PRESS.value, key=key, delay_ms=delay_ms, modifiers=list(modifiers or []))


def _key_type(text: str, delay_ms: int = 0) -> Action:
    return Action(type=ActionType.KEY_TYPE.value, text=text, delay_ms=delay_ms)


def _wait(delay_ms: int) -> Action:
    return Action(type=ActionType.WAIT.value, delay_ms=delay_ms)


def _scroll(x: int, y: int, amount: int, delay_ms: int = 0) -> Action:
    return Action(type=ActionType.SCROLL.value, x=x, y=y, scroll_amount=amount, delay_ms=delay_ms)


# ------------------------------------------------------------------ 템플릿들
def build_repeat_click(screen: tuple[int, int]) -> Macro:
    w, h = screen
    m = Macro(
        name="반복 클릭",
        description="화면 가운데를 1초 간격으로 10번 클릭합니다. 클릭할 위치는 목록에서 좌표를 바꿔 주세요.",
        screen_width=w,
        screen_height=h,
        actions=[_click(w // 2, h // 2)],
        playback=PlaybackOptions(repeat_mode=RepeatMode.COUNT.value, repeat_count=10, repeat_interval_ms=1000),
    )
    return m


def build_repeat_key(screen: tuple[int, int]) -> Macro:
    w, h = screen
    return Macro(
        name="특정 키 반복 (F5)",
        description="F5 키를 1초 간격으로 20번 누릅니다. 새로 고침이 필요한 반복 작업에 쓸 수 있습니다.",
        screen_width=w,
        screen_height=h,
        actions=[_key_press("f5")],
        playback=PlaybackOptions(repeat_mode=RepeatMode.COUNT.value, repeat_count=20, repeat_interval_ms=500),
    )


def build_typing_assist(screen: tuple[int, int]) -> Macro:
    w, h = screen
    return Macro(
        name="문서 작성 보조",
        description="입력창을 클릭한 뒤 예시 문장을 입력하고 Enter를 누릅니다. 문장은 동작 목록에서 바꿀 수 있습니다.",
        screen_width=w,
        screen_height=h,
        actions=[
            _click(w // 2, h // 2),
            _key_type("안녕하세요. 반복 입력 테스트입니다.", delay_ms=300),
            _key_press("enter", delay_ms=300),
        ],
        playback=PlaybackOptions(repeat_mode=RepeatMode.ONCE.value),
    )


def build_tab_form(screen: tuple[int, int]) -> Macro:
    w, h = screen
    return Macro(
        name="정해진 순서 입력 (Tab 이동)",
        description="첫 칸을 클릭한 뒤 이름을 입력하고 Tab으로 이동해 다음 칸을 채운 뒤 Enter를 누릅니다.",
        screen_width=w,
        screen_height=h,
        actions=[
            _click(w // 2, h // 4),
            _key_type("홍길동", delay_ms=200),
            _key_press("tab", delay_ms=200),
            _key_type("영업팀", delay_ms=200),
            _key_press("enter", delay_ms=200),
        ],
        playback=PlaybackOptions(repeat_mode=RepeatMode.ONCE.value),
    )


def build_wait_then_click(screen: tuple[int, int]) -> Macro:
    w, h = screen
    return Macro(
        name="대기 후 클릭",
        description="2초 기다린 뒤 왼쪽 위 영역을 한 번 클릭합니다. 먼저 창이 열릴 때까지 기다리는 용도입니다.",
        screen_width=w,
        screen_height=h,
        actions=[_wait(2000), _click(w // 3, h // 3)],
        playback=PlaybackOptions(repeat_mode=RepeatMode.ONCE.value),
    )


def build_scroll_page(screen: tuple[int, int]) -> Macro:
    w, h = screen
    return Macro(
        name="페이지 스크롤",
        description="화면 가운데에서 아래로 5칸씩 20번 스크롤합니다. 긴 문서를 넘길 때 쓸 수 있습니다.",
        screen_width=w,
        screen_height=h,
        actions=[_scroll(w // 2, h // 2, -5)],
        playback=PlaybackOptions(repeat_mode=RepeatMode.COUNT.value, repeat_count=20, repeat_interval_ms=500),
    )


_BUILDERS: list[tuple[str, str, str, str, Callable[[tuple[int, int]], Macro]]] = [
    ("repeat_click", "반복 클릭", "반복 클릭", "마우스", build_repeat_click),
    ("repeat_key", "특정 키 반복 (F5)", "특정 키 반복", "키보드", build_repeat_key),
    ("scroll_page", "페이지 스크롤", "휠 스크롤 반복", "마우스", build_scroll_page),
    ("typing_assist", "문서 작성 보조", "문장 입력", "키보드", build_typing_assist),
    ("tab_form", "정해진 순서 입력 (Tab 이동)", "Tab 이동 + 입력", "키보드", build_tab_form),
    ("wait_then_click", "대기 후 클릭", "대기 + 클릭", "마우스", build_wait_then_click),
]


def _repeat_summary(macro: Macro) -> str:
    p = macro.playback
    mode = p.mode_enum
    if mode == RepeatMode.COUNT:
        return f"{p.repeat_count}회 반복"
    if mode == RepeatMode.INFINITE:
        return "무한 반복"
    if mode == RepeatMode.DURATION:
        return "시간 반복"
    return "1회 실행"


def list_templates(screen: tuple[int, int] = (1920, 1080)) -> list[TemplateInfo]:
    """기본 템플릿 정보 목록."""
    infos: list[TemplateInfo] = []
    for key, title, description, category, builder in _BUILDERS:
        macro = builder(screen)
        infos.append(
            TemplateInfo(
                key=key,
                title=title,
                description=macro.description,
                category=category,
                action_count=len(macro.actions),
                repeat_summary=_repeat_summary(macro),
            )
        )
    return infos


def template_keys() -> list[str]:
    return [b[0] for b in _BUILDERS]


def build_template(key: str, screen: tuple[int, int] = (1920, 1080)) -> Macro:
    """템플릿 키로 새 Macro를 만든다."""
    for k, _title, _desc, _cat, builder in _BUILDERS:
        if k == key:
            macro = builder((int(screen[0]), int(screen[1])))
            macro.touch()
            return macro
    raise KeyError(f"알 수 없는 템플릿입니다: {key}")
