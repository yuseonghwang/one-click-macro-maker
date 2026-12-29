"""재생 엔진(작업 스레드) 테스트 — 가상 시계와 MockBackend 사용."""
from __future__ import annotations

import threading
import time

import pytest

from core.backends import MockBackend
from core.playback import (
    PlaybackResult,
    PlaybackState,
    PlaybackWorker,
    ProgressInfo,
    cycle_duration_ms,
    estimate_total_ms,
    format_duration,
    play_blocking,
    summarize_actions,
    total_iterations_for,
)
from models.action import Action, ActionType
from models.macro import PlaybackOptions, RepeatMode


class FakeClock:
    """sleep을 호출하면 시간이 바로 흐르는 가상 시계."""

    def __init__(self) -> None:
        self.t = 0.0
        self.sleep_calls: list[float] = []

    def __call__(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.sleep_calls.append(seconds)
        self.t += max(0.0, seconds)


def make_actions() -> list[Action]:
    return [
        Action(type=ActionType.CLICK.value, x=10, y=20, button="left", delay_ms=100),
        Action(type=ActionType.KEY_PRESS.value, key="enter", delay_ms=200),
        Action(type=ActionType.KEY_TYPE.value, text="hi", delay_ms=0),
    ]


def run_virtual(actions, options, **kwargs):
    clock = FakeClock()
    backend = kwargs.pop("backend", None) or MockBackend()
    worker = PlaybackWorker(
        actions, options, backend, clock=clock, sleep=clock.sleep, slice_s=1.0, **kwargs
    )
    worker.run()
    return worker, backend, clock


# ------------------------------------------------------------------ 기본 실행
def test_once_runs_actions_in_order_with_delays():
    worker, backend, clock = run_virtual(make_actions(), PlaybackOptions(repeat_mode="once"))
    assert worker.state == PlaybackState.COMPLETED
    assert backend.action_names == ["click", "press", "type_text"]
    assert backend.calls[0] == ("click", 10, 20, "left")
    assert backend.calls[2] == ("type_text", "hi")
    # 대기 합계 300ms
    assert worker.result.elapsed_ms == 300
    assert worker.result.iterations == 1
    assert worker.result.actions_executed == 3


def test_speed_multiplier_divides_delays():
    worker, _backend, _clock = run_virtual(make_actions(), PlaybackOptions(repeat_mode="once", speed=2.0))
    assert worker.result.elapsed_ms == 150
    worker2, _b2, _c2 = run_virtual(make_actions(), PlaybackOptions(repeat_mode="once", speed=0.5))
    assert worker2.result.elapsed_ms == 600


def test_count_repeat_runs_n_times_with_interval():
    opts = PlaybackOptions(repeat_mode="count", repeat_count=3, repeat_interval_ms=50)
    worker, backend, _clock = run_virtual(make_actions(), opts)
    assert worker.state == PlaybackState.COMPLETED
    assert worker.result.iterations == 3
    assert worker.result.actions_executed == 9
    assert backend.action_names.count("click") == 3
    # 3*300 + 2*50 = 1000ms
    assert worker.result.elapsed_ms == 1000


def test_start_index_skips_earlier_actions():
    opts = PlaybackOptions(repeat_mode="once", start_index=1)
    worker, backend, _clock = run_virtual(make_actions(), opts)
    assert "click" not in backend.action_names
    assert backend.action_names == ["press", "type_text"]
    assert worker.result.elapsed_ms == 200


def test_progress_callback_reports_iteration_and_index():
    seen: list[ProgressInfo] = []
    opts = PlaybackOptions(repeat_mode="count", repeat_count=2, repeat_interval_ms=0)
    worker, _backend, _clock = run_virtual(make_actions(), opts, on_progress=seen.append)
    assert len(seen) == 6
    assert [(p.iteration, p.action_index) for p in seen] == [
        (1, 0), (1, 1), (1, 2), (2, 0), (2, 1), (2, 2)
    ]
    assert all(p.total_iterations == 2 and p.action_total == 3 for p in seen)


def test_state_callback_sequence():
    states: list[PlaybackState] = []
    worker, _b, _c = run_virtual(make_actions(), PlaybackOptions(), on_state_change=states.append)
    assert states == [PlaybackState.RUNNING, PlaybackState.COMPLETED]


def test_duration_mode_loops_until_time_is_up():
    acts = [Action(type=ActionType.KEY_PRESS.value, key="a", delay_ms=100)]
    opts = PlaybackOptions(repeat_mode="duration", duration_ms=350)
    worker, backend, _clock = run_virtual(acts, opts)
    assert worker.state == PlaybackState.COMPLETED
    # 100, 200, 300, 400ms 시점에 4번 실행 후 종료
    assert worker.result.iterations == 4
    assert backend.action_names == ["press"] * 4


def test_infinite_mode_stops_at_safety_cap():
    acts = [Action(type=ActionType.KEY_PRESS.value, key="a", delay_ms=10)]
    opts = PlaybackOptions(repeat_mode="infinite")
    worker, backend, _clock = run_virtual(acts, opts, max_iterations=5)
    assert worker.state == PlaybackState.COMPLETED
    assert worker.result.iterations == 5
    assert len(backend.action_names) == 5
    assert "안전 한도" in worker.result.message


def test_default_infinite_cap_is_safety_constant():
    worker = PlaybackWorker([Action(type=ActionType.WAIT.value, delay_ms=1)], PlaybackOptions(repeat_mode="infinite"), MockBackend())
    assert worker.max_iterations == 100_000


# ------------------------------------------------------------------ 오류
def test_empty_actions_is_error():
    worker, _b, _c = run_virtual([], PlaybackOptions())
    assert worker.state == PlaybackState.ERROR
    assert "실행할 동작이 없습니다" in worker.result.message


def test_invalid_start_index_is_error():
    worker, _b, _c = run_virtual(make_actions(), PlaybackOptions(start_index=5))
    assert worker.state == PlaybackState.ERROR


def test_backend_error_stops_and_releases_pressed_keys():
    acts = [
        Action(type=ActionType.KEY_DOWN.value, key="ctrl", delay_ms=0),
        Action(type=ActionType.CLICK.value, x=1, y=1, delay_ms=0),
        Action(type=ActionType.KEY_UP.value, key="ctrl", delay_ms=0),
    ]
    backend = MockBackend()
    backend.fail_on = {"click"}
    backend.fail_message = "입력 장치 오류"
    worker, _backend, _clock = run_virtual(acts, PlaybackOptions(), backend=backend)
    assert worker.state == PlaybackState.ERROR
    assert "입력 장치 오류" in worker.result.message
    # 누르고 있던 ctrl을 떼는 호출이 마지막에 있어야 한다
    assert backend.action_names[-1] == "key_up"
    assert backend.calls[-1] == ("key_up", "ctrl")
    assert worker.result.actions_executed == 1


def test_unknown_action_type_results_in_error():
    acts = [Action(type="exec", delay_ms=10)]
    worker, _b, _c = run_virtual(acts, PlaybackOptions())
    assert worker.state == PlaybackState.ERROR
    assert "알 수 없는 동작 유형" in worker.result.message


def test_failsafe_exception_message_is_korean():
    class FailSafeException(Exception):
        pass

    backend = MockBackend()
    backend.fail_on = {"click"}
    backend.fail_message = "failsafe"
    original = backend._log

    def raising(name, *args):
        if name == "click":
            raise FailSafeException("mouse corner")
        original(name, *args)

    backend._log = raising  # type: ignore[method-assign]
    worker, _b, _c = run_virtual(make_actions(), PlaybackOptions(), backend=backend)
    assert worker.state == PlaybackState.ERROR
    assert "PyAutoGUI 안전 기능" in worker.result.message


# ------------------------------------------------------------------ 연결 해제 정리
def test_pressed_keys_and_buttons_released_at_completion():
    acts = [
        Action(type=ActionType.KEY_DOWN.value, key="shift", delay_ms=0),
        Action(type=ActionType.MOUSE_DOWN.value, x=5, y=6, button="left", delay_ms=0),
    ]
    worker, backend, _clock = run_virtual(acts, PlaybackOptions())
    assert worker.state == PlaybackState.COMPLETED
    assert ("key_up", "shift") in backend.calls
    assert ("mouse_up", 5, 6, "left") in backend.calls


# ------------------------------------------------------------------ 해상도 보정
def test_scaling_is_applied_when_resolutions_differ():
    acts = [Action(type=ActionType.CLICK.value, x=960, y=540, delay_ms=10)]
    worker, backend, _clock = run_virtual(
        acts,
        PlaybackOptions(),
        recorded_resolution=(1920, 1080),
        current_resolution=(3840, 2160),
        apply_scaling=True,
    )
    assert worker.scaled is True
    assert backend.calls[0] == ("click", 1920, 1080, "left")
    # 원본 동작은 바뀌지 않는다
    assert acts[0].x == 960


def test_scaling_disabled_keeps_original_coordinates():
    acts = [Action(type=ActionType.CLICK.value, x=960, y=540, delay_ms=10)]
    worker, backend, _clock = run_virtual(
        acts,
        PlaybackOptions(),
        recorded_resolution=(1920, 1080),
        current_resolution=(3840, 2160),
        apply_scaling=False,
    )
    assert worker.scaled is False
    assert backend.calls[0] == ("click", 960, 540, "left")


def test_scaling_skipped_when_resolutions_equal():
    acts = [Action(type=ActionType.MOVE.value, x=100, y=100, delay_ms=10)]
    worker, backend, _clock = run_virtual(
        acts,
        PlaybackOptions(),
        recorded_resolution=(1920, 1080),
        current_resolution=(1920, 1080),
        apply_scaling=True,
    )
    assert worker.scaled is False
    assert backend.calls[0] == ("move_to", 100, 100)


# ------------------------------------------------------------------ 실제 스레드
def test_stop_from_another_thread():
    acts = [Action(type=ActionType.MOVE.value, x=i, y=i, delay_ms=25) for i in range(200)]
    backend = MockBackend()
    worker = PlaybackWorker(acts, PlaybackOptions(repeat_mode="infinite"), backend, max_iterations=1000)
    worker.start()
    time.sleep(0.12)
    assert worker.state == PlaybackState.RUNNING
    worker.stop()
    worker.join(timeout=2.0)
    assert not worker.is_alive()
    assert worker.state == PlaybackState.STOPPED
    assert worker.result.state == PlaybackState.STOPPED
    assert worker.result.actions_executed < 200


def test_pause_freezes_execution_and_resume_finishes():
    acts = [Action(type=ActionType.MOVE.value, x=i, y=i, delay_ms=20) for i in range(30)]
    backend = MockBackend()
    worker = PlaybackWorker(acts, PlaybackOptions(repeat_mode="once"), backend)
    worker.start()
    time.sleep(0.08)
    assert worker.pause() is True
    assert worker.state == PlaybackState.PAUSED
    assert worker.is_paused is True
    time.sleep(0.05)  # 일시정지가 반영될 시간
    frozen = len(backend.calls)
    time.sleep(0.12)
    assert len(backend.calls) == frozen
    assert worker.resume() is True
    assert worker.state == PlaybackState.RUNNING
    worker.join(timeout=3.0)
    assert worker.state == PlaybackState.COMPLETED
    assert len(backend.calls) == 30


def test_toggle_pause_switches_between_states():
    acts = [Action(type=ActionType.MOVE.value, x=1, y=1, delay_ms=30) for _ in range(20)]
    worker = PlaybackWorker(acts, PlaybackOptions(), MockBackend())
    worker.start()
    time.sleep(0.05)
    assert worker.toggle_pause() is True
    assert worker.state == PlaybackState.PAUSED
    assert worker.toggle_pause() is True
    assert worker.state == PlaybackState.RUNNING
    worker.stop()
    worker.join(timeout=2.0)
    assert worker.state in (PlaybackState.STOPPED, PlaybackState.COMPLETED)


def test_pause_returns_false_when_not_running():
    worker = PlaybackWorker(make_actions(), PlaybackOptions(), MockBackend())
    assert worker.pause() is False
    assert worker.resume() is False
    assert worker.toggle_pause() is False


def test_play_blocking_helper_returns_result():
    clk = FakeClock()
    result = play_blocking(make_actions(), PlaybackOptions(repeat_mode="once"), MockBackend(),
                           clock=clk, sleep=clk.sleep, slice_s=1.0)
    assert isinstance(result, PlaybackResult)
    assert result.state == PlaybackState.COMPLETED
    assert result.elapsed_ms == 300


# ------------------------------------------------------------------ 시간 계산
def test_cycle_duration_and_estimate():
    acts = make_actions()
    assert cycle_duration_ms(acts) == 300
    assert cycle_duration_ms(acts, 1) == 200
    once = PlaybackOptions(repeat_mode="once")
    assert estimate_total_ms(acts, once) == 300
    count = PlaybackOptions(repeat_mode="count", repeat_count=3, repeat_interval_ms=100)
    assert estimate_total_ms(acts, count) == 3 * 300 + 2 * 100
    fast = PlaybackOptions(repeat_mode="count", repeat_count=2, speed=2.0)
    assert estimate_total_ms(acts, fast) == 300
    dur = PlaybackOptions(repeat_mode="duration", duration_ms=5000)
    assert estimate_total_ms(acts, dur) == 5000
    assert estimate_total_ms(acts, PlaybackOptions(repeat_mode="infinite")) is None
    assert total_iterations_for(once) == 1
    assert total_iterations_for(count) == 3
    assert total_iterations_for(PlaybackOptions(repeat_mode="infinite")) is None


@pytest.mark.parametrize(
    "ms, expected",
    [
        (0, "0ms"),
        (500, "500ms"),
        (1000, "1초"),
        (1500, "1.5초"),
        (60000, "1분"),
        (83000, "1분 23초"),
        (3_600_000, "1시간"),
        (3_900_000, "1시간 5분"),
        (None, "무한 반복"),
    ],
)
def test_format_duration(ms, expected):
    assert format_duration(ms) == expected


def test_summarize_actions_counts(sample_actions):
    s = summarize_actions(sample_actions)
    assert s["total"] == len(sample_actions)
    assert s["moves"] == 1
    assert s["clicks"] == 3          # click 1 + double_click 2
    assert s["doubles"] == 1
    assert s["scrolls"] == 1
    assert s["texts"] == 1
    assert s["waits"] == 1
    assert s["keys"] == 2 + 2        # key_press 2 + key_type 글자 2
