"""녹화 기능 통합.

마우스 기록기(mouse_recorder)와 키보드 기록기(keyboard_recorder)를 하나의
이벤트 타임라인으로 묶고, 녹화가 끝나면 지연시간을 계산해 매크로 동작 목록을 만든다.

- 민감정보 보호: 녹화를 잠시 멈추면(pause) 그동안의 입력은 모두 무시하고
  멈춘 시간은 대기시간에 포함하지 않는다.
- 이 모듈은 순수 Python이며 화면·입력 장치 없이도 테스트할 수 있다.
"""
from __future__ import annotations

import itertools
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

from models.action import Action, ActionType
from models.config import RecordingOptions
from models.macro import Macro, now_iso

from .keyboard_recorder import KeyboardRecorder, MODIFIER_KEYS, normalize_key_token
from .mouse_recorder import MouseRecorder


@dataclass
class RecordingResult:
    """녹화 결과."""

    actions: list[Action] = field(default_factory=list)
    duration_ms: int = 0
    screen_size: tuple[int, int] = (1920, 1080)
    recorded_at: str = field(default_factory=now_iso)
    options: dict[str, Any] = field(default_factory=dict)
    event_count: int = 0

    def to_macro(self, name: str = "새 매크로") -> Macro:
        macro = Macro(
            name=name,
            screen_width=int(self.screen_size[0]),
            screen_height=int(self.screen_size[1]),
            actions=[a.clone(fresh_id=False) for a in self.actions],
            recording_options=dict(self.options),
        )
        return macro


