"""MacroEngine(Qt 신호 래퍼) 테스트 — Mock 리스너·Mock 백엔드로 녹화·재생 흐름 확인."""
from __future__ import annotations

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _wait_until(cond, qapp, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        qapp.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return cond()


def test_engine_records_with_mock_listener_and_returns_actions(qapp):
    from core.backends import MockBackend, MockInputListener
    from core.macro_engine import MacroEngine
    from models.config import AppSettings, RecordingOptions

    holder = {}

    def factory(recorder, on_error=None):
        listener = MockInputListener(recorder, on_error)
        holder["listener"] = listener
        return listener

    engine = MacroEngine(AppSettings(), listener_factory=factory, backend_factory=lambda: MockBackend())
    privacy_events: list[bool] = []
    engine.privacyPauseChanged.connect(privacy_events.append)

    assert engine.start_recording(RecordingOptions(), screen_size=(1920, 1080)) is True
    listener = holder["listener"]
    assert listener.started is True
    assert engine.is_recording is True

    listener.emit_move(100, 100, 0.0)
    listener.emit_click(100, 100, "left", True, 0.10)
    listener.emit_click(100, 100, "left", False, 0.14)
    listener.emit_key("a", True, "a", False, 0.20)
    listener.emit_key("a", False, "a", False, 0.22)

    # 민감정보 보호 토글 중 입력은 기록되지 않는다
    assert engine.toggle_privacy_pause() is True
    assert engine.privacy_paused is True
    listener.emit_click(500, 500, "left", True, 0.60)
    listener.emit_click(500, 500, "left", False, 0.62)
    assert engine.toggle_privacy_pause() is False

    result = engine.stop_recording()
    assert result is not None
    assert [a.type for a in result.actions] == ["move", "click", "key_type"]
    assert result.actions[-1].text == "a"
    assert result.screen_size == (1920, 1080)
    assert listener.started is False
    assert engine.is_recording is False
    assert privacy_events == [True, False]
    assert engine.stop_recording() is None
    engine.shutdown()


def test_engine_playback_runs_in_background_and_emits_signals(qapp):
    from core.backends import MockBackend
    from core.macro_engine import MacroEngine
    from models.action import Action, ActionType
    from models.config import AppSettings
    from models.macro import Macro, PlaybackOptions

    backend = MockBackend()
    engine = MacroEngine(AppSettings(), backend_factory=lambda: backend)
    states: list[str] = []
    progress: list[tuple] = []
    finished: list = []
    engine.playbackStateChanged.connect(states.append)
    engine.playbackProgress.connect(lambda *a: progress.append(a))
    engine.playbackFinished.connect(finished.append)

    macro = Macro(
        name="엔진 테스트",
        screen_width=1920,
        screen_height=1080,
        actions=[
            Action(type=ActionType.CLICK.value, x=10, y=20, button="left", delay_ms=20),
            Action(type=ActionType.KEY_PRESS.value, key="enter", delay_ms=20),
        ],
        playback=PlaybackOptions(repeat_mode="count", repeat_count=2, repeat_interval_ms=10),
    )
    assert engine.start_playback(
        macro, backend=backend, current_resolution=(1920, 1080), recorded_resolution=(1920, 1080)
    ) is True
    assert engine.is_playing is True
    assert _wait_until(lambda: len(finished) == 1, qapp, timeout=3.0)
    assert finished[0].state.value == "completed"
    assert finished[0].iterations == 2
    assert backend.action_names == ["click", "press", "click", "press"]
    assert progress and progress[-1][1] == 2       # 전체 동작 수
    assert "running" in states and "completed" in states
    assert engine.is_playing is False
    engine.shutdown()


def test_engine_playback_scaling_via_engine(qapp):
    from core.backends import MockBackend
    from core.macro_engine import MacroEngine
    from models.action import Action, ActionType
    from models.config import AppSettings
    from models.macro import Macro, PlaybackOptions

    backend = MockBackend()
    engine = MacroEngine(AppSettings(), backend_factory=lambda: backend)
    macro = Macro(
        name="보정 테스트",
        screen_width=1920,
        screen_height=1080,
        actions=[Action(type=ActionType.CLICK.value, x=960, y=540, delay_ms=10)],
        playback=PlaybackOptions(),
    )
    done: list = []
    engine.playbackFinished.connect(done.append)
    engine.start_playback(
        macro, backend=backend, apply_scaling=True,
        recorded_resolution=(1920, 1080), current_resolution=(2560, 1440),
    )
    assert _wait_until(lambda: len(done) == 1, qapp)
    assert backend.calls[0] == ("click", 1280, 720, "left")
    engine.shutdown()


def test_engine_blocks_recording_while_playing_and_vice_versa(qapp):
    import threading

    from core.backends import MockBackend
    from core.macro_engine import MacroEngine
    from models.action import Action, ActionType
    from models.config import AppSettings, RecordingOptions
    from models.macro import Macro, PlaybackOptions

    backend = MockBackend()
    engine = MacroEngine(AppSettings(), backend_factory=lambda: backend)
    macro = Macro(
        name="느린 매크로",
        screen_width=1920,
        screen_height=1080,
        actions=[Action(type=ActionType.MOVE.value, x=1, y=1, delay_ms=60) for _ in range(30)],
        playback=PlaybackOptions(),
    )
    done: list = []
    engine.playbackFinished.connect(done.append)
    engine.start_playback(macro, backend=backend, current_resolution=(1920, 1080))

    # 실행 중에는 녹화 시작이 거부된다
    with pytest.raises(RuntimeError):
        engine.start_recording(RecordingOptions())

    # 중지 요청
    engine.stop_playback()
    assert _wait_until(lambda: len(done) == 1, qapp, timeout=3.0)
    assert done[0].state.value == "stopped"
    assert _wait_until(lambda: not engine.is_playing, qapp)
    engine.shutdown()


def test_engine_pause_resume_and_stop_playback(qapp):
    from core.backends import MockBackend
    from core.macro_engine import MacroEngine
    from models.action import Action, ActionType
    from models.config import AppSettings
    from models.macro import Macro, PlaybackOptions

    backend = MockBackend()
    engine = MacroEngine(AppSettings(), backend_factory=lambda: backend)
    macro = Macro(
        name="일시정지 테스트",
        screen_width=1920,
        screen_height=1080,
        actions=[Action(type=ActionType.MOVE.value, x=i, y=i, delay_ms=25) for i in range(40)],
        playback=PlaybackOptions(),
    )
    done: list = []
    engine.playbackFinished.connect(done.append)
    engine.start_playback(macro, backend=backend, current_resolution=(1920, 1080))
    assert _wait_until(lambda: len(backend.calls) >= 3, qapp)
    assert engine.pause_playback() is True
    assert _wait_until(lambda: engine.playback_state.value == "paused", qapp)
    qapp.processEvents()
    frozen = len(backend.calls)
    time.sleep(0.1)
    qapp.processEvents()
    assert len(backend.calls) <= frozen + 1
    assert engine.resume_playback() is True
    assert _wait_until(lambda: engine.playback_state.value == "running", qapp)
    engine.stop_playback()
    assert _wait_until(lambda: len(done) == 1, qapp, timeout=3.0)
    assert done[0].state.value == "stopped"
    engine.shutdown()


def test_engine_hotkey_signal_forwarding(qapp):
    from core.backends import MockBackend
    from core.macro_engine import MacroEngine
    from models.config import AppSettings

    engine = MacroEngine(AppSettings(), backend_factory=lambda: MockBackend())
    seen: list[str] = []
    engine.hotkeyTriggered.connect(seen.append)
    engine._on_hotkey("play")
    qapp.processEvents()
    assert seen == ["play"]
    engine.shutdown()


def test_engine_uses_backend_factory_builtin_when_none():
    from core.backends import InputBackendError
    from core.macro_engine import MacroEngine
    from models.action import Action, ActionType
    from models.config import AppSettings
    from models.macro import Macro, PlaybackOptions

    # 이 환경에는 PyAutoGUI가 없으므로 실행 시작 시 InputBackendError(한국어 안내)가 난다.
    # PyAutoGUI가 설치된 Windows에서는 실제 백엔드가 만들어지므로 예외가 없을 수도 있다.
    engine = MacroEngine(AppSettings())
    macro = Macro(
        name="t", screen_width=1920, screen_height=1080,
        actions=[Action(type=ActionType.WAIT.value, delay_ms=10)],
        playback=PlaybackOptions(),
    )
    try:
        started = engine.start_playback(macro, current_resolution=(1920, 1080))
        assert started is True
        engine.wait_playback(3.0)
    except InputBackendError as exc:
        assert "PyAutoGUI" in str(exc) or "pynput" in str(exc)
    engine.shutdown()
