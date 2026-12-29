"""입력 백엔드 추상화.

- 재생(출력): InputBackend / PyAutoGUIBackend(실제 Windows) / MockBackend(테스트)
- 녹화(입력 감시): InputListener / PynputInputListener(실제) / MockInputListener(테스트)

pynput · PyAutoGUI 는 실제로 쓸 때만 지연 import 하므로,
디스플레이가 없는 환경에서도 프로그램과 테스트를 실행할 수 있다.
"""
from __future__ import annotations

import sys
import time
from typing import Any, Callable, Protocol, runtime_checkable

from .keyboard_recorder import normalize_pynput_key


class InputBackendError(Exception):
    """입력 장치/백엔드를 쓸 수 없을 때의 한국어 오류."""


# ===================================================================== 출력
@runtime_checkable
class InputBackend(Protocol):
    def screen_size(self) -> tuple[int, int]: ...
    def move_to(self, x: int, y: int) -> None: ...
    def click(self, x: int, y: int, button: str = "left") -> None: ...
    def double_click(self, x: int, y: int, button: str = "left") -> None: ...
    def mouse_down(self, x: int, y: int, button: str = "left") -> None: ...
    def mouse_up(self, x: int, y: int, button: str = "left") -> None: ...
    def scroll(self, x: int | None, y: int | None, amount: int) -> None: ...
    def key_down(self, key: str) -> None: ...
    def key_up(self, key: str) -> None: ...
    def press(self, key: str, modifiers: tuple[str, ...] | list[str] = ()) -> None: ...
    def type_text(self, text: str) -> None: ...


class MockBackend:
    """호출 내용을 기록만 하는 테스트용 백엔드."""

    def __init__(self, screen: tuple[int, int] = (1920, 1080)):
        self._screen = (int(screen[0]), int(screen[1]))
        self.calls: list[tuple] = []
        self.fail_on: set[str] | None = None      # 지정한 메서드 이름에서 예외 발생
        self.fail_message = "테스트용 오류"

    def _log(self, name: str, *args: Any) -> None:
        if self.fail_on and name in self.fail_on:
            raise RuntimeError(self.fail_message)
        self.calls.append((name, *args))

    def screen_size(self) -> tuple[int, int]:
        return self._screen

    def move_to(self, x: int, y: int) -> None:
        self._log("move_to", int(x), int(y))

    def click(self, x: int, y: int, button: str = "left") -> None:
        self._log("click", int(x), int(y), button)

    def double_click(self, x: int, y: int, button: str = "left") -> None:
        self._log("double_click", int(x), int(y), button)

    def mouse_down(self, x: int, y: int, button: str = "left") -> None:
        self._log("mouse_down", int(x), int(y), button)

    def mouse_up(self, x: int, y: int, button: str = "left") -> None:
        self._log("mouse_up", int(x), int(y), button)

    def scroll(self, x: int | None, y: int | None, amount: int) -> None:
        self._log("scroll", x, y, int(amount))

    def key_down(self, key: str) -> None:
        self._log("key_down", key)

    def key_up(self, key: str) -> None:
        self._log("key_up", key)

    def press(self, key: str, modifiers: tuple[str, ...] | list[str] = ()) -> None:
        self._log("press", key, tuple(modifiers))

    def type_text(self, text: str) -> None:
        self._log("type_text", text)

    # 도우미 -------------------------------------------------------------
    @property
    def action_names(self) -> list[str]:
        return [str(c[0]) for c in self.calls]

    def clear(self) -> None:
        self.calls.clear()


# --------------------------------------------------------- Windows 클립보드
def _win_clipboard_get() -> str | None:
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        user32.OpenClipboard.argtypes = [wintypes.HWND]
        user32.OpenClipboard.restype = wintypes.BOOL
        user32.GetClipboardData.argtypes = [wintypes.UINT]
        user32.GetClipboardData.restype = wintypes.HANDLE
        kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
        if not user32.OpenClipboard(None):
            return None
        try:
            handle = user32.GetClipboardData(13)  # CF_UNICODETEXT
            if not handle:
                return None
            ptr = kernel32.GlobalLock(handle)
            if not ptr:
                return None
            try:
                return ctypes.wstring_at(ptr)
            finally:
                kernel32.GlobalUnlock(handle)
        finally:
            user32.CloseClipboard()
    except Exception:
        return None


