"""마우스 입력 기록기.

- 이동: 기록 간격(ms)과 최소 이동 거리(px)로 짧은 이동을 합쳐 기록
- 클릭: 짧게 눌렀다 떼면 CLICK, 오래 누르고 있으면 MOUSE_DOWN + MOUSE_UP
- 더블클릭: 같은 버튼·같은 위치에서 짧은 간격으로 두 번 클릭하면 DOUBLE_CLICK
- 휠 스크롤 기록
- 클릭만 기록하는 간소화 모드(clicks_only) 지원
"""
from __future__ import annotations

import math
from typing import Callable

from models.action import Action, ActionType, new_id
from models.config import RecordingOptions

EmitFn = Callable[[Action, float], None]


class MouseRecorder:
    """마우스 이벤트를 받아 Action으로 바꾸는 상태 기계."""

    def __init__(
        self,
        options: RecordingOptions,
        *,
        double_click_ms: int = 500,
        double_click_px: int = 6,
        hold_click_ms: int = 350,
    ):
        self.options = options
        self.double_click_ms = double_click_ms
        self.double_click_px = double_click_px
        self.hold_click_ms = hold_click_ms
        self.reset()

    def reset(self) -> None:
        self._last_move: tuple[float, int, int] | None = None
        self._pending_down: dict | None = None
        self._last_click: dict | None = None
        self._last_t: float = 0.0

    # ------------------------------------------------------------ 이동
    def handle_move(self, t: float, x: int, y: int, emit: EmitFn, get_last_action=None) -> None:
        self._last_t = max(self._last_t, t)
        if not self.options.record_mouse_move or self.options.clicks_only:
            return
        if self._last_move is not None:
            lt, lx, ly = self._last_move
            elapsed_ms = (t - lt) * 1000.0
            if elapsed_ms < self.options.move_interval_ms:
                return
            if math.hypot(x - lx, y - ly) < self.options.min_move_distance_px:
                return
        emit(Action(id=new_id(), type=ActionType.MOVE.value, x=int(x), y=int(y)), t)
        self._last_move = (t, x, y)

    # ------------------------------------------------------------ 버튼
    def handle_press(self, t: float, x: int, y: int, button: str, emit: EmitFn, get_last_action=None) -> None:
        self._last_t = max(self._last_t, t)
        if self._pending_down is not None:
            # 이전 버튼이 떼어지지 않은 채 다른 버튼이 눌림 → 이전 것은 누르기만 기록
            pd = self._pending_down
            emit(Action(id=new_id(), type=ActionType.MOUSE_DOWN.value, x=pd["x"], y=pd["y"], button=pd["button"]), pd["t"])
            self._last_click = None
        self._pending_down = {"t": t, "x": int(x), "y": int(y), "button": button}

    def handle_release(self, t: float, x: int, y: int, button: str, emit: EmitFn, get_last_action=None) -> None:
        self._last_t = max(self._last_t, t)
        pd = self._pending_down
        self._pending_down = None

        if pd is None or pd["button"] != button:
            # 짝이 없는 떼기(녹화 시작 전에 누르고 있었던 경우 등)
            emit(Action(id=new_id(), type=ActionType.MOUSE_UP.value, x=int(x), y=int(y), button=button), t)
            self._last_click = None
            return

        held_ms = (t - pd["t"]) * 1000.0
        dist = math.hypot(pd["x"] - x, pd["y"] - y)
        if held_ms <= self.hold_click_ms and dist <= self.double_click_px:
            self._emit_click(pd, button, emit, get_last_action)
            return

        # 길게 누르고 있었거나 누른 채로 끌었음 → 누르기/놓기로 기록
        emit(Action(id=new_id(), type=ActionType.MOUSE_DOWN.value, x=pd["x"], y=pd["y"], button=button), pd["t"])
        emit(Action(id=new_id(), type=ActionType.MOUSE_UP.value, x=int(x), y=int(y), button=button), t)
        self._last_click = None

    def _emit_click(self, pd: dict, button: str, emit: EmitFn, get_last_action) -> None:
        lc = self._last_click
        last_action = get_last_action() if get_last_action else None
        if (
            lc is not None
            and lc["button"] == button
            and lc["action"].type == ActionType.CLICK.value
            and lc["action"] is last_action
            and (pd["t"] - lc["t"]) * 1000.0 <= self.double_click_ms
            and math.hypot(pd["x"] - lc["x"], pd["y"] - lc["y"]) <= self.double_click_px
        ):
            # 두 번째 클릭 → 기존 CLICK을 DOUBLE_CLICK으로 바꾼다
            lc["action"].type = ActionType.DOUBLE_CLICK.value
            self._last_click = None
            return
        emit(Action(id=new_id(), type=ActionType.CLICK.value, x=pd["x"], y=pd["y"], button=button), pd["t"])
        # emit 직후 마지막 동작이 방금 만든 CLICK
        new_action = get_last_action() if get_last_action else None
        self._last_click = {"t": pd["t"], "x": pd["x"], "y": pd["y"], "button": button, "action": new_action}

    # ------------------------------------------------------------ 휠
    def handle_scroll(self, t: float, x: int, y: int, dx: float, dy: float, emit: EmitFn, get_last_action=None) -> None:
        self._last_t = max(self._last_t, t)
        amount = int(round(dy)) if dy else int(round(dx))
        if amount == 0:
            return
        emit(
            Action(id=new_id(), type=ActionType.SCROLL.value, x=int(x), y=int(y), scroll_amount=amount),
            t,
        )
        self._last_click = None

    # ------------------------------------------------------------ 마무리
    def finalize(self, emit: EmitFn, get_last_action=None) -> None:
        if self._pending_down is not None:
            pd = self._pending_down
            emit(Action(id=new_id(), type=ActionType.MOUSE_DOWN.value, x=pd["x"], y=pd["y"], button=pd["button"]), pd["t"])
            self._pending_down = None
