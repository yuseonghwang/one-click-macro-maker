"""매크로 재생 엔진(별도 작업 스레드).

GUI 스레드를 막지 않도록 PlaybackWorker(threading.Thread)가 실제 입력을 보낸다.
- 1회 / 지정 횟수 / 무한(안전 한도) / 시간 동안 반복
- 반복 간격, 실행 속도(배수), 시작 위치(선택한 동작부터)
- 일시정지·다시 시작·중지 (thread-safe Condition)
- 해상도 보정이 켜져 있으면 재생 전에 좌표를 비율에 맞게 바꿔서 실행
- 예외가 나면 실행 중 누르고 있던 키·버튼을 모두 떼고 오류 상태로 끝낸다

이 모듈은 순수 Python이며 PySide6 없이 테스트할 수 있다.
backend · clock · sleep 을 주입할 수 있어 실제 입력 없이 검증할 수 있다.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from enum import Enum
from typing import Callable

from models.action import Action, ActionType
from models.macro import Macro, PlaybackOptions, RepeatMode
from storage.validator import MAX_SPEED, MIN_SPEED

from .backends import InputBackend, InputBackendError
from .resolution import needs_scaling, scale_actions
from .safety_manager import MAX_INFINITE_ITERATIONS


class PlaybackState(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    STOPPED = "stopped"
    ERROR = "error"


STATE_LABELS = {
    PlaybackState.IDLE.value: "대기 중",
    PlaybackState.RUNNING.value: "실행 중",
    PlaybackState.PAUSED.value: "일시정지",
    PlaybackState.COMPLETED.value: "실행 완료",
    PlaybackState.STOPPED.value: "사용자 중지",
    PlaybackState.ERROR.value: "오류 발생",
}


class PlaybackError(Exception):
    """재생 중 사용자에게 보여 줄 한국어 오류."""


class _StoppedByUser(Exception):
    """내부용: 중지 요청으로 루프를 빠져나감."""


@dataclass
class ProgressInfo:
    """진행 상태 알림."""

    action_index: int          # 방금 실행한 동작의 위치(0부터)
    action_total: int          # 전체 동작 수
    iteration: int             # 현재 반복 회차(1부터)
    total_iterations: int | None  # 전체 반복 횟수(무한·시간 반복이면 None)
    actions_executed: int


@dataclass
class PlaybackResult:
    """재생 결과."""

    state: PlaybackState = PlaybackState.IDLE
    iterations: int = 0
    actions_executed: int = 0
    elapsed_ms: int = 0
    message: str = ""

    @property
    def state_label(self) -> str:
        return STATE_LABELS.get(self.state.value, self.state.value)

    @property
    def ok(self) -> bool:
        return self.state in (PlaybackState.COMPLETED, PlaybackState.STOPPED)


# ============================================================== 시간 계산 도우미
def cycle_duration_ms(actions: list[Action], start_index: int = 0) -> int:
    """한 번(1회차) 실행에 걸리는 시간(ms) — 대기시간 합계."""
    start = max(0, min(len(actions), int(start_index)))
    return sum(max(0, int(a.delay_ms)) for a in actions[start:])


def total_iterations_for(options: PlaybackOptions) -> int | None:
    """옵션상 전체 반복 횟수(무한·시간 반복이면 None)."""
    mode = options.mode_enum
    if mode == RepeatMode.ONCE:
        return 1
    if mode == RepeatMode.COUNT:
        return max(1, int(options.repeat_count))
    return None


def estimate_total_ms(actions: list[Action], options: PlaybackOptions) -> int | None:
    """전체 예상 실행 시간(ms). 무한 반복이면 None."""
    speed = max(MIN_SPEED, min(MAX_SPEED, float(options.speed or 1.0)))
    cycle = cycle_duration_ms(actions, options.start_index) / speed
    interval = max(0, int(options.repeat_interval_ms))
    mode = options.mode_enum
    if mode == RepeatMode.ONCE:
        return int(round(cycle))
    if mode == RepeatMode.COUNT:
        n = max(1, int(options.repeat_count))
        return int(round(n * cycle + (n - 1) * interval))
    if mode == RepeatMode.DURATION:
        return max(0, int(options.duration_ms))
    return None


def format_duration(ms: int | None) -> str:
    """'1분 23초', '0.8초', '2시간 5분' 형태."""
    if ms is None:
        return "무한 반복"
    ms = max(0, int(ms))
    if ms < 1000:
        return f"{ms}ms"
    sec = ms / 1000.0
    if sec < 60:
        text = f"{sec:.1f}"
        if text.endswith(".0"):
            text = text[:-2]
        return f"{text}초"
    if sec < 3600:
        m = int(sec // 60)
        s = int(round(sec % 60))
        if s == 60:
            m, s = m + 1, 0
        return f"{m}분 {s}초" if s else f"{m}분"
    h = int(sec // 3600)
    m = int(round((sec % 3600) / 60))
    if m == 60:
        h, m = h + 1, 0
    return f"{h}시간 {m}분" if m else f"{h}시간"


def summarize_actions(actions: list[Action]) -> dict[str, int]:
    """실행 전 미리보기에 필요한 동작 개수 요약."""
    summary = {
        "total": 0,
        "moves": 0,
        "clicks": 0,
        "doubles": 0,
        "scrolls": 0,
        "keys": 0,
        "texts": 0,
        "waits": 0,
        "button_events": 0,
    }
    for a in actions:
        summary["total"] += 1
        t = a.type
        if t == ActionType.MOVE.value:
            summary["moves"] += 1
        elif t == ActionType.CLICK.value:
            summary["clicks"] += 1
        elif t == ActionType.DOUBLE_CLICK.value:
            summary["doubles"] += 1
            summary["clicks"] += 2
        elif t in (ActionType.MOUSE_DOWN.value, ActionType.MOUSE_UP.value):
            summary["button_events"] += 1
        elif t == ActionType.SCROLL.value:
            summary["scrolls"] += 1
        elif t == ActionType.KEY_PRESS.value:
            summary["keys"] += 1
        elif t in (ActionType.KEY_DOWN.value, ActionType.KEY_UP.value):
            summary["keys"] += 1
        elif t == ActionType.KEY_TYPE.value:
            summary["texts"] += 1
            summary["keys"] += len(a.text or "")
        elif t == ActionType.WAIT.value:
            summary["waits"] += 1
    return summary


def describe_exception(exc: BaseException) -> str:
    """예외를 사용자용 한국어 문장으로."""
    name = type(exc).__name__
    if "FailSafe" in name:
        return (
            "마우스가 화면 모서리로 이동해서 PyAutoGUI 안전 기능으로 실행을 멈췄습니다. "
            "다시 실행하려면 매크로의 좌표를 확인해 주세요."
        )
    if isinstance(exc, (PlaybackError, InputBackendError)):
        return str(exc)
    return f"실행 중 오류가 발생해 안전하게 중지했습니다: {exc}"


# ================================================================== 작업 스레드
class PlaybackWorker(threading.Thread):
    """매크로를 실제로 실행하는 작업 스레드."""

    def __init__(
        self,
        actions: list[Action],
        options: PlaybackOptions | None,
        backend: InputBackend,
        *,
        on_progress: Callable[[ProgressInfo], None] | None = None,
        on_state_change: Callable[[PlaybackState], None] | None = None,
        clock: Callable[[], float] = time.perf_counter,
        sleep: Callable[[float], None] = time.sleep,
        recorded_resolution: tuple[int, int] | None = None,
        current_resolution: tuple[int, int] | None = None,
        apply_scaling: bool = False,
        max_iterations: int | None = None,
        slice_s: float = 0.01,
    ):
        super().__init__(name="MacroPlaybackWorker", daemon=True)
        self.actions_in: list[Action] = [a.clone(fresh_id=False) for a in actions]
        self.options: PlaybackOptions = (options or PlaybackOptions()).clone()
        if not isinstance(self.options.speed, (int, float)) or self.options.speed <= 0:
            self.options.speed = 1.0
        self.options.speed = float(max(MIN_SPEED, min(MAX_SPEED, self.options.speed)))
        self.backend = backend
        self.on_progress = on_progress
        self.on_state_change = on_state_change
        self._clock = clock
        self._sleep = sleep
        self._slice_s = max(0.001, float(slice_s))
        self.max_iterations = int(max_iterations) if max_iterations is not None else MAX_INFINITE_ITERATIONS
        if self.max_iterations < 1:
            self.max_iterations = 1

        # 해상도 보정: 켜져 있고 해상도가 다르면 미리 좌표를 바꾼 복사본으로 실행
        self.scaled = False
        self.actions: list[Action] = [a.clone(fresh_id=False) for a in self.actions_in]
        if (
            apply_scaling
            and recorded_resolution is not None
            and current_resolution is not None
            and needs_scaling(recorded_resolution, current_resolution)
        ):
            self.actions = scale_actions(self.actions, recorded_resolution, current_resolution)
            self.scaled = True

        self._lock = threading.RLock()
        self._cond = threading.Condition(self._lock)
        self._paused = False
        self._stop_requested = False
        self._state = PlaybackState.IDLE
        self._result: PlaybackResult | None = None
        self._start_time = 0.0
        self._pause_started = 0.0
        self._paused_total = 0.0
        self._iterations = 0
        self._actions_executed = 0
        self._pressed_keys: set[str] = set()
        self._pressed_buttons: set[tuple[int, int, str]] = set()

    # ------------------------------------------------------------ 상태 읽기
    @property
    def state(self) -> PlaybackState:
        with self._lock:
            return self._state

    @property
    def result(self) -> PlaybackResult | None:
        with self._lock:
            return self._result

    @property
    def is_paused(self) -> bool:
        with self._lock:
            return self._state == PlaybackState.PAUSED

    @property
    def is_active(self) -> bool:
        with self._lock:
            return self._state in (PlaybackState.RUNNING, PlaybackState.PAUSED, PlaybackState.IDLE)

    # ------------------------------------------------------------ 제어
    def pause(self) -> bool:
        """일시정지. 실행 중일 때만 성공한다."""
        with self._cond:
            if self._state != PlaybackState.RUNNING:
                return False
            self._paused = True
            self._pause_started = self._main_clock()
            self._set_state_locked(PlaybackState.PAUSED)
            self._cond.notify_all()
            return True

    def resume(self) -> bool:
        """다시 시작. 일시정지 상태일 때만 성공한다."""
        with self._cond:
            if self._state != PlaybackState.PAUSED:
                return False
            self._paused_total += max(0.0, self._main_clock() - self._pause_started)
            self._paused = False
            self._set_state_locked(PlaybackState.RUNNING)
            self._cond.notify_all()
            return True

    def toggle_pause(self) -> bool:
        with self._lock:
            if self._state == PlaybackState.PAUSED:
                return self.resume()
            if self._state == PlaybackState.RUNNING:
                return self.pause()
            return False

    def stop(self) -> None:
        """실행 중지 요청(다른 스레드에서 언제든 호출 가능)."""
        with self._cond:
            self._stop_requested = True
            self._cond.notify_all()

    def wait(self, timeout: float | None = None) -> None:
        self.join(timeout)

    # ------------------------------------------------------------ 시간
    def _main_clock(self) -> float:
        return self._clock() - self._start_time

    def _active_time(self) -> float:
        """일시정지 시간을 뺀 경과 시간(초)."""
        with self._lock:
            now = self._main_clock()
            paused = self._paused_total
            if self._paused:
                paused += max(0.0, now - self._pause_started)
            return max(0.0, now - paused)

    def _wait_ms(self, ms: float) -> bool:
        """ms 동안 기다린다(일시정지 시간 제외). 중지되면 False."""
        deadline = self._active_time() + max(0.0, float(ms)) / 1000.0
        while True:
            with self._cond:
                if self._stop_requested:
                    return False
                if self._paused:
                    while self._paused and not self._stop_requested:
                        self._cond.wait(0.05)
                    continue
            remaining = deadline - self._active_time()
            if remaining <= 0:
                return True
            self._sleep(min(remaining, self._slice_s))
            with self._cond:
                if self._stop_requested:
                    return False

    # ------------------------------------------------------------ 상태 변경
    def _set_state_locked(self, new_state: PlaybackState) -> None:
        if self._state == new_state:
            return
        self._state = new_state
        cb = self.on_state_change
        if cb is not None:
            try:
                cb(new_state)
            except Exception:
                pass

    def _set_state(self, new_state: PlaybackState) -> None:
        with self._lock:
            self._set_state_locked(new_state)

    # ------------------------------------------------------------ 실행
    def run(self) -> None:
        try:
            self._run()
        except _StoppedByUser:
            self._release_pressed()
            self._finish(PlaybackState.STOPPED, "사용자가 실행을 중지했습니다.")
        except Exception as exc:  # noqa: BLE001 - 모든 오류를 안전하게 처리
            self._release_pressed()
            self._finish(PlaybackState.ERROR, describe_exception(exc))
        finally:
            self._release_pressed()

    def _run(self) -> None:
        with self._cond:
            if self._stop_requested:
                raise _StoppedByUser()
            self._start_time = self._clock()
            self._paused_total = 0.0
            self._paused = False
            self._paused_total = 0.0
            self._set_state_locked(PlaybackState.RUNNING)

        actions = self.actions
        n = len(actions)
        opts = self.options
        if n == 0:
            raise PlaybackError("실행할 동작이 없습니다. 먼저 녹화하거나 매크로를 불러와 주세요.")
        if opts.start_index >= n or opts.start_index < 0:
            raise PlaybackError("시작 위치가 동작 범위를 벗어났습니다. 시작 동작을 다시 선택해 주세요.")

        mode = opts.mode_enum
        speed = float(opts.speed)
        interval_ms = max(0, int(opts.repeat_interval_ms))
        start_index = int(opts.start_index)

        if mode == RepeatMode.ONCE:
            target: int | None = 1
        elif mode == RepeatMode.COUNT:
            target = max(1, int(opts.repeat_count))
        elif mode == RepeatMode.INFINITE:
            target = self.max_iterations
        else:  # DURATION
            target = None
        total_iterations = target if mode in (RepeatMode.ONCE, RepeatMode.COUNT) else None

        iteration = 0
        while True:
            with self._cond:
                if self._stop_requested:
                    raise _StoppedByUser()
            if target is not None and iteration >= target:
                break
            if mode == RepeatMode.DURATION and iteration > 0:
                if self._active_time() * 1000.0 >= opts.duration_ms:
                    break
            iteration += 1
            with self._lock:
                self._iterations = iteration

            for pos in range(start_index, n):
                action = actions[pos]
                wait_ms = max(0, int(action.delay_ms)) / speed
                if not self._wait_ms(wait_ms):
                    raise _StoppedByUser()
                self._execute(action)
                with self._lock:
                    self._actions_executed += 1
                self._emit_progress(pos, n, iteration, total_iterations)

            # 다음 반복으로 넘어갈지 판단
            if mode == RepeatMode.DURATION and self._active_time() * 1000.0 >= opts.duration_ms:
                break
            if target is not None and iteration >= target:
                break
            if interval_ms > 0:
                if not self._wait_ms(interval_ms):
                    raise _StoppedByUser()

        # 완료
        with self._lock:
            hit_limit = mode == RepeatMode.INFINITE and iteration >= self.max_iterations
        msg = ""
        if hit_limit:
            msg = (
                f"안전 한도(최대 {self.max_iterations:,}회)에 도달해 자동으로 멈췄습니다. "
                "계속 반복하려면 다시 실행해 주세요."
            )
        self._finish(PlaybackState.COMPLETED, msg)
        return

    def _emit_progress(self, pos: int, total: int, iteration: int, total_iterations: int | None) -> None:
        cb = self.on_progress
        if cb is None:
            return
        info = ProgressInfo(
            action_index=pos,
            action_total=total,
            iteration=iteration,
            total_iterations=total_iterations,
            actions_executed=self._actions_executed,
        )
        try:
            cb(info)
        except Exception:
            pass

    def _execute(self, action: Action) -> None:
        try:
            atype = ActionType(action.type)
        except ValueError as exc:
            raise PlaybackError(f"알 수 없는 동작 유형이 있어 중지했습니다: {action.type!r}") from exc
        b = self.backend
        button = action.button or "left"

        if atype == ActionType.MOVE:
            b.move_to(int(action.x or 0), int(action.y or 0))
        elif atype == ActionType.CLICK:
            b.click(int(action.x or 0), int(action.y or 0), button)
        elif atype == ActionType.DOUBLE_CLICK:
            b.double_click(int(action.x or 0), int(action.y or 0), button)
        elif atype == ActionType.MOUSE_DOWN:
            b.mouse_down(int(action.x or 0), int(action.y or 0), button)
            self._pressed_buttons.add((int(action.x or 0), int(action.y or 0), button))
        elif atype == ActionType.MOUSE_UP:
            b.mouse_up(int(action.x or 0), int(action.y or 0), button)
            self._pressed_buttons.discard((int(action.x or 0), int(action.y or 0), button))
        elif atype == ActionType.SCROLL:
            b.scroll(action.x, action.y, int(action.scroll_amount or 0))
        elif atype == ActionType.KEY_DOWN:
            if not action.key:
                raise PlaybackError("키 값이 비어 있는 동작이 있어 중지했습니다.")
            b.key_down(action.key)
            self._pressed_keys.add(action.key)
        elif atype == ActionType.KEY_UP:
            if not action.key:
                raise PlaybackError("키 값이 비어 있는 동작이 있어 중지했습니다.")
            b.key_up(action.key)
            self._pressed_keys.discard(action.key)
        elif atype == ActionType.KEY_PRESS:
            if not action.key:
                raise PlaybackError("키 값이 비어 있는 동작이 있어 중지했습니다.")
            b.press(action.key, tuple(action.modifiers or ()))
        elif atype == ActionType.KEY_TYPE:
            if action.text:
                b.type_text(action.text)
        elif atype == ActionType.WAIT:
            pass
        else:  # pragma: no cover - 위에서 모두 처리
            raise PlaybackError(f"지원하지 않는 동작 유형입니다: {action.type}")

    def _release_pressed(self) -> None:
        """실행이 끝나거나 중지·오류일 때 눌려 있는 키·버튼을 모두 뗀다."""
        keys = list(self._pressed_keys)
        self._pressed_keys.clear()
        for key in keys:
            try:
                self.backend.key_up(key)
            except Exception:
                pass
        buttons = list(self._pressed_buttons)
        self._pressed_buttons.clear()
        for x, y, button in buttons:
            try:
                self.backend.mouse_up(x, y, button)
            except Exception:
                pass

    def _finish(self, state: PlaybackState, message: str = "") -> PlaybackResult:
        with self._cond:
            self._paused = False
            result = PlaybackResult(
                state=state,
                iterations=self._iterations,
                actions_executed=self._actions_executed,
                elapsed_ms=int(self._active_time() * 1000.0),
                message=message,
            )
            self._result = result
            self._set_state_locked(state)
            self._cond.notify_all()
        return result


def play_blocking(
    actions: list[Action],
    options: PlaybackOptions | None,
    backend: InputBackend,
    **kwargs,
) -> PlaybackResult:
    """스레드 없이 같은 스레드에서 바로 재생한다(테스트·간단한 실행용)."""
    worker = PlaybackWorker(actions, options, backend, **kwargs)
    worker.run()
    return worker.result or PlaybackResult(state=PlaybackState.ERROR, message="결과를 만들지 못했습니다.")


def actions_for_macro(macro: Macro) -> list[Action]:
    return list(macro.actions)