def _win_clipboard_set(text: str) -> bool:
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        user32.OpenClipboard.argtypes = [wintypes.HWND]
        user32.OpenClipboard.restype = wintypes.BOOL
        user32.EmptyClipboard.restype = wintypes.BOOL
        user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
        user32.SetClipboardData.restype = wintypes.HANDLE
        kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
        kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
        kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
        if not user32.OpenClipboard(None):
            return False
        try:
            user32.EmptyClipboard()
            data = (text + "\0").encode("utf-16-le")
            handle = kernel32.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
            if not handle:
                return False
            ptr = kernel32.GlobalLock(handle)
            if not ptr:
                return False
            ctypes.memmove(ptr, data, len(data))
            kernel32.GlobalUnlock(handle)
            if not user32.SetClipboardData(13, handle):
                return False
            return True
        finally:
            user32.CloseClipboard()
    except Exception:
        return False


class PyAutoGUIBackend:
    """PyAutoGUI로 실제 마우스·키보드 입력을 보내는 백엔드(Windows)."""

    def __init__(self):
        try:
            import pyautogui  # 지연 import
        except Exception as exc:  # pragma: no cover - Windows 전용
            raise InputBackendError(
                "자동 실행에 필요한 PyAutoGUI 패키지를 불러올 수 없습니다.\n"
                "명령 프롬프트에서 'pip install pyautogui' 를 실행해 주세요."
            ) from exc
        self._pag = pyautogui
        try:
            pyautogui.FAILSAFE = True   # 마우스를 화면 모서리로 옮기면 안전 중지
            pyautogui.PAUSE = 0.0
        except Exception:
            pass

    def screen_size(self) -> tuple[int, int]:
        w, h = self._pag.size()
        return int(w), int(h)

    def move_to(self, x: int, y: int) -> None:
        self._pag.moveTo(int(x), int(y))

    def click(self, x: int, y: int, button: str = "left") -> None:
        self._pag.click(int(x), int(y), button=button)

    def double_click(self, x: int, y: int, button: str = "left") -> None:
        self._pag.doubleClick(int(x), int(y), interval=0.04, button=button)

    def mouse_down(self, x: int, y: int, button: str = "left") -> None:
        self._pag.mouseDown(int(x), int(y), button=button)

    def mouse_up(self, x: int, y: int, button: str = "left") -> None:
        self._pag.mouseUp(int(x), int(y), button=button)

    def scroll(self, x: int | None, y: int | None, amount: int) -> None:
        if x is not None and y is not None:
            self._pag.scroll(int(amount), x=int(x), y=int(y))
        else:
            self._pag.scroll(int(amount))

    def key_down(self, key: str) -> None:
        self._pag.keyDown(key)

    def key_up(self, key: str) -> None:
        self._pag.keyUp(key)

    def press(self, key: str, modifiers: tuple[str, ...] | list[str] = ()) -> None:
        mods = [m for m in (modifiers or ()) if m]
        try:
            for m in mods:
                self._pag.keyDown(m)
            if len(key) == 1 and ord(key) > 127:
                self.type_text(key)
            else:
                self._pag.press(key)
        finally:
            for m in reversed(mods):
                try:
                    self._pag.keyUp(m)
                except Exception:
                    pass

    def type_text(self, text: str) -> None:
        """영문은 바로 타이핑, 한글 등은 클립보드 붙여넣기(Windows)."""
        if not text:
            return
        if all(ord(c) < 128 for c in text):
            self._pag.write(text, interval=0.01)
            return
        if sys.platform == "win32":
            previous = _win_clipboard_get()
            if _win_clipboard_set(text):
                try:
                    self._pag.hotkey("ctrl", "v")
                    time.sleep(0.05)
                finally:
                    if previous is not None:
                        _win_clipboard_set(previous)
                return
            raise InputBackendError(
                "한글 등 영문 외 문자를 입력하려면 클립보드에 접근해야 합니다. "
                "실행 중인 다른 프로그램을 확인해 주세요."
            )
        raise InputBackendError(
            "한글 등 영문 외 텍스트 입력은 Windows에서만 지원합니다. "
            "문자 대신 영문 키 입력으로 녹화해 주세요."
        )


def create_playback_backend() -> InputBackend:
    """실제 재생용 백엔드를 만든다. PyAutoGUI가 없으면 InputBackendError."""
    return PyAutoGUIBackend()


def get_default_backend(screen: tuple[int, int] | None = None) -> InputBackend:
    """가능하면 PyAutoGUI, 아니면 Mock 백엔드(헤드리스 환경용)."""
    try:
        return PyAutoGUIBackend()
    except Exception:
        return MockBackend(screen or get_screen_size())


# ===================================================================== 입력
class InputListener:
    """녹화용 입력 감시기의 공통 인터페이스."""

    def start(self) -> None:  # pragma: no cover - 인터페이스
        raise NotImplementedError

    def stop(self) -> None:  # pragma: no cover - 인터페이스
        raise NotImplementedError


