"""매크로 엔진(Qt 신호·슬롯).

녹화기·재생 작업 스레드·전역 단축키를 묶어 GUI에 신호로 상태를 전달한다.
작업 스레드에서 발생한 이벤트는 Qt Signal 로 메인 스레드에 안전하게 전달된다.
"""
from __future__ import annotations

import time
from typing import Callable

from PySide6.QtCore import QObject, Signal

from models.config import AppSettings, HotkeySettings, RecordingOptions
from models.macro import Macro, PlaybackOptions

from .backends import (
    InputBackend,
    PynputInputListener,
    create_playback_backend,
    get_screen_size,
)
from .hotkey_manager import HotkeyManager
from .playback import PlaybackResult, PlaybackState, PlaybackWorker, ProgressInfo
from .recorder import Recorder, RecordingResult


class MacroEngine(QObject):
    """프로그램의 두뇌 역할."""

    recordingStarted = Signal()
    recordingStopped = Signal(object)      # RecordingResult
    privacyPauseChanged = Signal(bool)
    playbackStateChanged = Signal(str)     # PlaybackState 값
    playbackProgress = Signal(int, int, int, int)  # 동작 위치, 전체 동작, 회차, 전체 회차(0=무한)
    playbackFinished = Signal(object)      # PlaybackResult
    hotkeyTriggered = Signal(str)          # 단축키 동작 이름
    hotkeyListeningChanged = Signal(bool)

    def __init__(
        self,
        settings: AppSettings | None = None,
        *,
        listener_factory: Callable | None = None,
        backend_factory: Callable[[], InputBackend] | None = None,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self.hotkeys = HotkeyManager((settings or AppSettings()).hotkeys)
        self._listener_factory = listener_factory or PynputInputListener
        self._backend_factory = backend_factory or create_playback_backend

        self.recorder: Recorder | None = None
        self._listener = None
        self.worker: PlaybackWorker | None = None
        self.hotkey_listening = False

    # ------------------------------------------------------------ 설정 반영
    def apply_settings(self, settings: AppSettings) -> None:
        self.hotkeys.set_settings(settings.hotkeys)

    # ------------------------------------------------------------ 단축키
    def start_hotkeys(self) -> bool:
        """전역 단축키 리스너 시작. pynput 이 없으면 False."""
        ok = self.hotkeys.start(self._on_hotkey)
        self.hotkey_listening = ok
        self.hotkeyListeningChanged.emit(ok)
        return ok

    def stop_hotkeys(self) -> None:
        self.hotkeys.stop()
        self.hotkey_listening = False
        self.hotkeyListeningChanged.emit(False)

    def _on_hotkey(self, action: str) -> None:
        # pynput 리스너 스레드에서 호출 → Qt 신호로 메인 스레드에 전달
        self.hotkeyTriggered.emit(action)

    # ------------------------------------------------------------ 녹화
    @property
    def is_recording(self) -> bool:
        return self.recorder is not None and self.recorder.is_recording and self._listener is not None

    @property
    def privacy_paused(self) -> bool:
        return bool(self.recorder and self.recorder.privacy_paused)

    def start_recording(
        self,
        options: RecordingOptions | None = None,
        screen_size: tuple[int, int] | None = None,
    ) -> bool:
        """녹화를 시작한다. 실패 시 InputBackendError 등 예외를 그대로 올린다."""
        if self.is_playing:
            raise RuntimeError("매크로 실행 중에는 녹화를 시작할 수 없습니다. 먼저 실행을 중지해 주세요.")
        if self.is_recording:
            return False
        opts = (options or RecordingOptions()).clone()
        excluded = set(opts.excluded_keys) | self.hotkeys.single_keys()
        screen = screen_size or get_screen_size()
        recorder = Recorder(opts, screen_size=screen, excluded_keys=excluded)
        listener = self._listener_factory(recorder, on_error=self._on_listener_error)
        listener.start()
        self.recorder = recorder
        self._listener = listener
        self.recordingStarted.emit()
        return True

    def stop_recording(self) -> RecordingResult | None:
        """녹화를 멈추고 결과를 돌려준다."""
        if self.recorder is None or not self.recorder.is_recording:
            return None
        self._stop_listener()
        result = self.recorder.finalize()
        self.recordingStopped.emit(result)
        return result

    def cancel_recording(self) -> None:
        self._stop_listener()
        if self.recorder is not None:
            self.recorder.cancel()
        self.recorder = None

    def _stop_listener(self) -> None:
        listener = self._listener
        self._listener = None
        if listener is not None:
            try:
                listener.stop()
            except Exception:
                pass

    def _on_listener_error(self, exc: Exception) -> None:  # pragma: no cover - 방어적
        pass

    def recording_elapsed_ms(self) -> int:
        if self.recorder is None:
            return 0
        if self.recorder.is_recording or self.recorder._result is None:
            return self.recorder.elapsed_ms()
        return int(self.recorder._result.duration_ms)

    def toggle_privacy_pause(self) -> bool:
        """민감정보 보호 토글. 녹화 중일 때만 동작한다."""
        if self.recorder is None or not self.recorder.is_recording:
            return False
        state = self.recorder.toggle_privacy_pause()
        self.privacyPauseChanged.emit(state)
        return state

    def set_privacy_pause(self, paused: bool) -> bool:
        if self.recorder is None or not self.recorder.is_recording:
            return False
        state = self.recorder.set_privacy_pause(paused)
        self.privacyPauseChanged.emit(state)
        return state

    # ------------------------------------------------------------ 재생
    @property
    def is_playing(self) -> bool:
        return self.worker is not None and self.worker.state in (
            PlaybackState.RUNNING,
            PlaybackState.PAUSED,
        )

    @property
    def playback_state(self) -> PlaybackState:
        if self.worker is None:
            return PlaybackState.IDLE
        return self.worker.state

    def start_playback(
        self,
        macro: Macro,
        *,
        options: PlaybackOptions | None = None,
        actions: list | None = None,
        backend: InputBackend | None = None,
        apply_scaling: bool | None = None,
        recorded_resolution: tuple[int, int] | None = None,
        current_resolution: tuple[int, int] | None = None,
    ) -> bool:
        """재생 작업 스레드를 시작한다. 이미 실행 중이면 False."""
        if self.is_recording:
            raise RuntimeError("녹화 중에는 매크로를 실행할 수 없습니다. 먼저 녹화를 중지해 주세요.")
        if self.is_playing:
            return False
        if self.worker is not None and self.worker.is_alive():
            self.worker.join(timeout=1.0)

        opts = (options or macro.playback).clone()
        acts = list(actions) if actions is not None else list(macro.actions)
        if backend is None:
            backend = self._backend_factory()
        rec_res = recorded_resolution or (macro.screen_width, macro.screen_height)
        cur_res = current_resolution or get_screen_size()
        if apply_scaling is None:
            apply_scaling = False

        worker = PlaybackWorker(
            acts,
            opts,
            backend,
            on_progress=self._on_worker_progress,
            on_state_change=self._on_worker_state,
            recorded_resolution=rec_res,
            current_resolution=cur_res,
            apply_scaling=bool(apply_scaling),
        )
        self.worker = worker
        worker.start()
        return True

    def _on_worker_progress(self, info: ProgressInfo) -> None:
        self.playbackProgress.emit(
            info.action_index, info.action_total, info.iteration, info.total_iterations or 0
        )

    def _on_worker_state(self, state: PlaybackState) -> None:
        self.playbackStateChanged.emit(state.value)
        if state in (PlaybackState.COMPLETED, PlaybackState.STOPPED, PlaybackState.ERROR):
            worker = self.worker
            result = worker.result if worker is not None else None
            if result is None:
                result = PlaybackResult(state=state)
            self.playbackFinished.emit(result)

    def pause_playback(self) -> bool:
        return bool(self.worker and self.worker.pause())

    def resume_playback(self) -> bool:
        return bool(self.worker and self.worker.resume())

    def toggle_pause_playback(self) -> bool:
        return bool(self.worker and self.worker.toggle_pause())

    def stop_playback(self) -> None:
        if self.worker is not None:
            self.worker.stop()

    def wait_playback(self, timeout: float | None = None) -> bool:
        """재생 스레드가 끝날 때까지 기다린다(테스트·종료용)."""
        if self.worker is None:
            return True
        if self.worker.is_alive():
            self.worker.join(timeout)
        return not self.worker.is_alive()

    # ------------------------------------------------------------ 종료
    def shutdown(self) -> None:
        """프로그램 종료 시 실행 중인 매크로·녹화·단축키를 모두 정리한다."""
        try:
            if self.worker is not None:
                self.worker.stop()
                if self.worker.is_alive():
                    self.worker.join(timeout=2.0)
        except Exception:
            pass
        try:
            if self.recorder is not None and self.recorder.is_recording:
                self.cancel_recording()
        except Exception:
            pass
        try:
            self.stop_hotkeys()
        except Exception:
            pass