class Recorder:
    """입력 이벤트를 모아 매크로 동작으로 정리하는 녹화기."""

    def __init__(
        self,
        options: RecordingOptions | None = None,
        *,
        clock: Callable[[], float] = time.perf_counter,
        screen_size: tuple[int, int] = (1920, 1080),
        excluded_keys: Iterable[str] = (),
        start_time: float | None = None,
    ):
        self.options = options.clone() if options is not None else RecordingOptions()
        self._clock = clock
        self.screen_size = (int(screen_size[0]), int(screen_size[1]))
        self.excluded_keys = {normalize_key_token(k) for k in excluded_keys if k}
        self.start_time: float = start_time if start_time is not None else self._clock()

        self._events: list[tuple] = []
        self._event_count = 0
        self._started = True
        self._finalized = False
        self._result: RecordingResult | None = None

        # 민감정보 보호(일시 중지)
        self._privacy_paused = False
        self._pause_started: float = 0.0
        self._paused_total: float = 0.0

    # ------------------------------------------------------------ 상태
    @property
    def is_recording(self) -> bool:
        return self._started and not self._finalized

    @property
    def privacy_paused(self) -> bool:
        return self._privacy_paused

    @property
    def event_count(self) -> int:
        return self._event_count

    def elapsed_ms(self) -> int:
        """지금까지 녹화한 시간(일시 중지 시간 제외)."""
        now = self._clock() - self.start_time
        paused = self._paused_total
        if self._privacy_paused:
            paused += max(0.0, (self._clock() - self.start_time) - self._pause_started)
        return int(max(0.0, now - paused) * 1000)

    # ------------------------------------------------------------ 민감정보 보호
    def set_privacy_pause(self, paused: bool, t: float | None = None) -> bool:
        """녹화를 잠시 멈추거나 다시 시작한다. 바뀐 상태를 돌려준다."""
        if self._finalized:
            return False
        paused = bool(paused)
        if paused == self._privacy_paused:
            return self._privacy_paused
        now = self._raw_time(t)
        if paused:
            self._privacy_paused = True
            self._pause_started = now
        else:
            self._privacy_paused = False
            self._paused_total += max(0.0, now - self._pause_started)
        return self._privacy_paused

    def toggle_privacy_pause(self, t: float | None = None) -> bool:
        return self.set_privacy_pause(not self._privacy_paused, t)

    # ------------------------------------------------------------ 입력 이벤트
    def _raw_time(self, t: float | None) -> float:
        if t is None:
            return self._clock() - self.start_time
        return float(t)

    def _adjusted(self, t: float | None) -> float:
        raw = self._raw_time(t)
        return max(0.0, raw - self._paused_total)

    def _record(self, event: tuple) -> None:
        if self._finalized or self._privacy_paused:
            return
        self._events.append(event)
        self._event_count += 1

    def on_mouse_move(self, x: int, y: int, t: float | None = None) -> None:
        if self._finalized or self._privacy_paused:
            return
        self._record(("move", self._adjusted(t), int(x), int(y)))

    def on_mouse_click(self, x: int, y: int, button: str, pressed: bool, t: float | None = None) -> None:
        if self._finalized or self._privacy_paused:
            return
        kind = "press" if pressed else "release"
        self._record((kind, self._adjusted(t), int(x), int(y), str(button)))

    def on_mouse_scroll(self, x: int, y: int, dx: float, dy: float, t: float | None = None) -> None:
        if self._finalized or self._privacy_paused:
            return
        self._record(("scroll", self._adjusted(t), int(x), int(y), float(dx), float(dy)))

    def on_key(
        self,
        key: str,
        pressed: bool,
        char: str | None = None,
        is_modifier: bool | None = None,
        t: float | None = None,
    ) -> None:
        if self._finalized or self._privacy_paused:
            return
        if not isinstance(key, str) or not key:
            return
        name = key
        if len(key) == 1 and key.isprintable():
            name = key.lower() if (key.isascii() and key.isalpha()) else key
            if char is None:
                char = key
        else:
            name = normalize_key_token(key)
        if not name:
            return
        if is_modifier is None:
            is_modifier = name in MODIFIER_KEYS
        if is_modifier:
            char = None
        kind = "kpress" if pressed else "krelease"
        self._record((kind, self._adjusted(t), name, char, bool(is_modifier)))

    # ------------------------------------------------------------ 마무리
    def finalize(self) -> RecordingResult:
        """녹화를 끝내고 동작 목록을 만든다(여러 번 불러도 같은 결과)."""
        if self._finalized and self._result is not None:
            return self._result
        self._finalized = True
        actions = self._build_actions()
        duration_ms = self.elapsed_ms()
        if actions:
            duration_ms = max(duration_ms, actions[-1].time_ms)
        self._result = RecordingResult(
            actions=actions,
            duration_ms=duration_ms,
            screen_size=self.screen_size,
            recorded_at=now_iso(),
            options=self.options.to_dict(),
            event_count=self._event_count,
        )
        return self._result

    def cancel(self) -> None:
        """녹화를 버린다."""
        self._events.clear()
        self._finalized = True
        self._result = RecordingResult(screen_size=self.screen_size, options=self.options.to_dict())

    def _build_actions(self) -> list[Action]:
        raw: list[tuple[float, int, Action]] = []
        seq = itertools.count()

        def emit(action: Action, t: float) -> None:
            t = max(0.0, float(t))
            action.time_ms = int(round(t * 1000.0))
            raw.append((t, next(seq), action))

        def last_action() -> Action | None:
            return raw[-1][2] if raw else None

        mouse = MouseRecorder(self.options)
        kbd = KeyboardRecorder(self.options, excluded_keys=self.excluded_keys)

        for ev in self._events:
            kind = ev[0]
            if kind == "move":
                mouse.handle_move(ev[1], ev[2], ev[3], emit, last_action)
            elif kind == "press":
                kbd.flush_text(emit)
                mouse.handle_press(ev[1], ev[2], ev[3], ev[4], emit, last_action)
            elif kind == "release":
                kbd.flush_text(emit)
                mouse.handle_release(ev[1], ev[2], ev[3], ev[4], emit, last_action)
            elif kind == "scroll":
                kbd.flush_text(emit)
                mouse.handle_scroll(ev[1], ev[2], ev[3], ev[4], ev[5], emit, last_action)
            elif kind == "kpress":
                kbd.handle_press(ev[1], ev[2], ev[3], ev[4], emit)
            elif kind == "krelease":
                kbd.handle_release(ev[1], ev[2], ev[3], ev[4], emit)
        kbd.finalize(emit)
        mouse.finalize(emit, last_action)

        raw.sort(key=lambda item: (item[0], item[1]))
        actions = [a for _, _, a in raw]
        return self._cleanup(actions)

    def _cleanup(self, actions: list[Action]) -> list[Action]:
        """중복 이동 제거, 대기시간 계산, 상한 적용."""
        cleaned: list[Action] = []
        for a in actions:
            if a.type == ActionType.MOVE.value and cleaned:
                prev = cleaned[-1]
                if prev.type == ActionType.MOVE.value and prev.x == a.x and prev.y == a.y:
                    continue  # 같은 자리로의 연속 이동은 하나만 남긴다
            cleaned.append(a)

        max_delay = int(self.options.max_recorded_delay_ms)
        prev_t: int | None = None
        last_t = 0
        for a in cleaned:
            if prev_t is None:
                a.delay_ms = 0
            else:
                d = a.time_ms - prev_t
                a.delay_ms = max(0, min(int(d), max_delay))
            prev_t = a.time_ms
            last_t = a.time_ms
        return cleaned