class MockInputListener(InputListener):
    """테스트용: emit_* 메서드로 입력 이벤트를 직접 흉내 낸다."""

    def __init__(self, recorder, on_error: Callable[[Exception], None] | None = None):
        self.recorder = recorder
        self.on_error = on_error
        self.started = False

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.started = False

    def emit_move(self, x: int, y: int, t: float | None = None) -> None:
        self.recorder.on_mouse_move(x, y, t)

    def emit_click(self, x: int, y: int, button: str = "left", pressed: bool = True, t: float | None = None) -> None:
        self.recorder.on_mouse_click(x, y, button, pressed, t)

    def emit_scroll(self, x: int, y: int, dx: float = 0, dy: float = 0, t: float | None = None) -> None:
        self.recorder.on_mouse_scroll(x, y, dx, dy, t)

    def emit_key(self, key: str, pressed: bool = True, char: str | None = None,
                 is_modifier: bool | None = None, t: float | None = None) -> None:
        self.recorder.on_key(key, pressed, char, is_modifier, t)


class PynputInputListener(InputListener):
    """pynput으로 실제 마우스·키보드 입력을 감시해 Recorder에 전달한다."""

    def __init__(self, recorder, on_error: Callable[[Exception], None] | None = None):
        self.recorder = recorder
        self.on_error = on_error
        self._mouse_listener = None
        self._keyboard_listener = None
        self._started = False

    def start(self) -> None:
        if self._started:
            return
        try:
            from pynput import keyboard, mouse  # 지연 import
        except Exception as exc:
            raise InputBackendError(
                "녹화 기능을 사용하려면 pynput 패키지가 필요합니다.\n"
                "명령 프롬프트에서 'pip install pynput' 를 실행한 뒤 다시 시작해 주세요."
            ) from exc

        recorder = self.recorder

        def on_move(x, y):
            try:
                recorder.on_mouse_move(x, y)
            except Exception as exc:  # pragma: no cover - 방어적
                self._report(exc)

        def on_click(x, y, button, pressed):
            try:
                recorder.on_mouse_click(x, y, getattr(button, "name", str(button)), bool(pressed))
            except Exception as exc:  # pragma: no cover
                self._report(exc)

        def on_scroll(x, y, dx, dy):
            try:
                recorder.on_mouse_scroll(x, y, dx, dy)
            except Exception as exc:  # pragma: no cover
                self._report(exc)

        def on_press(key):
            try:
                name, char, is_mod = normalize_pynput_key(key)
                if name:
                    recorder.on_key(name, True, char, is_mod)
            except Exception as exc:  # pragma: no cover
                self._report(exc)

        def on_release(key):
            try:
                name, char, is_mod = normalize_pynput_key(key)
                if name:
                    recorder.on_key(name, False, char, is_mod)
            except Exception as exc:  # pragma: no cover
                self._report(exc)

        try:
            self._mouse_listener = mouse.Listener(on_move=on_move, on_click=on_click, on_scroll=on_scroll)
            self._keyboard_listener = keyboard.Listener(on_press=on_press, on_release=on_release)
            for listener in (self._mouse_listener, self._keyboard_listener):
                listener.daemon = True
                listener.start()
        except Exception as exc:
            self.stop()
            raise InputBackendError(
                "마우스·키보드 입력을 감시하지 못했습니다. 권한이나 보안 프로그램을 확인해 주세요.\n"
                f"({exc})"
            ) from exc
        self._started = True

    def _report(self, exc: Exception) -> None:
        if self.on_error is not None:
            try:
                self.on_error(exc)
            except Exception:
                pass

    def stop(self) -> None:
        for listener in (self._mouse_listener, self._keyboard_listener):
            if listener is not None:
                try:
                    listener.stop()
                except Exception:
                    pass
        self._mouse_listener = None
        self._keyboard_listener = None
        self._started = False

    @property
    def is_running(self) -> bool:
        return self._started


def input_backend_available() -> bool:
    """pynput 사용 가능 여부(import만 시도)."""
    try:
        import pynput  # noqa: F401
        return True
    except Exception:
        return False


def get_screen_size(default: tuple[int, int] = (1920, 1080)) -> tuple[int, int]:
    """현재 주 모니터 해상도. Windows에서는 실제 좌표와 같은 물리 픽셀을 우선한다."""
    try:
        import pyautogui

        w, h = pyautogui.size()
        if w > 0 and h > 0:
            return int(w), int(h)
    except Exception:
        pass
    try:
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
        if app is not None:
            screen = app.primaryScreen()
            if screen is not None:
                geo = screen.geometry()
                if geo.width() > 0 and geo.height() > 0:
                    return int(geo.width()), int(geo.height())
    except Exception:
        pass
    return (int(default[0]), int(default[1]))
