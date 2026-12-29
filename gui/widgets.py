"""공용 위젯(단축키 입력 칸, 통계 카드, 안내 배너)."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QVBoxLayout, QHBoxLayout, QSizePolicy

from core.hotkey_manager import HotkeyError, format_hotkey, hotkey_display, normalize_hotkey


def repolish(widget) -> None:
    """동적으로 바꾼 스타일 속성(property)을 다시 적용한다."""
    try:
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()
    except Exception:
        pass


def set_role(widget, role: str) -> None:
    widget.setProperty("role", role)
    repolish(widget)


def _qt_key_to_name(key: int) -> str | None:
    """Qt 키 코드 → 프로그램 표준 키 이름."""
    if Qt.Key.Key_F1 <= key <= Qt.Key.Key_F35:
        return f"f{key - Qt.Key.Key_F1 + 1}"
    mapping = {
        Qt.Key.Key_Escape: "esc",
        Qt.Key.Key_Tab: "tab",
        Qt.Key.Key_Backspace: "backspace",
        Qt.Key.Key_Return: "enter",
        Qt.Key.Key_Enter: "enter",
        Qt.Key.Key_Space: "space",
        Qt.Key.Key_Pause: "pause",
        Qt.Key.Key_Print: "printscreen",
        Qt.Key.Key_Insert: "insert",
        Qt.Key.Key_Delete: "delete",
        Qt.Key.Key_Home: "home",
        Qt.Key.Key_End: "end",
        Qt.Key.Key_PageUp: "pageup",
        Qt.Key.Key_PageDown: "pagedown",
        Qt.Key.Key_Up: "up",
        Qt.Key.Key_Down: "down",
        Qt.Key.Key_Left: "left",
        Qt.Key.Key_Right: "right",
    }
    if key in mapping:
        return mapping[key]
    if Qt.Key.Key_A <= key <= Qt.Key.Key_Z:
        return chr(key - Qt.Key.Key_A + ord("a"))
    if Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
        return chr(key)
    return None


class HotkeyEdit(QPushButton):
    """클릭한 뒤 원하는 키 조합을 누르면 단축키로 등록되는 버튼."""

    hotkeyChanged = Signal(str)

    def __init__(self, hotkey: str = "", parent=None):
        super().__init__(parent)
        self._hotkey = (hotkey or "").strip().lower()
        self._capturing = False
        self.setMinimumWidth(150)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setToolTip("클릭한 뒤 원하는 키를 누르세요. (Esc: 취소)")
        self.clicked.connect(self._begin_capture)
        self._refresh()

    def hotkey(self) -> str:
        return self._hotkey

    def set_hotkey(self, hotkey: str) -> None:
        self._hotkey = (hotkey or "").strip().lower()
        self._capturing = False
        self._refresh()

    def is_capturing(self) -> bool:
        return self._capturing

    def _refresh(self) -> None:
        self.setText(hotkey_display(self._hotkey) if self._hotkey else "누르세요")

    def _begin_capture(self) -> None:
        self._capturing = True
        self.setText("키를 누르세요…")
        self.setFocus(Qt.FocusReason.MouseFocusReason)

    def _cancel_capture(self) -> None:
        self._capturing = False
        self._refresh()

    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt 이름)
        if not self._capturing:
            super().keyPressEvent(event)
            return
        key = event.key()
        mods = event.modifiers()
        if key in (
            Qt.Key.Key_Control, Qt.Key.Key_Shift, Qt.Key.Key_Alt,
            Qt.Key.Key_Meta, Qt.Key.Key_AltGr, Qt.Key.Key_CapsLock,
        ):
            event.accept()
            return
        if key == Qt.Key.Key_Escape and not mods & Qt.KeyboardModifier.ShiftModifier:
            self._cancel_capture()
            event.accept()
            return
        name = _qt_key_to_name(key)
        if name is None:
            event.accept()
            return
        mod_names: list[str] = []
        if mods & Qt.KeyboardModifier.ControlModifier:
            mod_names.append("ctrl")
        if mods & Qt.KeyboardModifier.AltModifier:
            mod_names.append("alt")
        if mods & Qt.KeyboardModifier.ShiftModifier:
            mod_names.append("shift")
        if mods & Qt.KeyboardModifier.MetaModifier:
            mod_names.append("win")
        try:
            normalized = normalize_hotkey(format_hotkey(mod_names, name))
        except HotkeyError:
            self.setText("사용할 수 없는 조합")
            event.accept()
            return
        self._hotkey = normalized
        self._capturing = False
        self._refresh()
        self.hotkeyChanged.emit(normalized)
        event.accept()

    def focusOutEvent(self, event) -> None:  # noqa: N802
        if self._capturing:
            self._cancel_capture()
        super().focusOutEvent(event)


class StatCard(QFrame):
    """실행 전 미리보기의 숫자 카드."""

    def __init__(self, title: str, value: str = "–", hint: str = "", parent=None):
        super().__init__(parent)
        self.setProperty("role", "stat-card")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(2)
        self.title_label = QLabel(title, self)
        self.title_label.setProperty("role", "section")
        self.value_label = QLabel(value, self)
        self.value_label.setProperty("role", "value")
        self.hint_label = QLabel(hint, self)
        self.hint_label.setProperty("muted", "true")
        self.hint_label.setStyleSheet("font-size: 11px;")
        lay.addWidget(self.title_label)
        lay.addWidget(self.value_label)
        if hint:
            lay.addWidget(self.hint_label)

    def set_value(self, value: str, hint: str | None = None) -> None:
        self.value_label.setText(value)
        if hint is not None:
            self.hint_label.setText(hint)


class Banner(QFrame):
    """안내/경고/오류 배너."""

    def __init__(self, text: str = "", level: str = "info", parent=None):
        super().__init__(parent)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(12, 8, 12, 8)
        self.label = QLabel(text, self)
        self.label.setWordWrap(True)
        self.label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._layout.addWidget(self.label)
        self.set_level(level)

    def set_level(self, level: str) -> None:
        self._level = level
        self.setProperty("role", f"banner-{level}")
        self.style().unpolish(self)
        self.style().polish(self)

    def set_text(self, text: str, level: str | None = None) -> None:
        self.label.setText(text)
        if level:
            self.set_level(level)
