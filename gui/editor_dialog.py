"""동작 편집 대화상자(추가/수정)와 매크로 정보 대화상자."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from models.action import Action, ActionType, BUTTONS, BUTTON_LABELS, TYPE_LABELS
from storage.validator import (
    MAX_COORD,
    MAX_DELAY_MS,
    MAX_TEXT_LENGTH,
    is_valid_key_name,
)
from .widgets import repolish

COORD_TYPES = {
    ActionType.MOVE.value, ActionType.CLICK.value, ActionType.DOUBLE_CLICK.value,
    ActionType.MOUSE_DOWN.value, ActionType.MOUSE_UP.value, ActionType.SCROLL.value,
}
BUTTON_TYPES = {
    ActionType.CLICK.value, ActionType.DOUBLE_CLICK.value,
    ActionType.MOUSE_DOWN.value, ActionType.MOUSE_UP.value,
}
KEY_TYPES = {ActionType.KEY_DOWN.value, ActionType.KEY_UP.value, ActionType.KEY_PRESS.value}

TYPE_ORDER = [
    ActionType.CLICK.value,
    ActionType.DOUBLE_CLICK.value,
    ActionType.MOVE.value,
    ActionType.MOUSE_DOWN.value,
    ActionType.MOUSE_UP.value,
    ActionType.SCROLL.value,
    ActionType.KEY_PRESS.value,
    ActionType.KEY_DOWN.value,
    ActionType.KEY_UP.value,
    ActionType.KEY_TYPE.value,
    ActionType.WAIT.value,
]


class ActionEditorDialog(QDialog):
    """동작 하나를 새로 추가하거나 수정하는 대화상자."""

    def __init__(self, action: Action | None = None, *, default_type: str = ActionType.CLICK.value,
                 insert_number: int | None = None, parent=None):
        super().__init__(parent)
        self._original = action.clone(fresh_id=False) if action is not None else None
        self._result_action: Action | None = None
        editing = action is not None
        self.setWindowTitle("동작 편집" if editing else "동작 추가")
        self.setModal(True)
        self.setMinimumWidth(490)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(10)

        title = QLabel("동작 편집" if editing else "새 동작 추가", self)
        title.setProperty("role", "title")
        root.addWidget(title)
        if insert_number is not None and not editing:
            sub = QLabel(f"{insert_number + 1}번째 위치에 추가됩니다.", self)
            sub.setProperty("muted", "true")
            root.addWidget(sub)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(9)
        root.addLayout(form)

        # 동작 유형
        self.type_combo = QComboBox(self)
        for t in TYPE_ORDER:
            self.type_combo.addItem(TYPE_LABELS[t], t)
        form.addRow("동작 유형", self.type_combo)

        # 이름표
        self.label_edit = QLineEdit(self)
        self.label_edit.setPlaceholderText("선택 사항 — 예: 로그인 버튼")
        self.label_edit.setMaxLength(100)
        form.addRow("이름", self.label_edit)

        # 좌표
        self.x_spin = QSpinBox(self)
        self.y_spin = QSpinBox(self)
        for sp in (self.x_spin, self.y_spin):
            sp.setRange(0, MAX_COORD)
            sp.setSingleStep(10)
            sp.setMinimumWidth(110)
        self.btn_cursor = QPushButton("현재 커서 위치", self)
        self.btn_cursor.clicked.connect(self._grab_cursor)
        coord_row = QWidget(self)
        cl = QHBoxLayout(coord_row)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(6)
        cl.addWidget(QLabel("X", coord_row))
        cl.addWidget(self.x_spin)
        cl.addWidget(QLabel("Y", coord_row))
        cl.addWidget(self.y_spin)
        cl.addWidget(self.btn_cursor)
        cl.addStretch(1)
        form.addRow("좌표", coord_row)
        self._coord_row = coord_row

        # 버튼
        self.button_combo = QComboBox(self)
        for b in BUTTONS:
            self.button_combo.addItem(BUTTON_LABELS[b], b)
        form.addRow("마우스 버튼", self.button_combo)

        # 스크롤
        self.scroll_spin = QSpinBox(self)
        self.scroll_spin.setRange(-100, 100)
        self.scroll_spin.setSuffix(" 칸  (양수: 위, 음수: 아래)")
        form.addRow("스크롤 양", self.scroll_spin)

        # 키
        self.key_combo = QComboBox(self)
        self.key_combo.setEditable(True)
        self.key_combo.addItems([
            "enter", "tab", "space", "backspace", "delete", "esc", "up", "down", "left", "right",
            "home", "end", "pageup", "pagedown", "insert", "f1", "f2", "f5", "f12",
        ])
        self.key_combo.setCurrentText("enter")
        self.key_combo.setToolTip("한 글자(a, 1 등) 또는 enter, tab, f5 같은 키 이름")
        form.addRow("키", self.key_combo)

        mods_row = QWidget(self)
        ml = QHBoxLayout(mods_row)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(10)
        self.mod_checks: dict[str, QCheckBox] = {}
        for m, label in (("ctrl", "Ctrl"), ("alt", "Alt"), ("shift", "Shift"), ("win", "Win")):
            cb = QCheckBox(label, mods_row)
            self.mod_checks[m] = cb
            ml.addWidget(cb)
        ml.addStretch(1)
        form.addRow("조합키", mods_row)
        self._mods_row = mods_row

        # 텍스트
        self.text_edit = QPlainTextEdit(self)
        self.text_edit.setPlaceholderText("입력할 문장을 적으세요(한글 가능, Windows에서는 붙여넣기로 입력)")
        self.text_edit.setFixedHeight(84)
        form.addRow("텍스트", self.text_edit)

        # 대기시간
        self.delay_spin = QSpinBox(self)
        self.delay_spin.setRange(0, MAX_DELAY_MS)
        self.delay_spin.setSingleStep(50)
        self.delay_spin.setSuffix(" ms")
        self.delay_spin.setMinimumWidth(130)
        delay_row = QWidget(self)
        dl = QHBoxLayout(delay_row)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.setSpacing(6)
        dl.addWidget(self.delay_spin)
        for v in (0, 500, 1000):
            b = QPushButton(f"{v} ms", delay_row)
            b.setProperty("role", "ghost")
            b.setFixedWidth(60)
            b.setStyleSheet("padding: 2px 2px;")
            b.setToolTip(f"대기시간을 {v} ms로")
            b.clicked.connect(lambda _=False, val=v: self.delay_spin.setValue(val))
            dl.addWidget(b)
        dl.addStretch(1)
        form.addRow("대기시간", delay_row)

        hint = QLabel("대기시간은 이 동작을 하기 전에 기다리는 시간입니다.", self)
        hint.setProperty("muted", "true")
        root.addWidget(hint)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self)
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok_btn.setText("확인")
        ok_btn.setProperty("role", "primary")
        repolish(ok_btn)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("취소")
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

        # 초기값
        if self._original is not None:
            self._fill_from(self._original)
        else:
            self._set_type(default_type)
            self.delay_spin.setValue(0)

        self.type_combo.currentIndexChanged.connect(self._on_type_changed)
        self._on_type_changed()

    # ------------------------------------------------------------ 채우기/읽기
    def _fill_from(self, a: Action) -> None:
        idx = self.type_combo.findData(a.type)
        if idx >= 0:
            self.type_combo.setCurrentIndex(idx)
        self.label_edit.setText(a.label or "")
        if a.x is not None:
            self.x_spin.setValue(max(0, min(MAX_COORD, int(a.x))))
        if a.y is not None:
            self.y_spin.setValue(max(0, min(MAX_COORD, int(a.y))))
        bidx = self.button_combo.findData(a.button or "left")
        if bidx >= 0:
            self.button_combo.setCurrentIndex(bidx)
        if a.type == ActionType.SCROLL.value:
            self.scroll_spin.setValue(max(-100, min(100, int(a.scroll_amount or 0))))
        if a.type in KEY_TYPES:
            self.key_combo.setCurrentText(a.key or "")
            for m, cb in self.mod_checks.items():
                cb.setChecked(m in (a.modifiers or []))
        if a.type == ActionType.KEY_TYPE.value:
            self.text_edit.setPlainText(a.text or "")
        if a.type == ActionType.WAIT.value:
            self.delay_spin.setValue(max(0, int(a.delay_ms)))
        else:
            self.delay_spin.setValue(max(0, int(a.delay_ms)))

    def _set_type(self, atype: str) -> None:
        idx = self.type_combo.findData(atype)
        if idx >= 0:
            self.type_combo.setCurrentIndex(idx)

    def _grab_cursor(self) -> None:
        pos = QCursor.pos()
        self.x_spin.setValue(max(0, pos.x()))
        self.y_spin.setValue(max(0, pos.y()))

    def _on_type_changed(self) -> None:
        t = self.type_combo.currentData()
        show_coord = t in COORD_TYPES
        show_button = t in BUTTON_TYPES
        show_key = t in KEY_TYPES
        show_text = t == ActionType.KEY_TYPE.value
        show_scroll = t == ActionType.SCROLL.value
        self._show_field(self._coord_row, show_coord)
        self._show_field(self.button_combo, show_button)
        self._show_field(self.key_combo, show_key)
        self._show_field(self._mods_row, show_key)
        self._show_field(self.text_edit, show_text)
        self._show_field(self.scroll_spin, show_scroll)

    def _show_field(self, widget: QWidget, visible: bool) -> None:
        widget.setVisible(visible)
        # QFormLayout 라벨 위젯 찾기
        for layout in self.findChildren(QFormLayout):
            lbl = layout.labelForField(widget)
            if lbl is not None:
                lbl.setVisible(visible)
                break

    # ------------------------------------------------------------ 확인
    def _on_accept(self) -> None:
        try:
            action = self._build()
        except ValueError as exc:
            QMessageBox.warning(self, "입력 확인", str(exc))
            return
        self._result_action = action
        self.accept()

    def _build(self) -> Action:
        t = self.type_combo.currentData()
        label = self.label_edit.text().strip()[:100]
        delay = int(self.delay_spin.value())

        if self._original is not None:
            action = self._original.clone(fresh_id=False)
            action.type = t
            action.label = label
            action.delay_ms = delay
            # 유형이 바뀌면 안 쓰는 필드 정리
            if t not in COORD_TYPES:
                action.x = None
                action.y = None
            if t not in BUTTON_TYPES:
                action.button = None
            if t not in KEY_TYPES:
                action.key = None
                action.modifiers = []
            if t != ActionType.KEY_TYPE.value:
                action.text = None
            if t != ActionType.SCROLL.value:
                action.scroll_amount = None
        else:
            action = Action(type=t, delay_ms=delay, label=label)

        if t in COORD_TYPES:
            action.x = int(self.x_spin.value())
            action.y = int(self.y_spin.value())
        if t in BUTTON_TYPES:
            action.button = self.button_combo.currentData() or "left"
        if t == ActionType.SCROLL.value:
            amount = int(self.scroll_spin.value())
            if amount == 0:
                raise ValueError("스크롤 양은 0이 될 수 없습니다. 양수(위) 또는 음수(아래)로 적어 주세요.")
            action.scroll_amount = amount
        if t in KEY_TYPES:
            key = self.key_combo.currentText().strip()
            if not key:
                raise ValueError("키를 입력해 주세요. (예: a, enter, f5)")
            key_norm = key.lower() if len(key) > 1 else key
            if not is_valid_key_name(key_norm):
                raise ValueError(
                    "허용되지 않은 키 이름입니다.\n"
                    "한 글자(a, 1 등) 또는 enter, tab, space, backspace, delete, esc, 방향키, "
                    "home, end, pageup, pagedown, insert, f1~f24 중 하나를 적어 주세요."
                )
            action.key = key_norm
            action.modifiers = [m for m, cb in self.mod_checks.items() if cb.isChecked()]
        if t == ActionType.KEY_TYPE.value:
            text = self.text_edit.toPlainText()
            if not text.strip():
                raise ValueError("입력할 텍스트를 적어 주세요.")
            if len(text) > MAX_TEXT_LENGTH:
                raise ValueError(f"텍스트는 최대 {MAX_TEXT_LENGTH:,}자까지 입력할 수 있습니다.")
            action.text = text
        if t == ActionType.WAIT.value and action.delay_ms <= 0:
            raise ValueError("대기 동작은 대기시간을 1ms 이상으로 정해 주세요.")
        return action

    def action(self) -> Action | None:
        """확인을 누른 뒤 편집된 동작."""
        return self._result_action


class MacroInfoDialog(QDialog):
    """매크로 이름·설명을 바꾸는 작은 대화상자."""

    def __init__(self, name: str, description: str, info_lines: list[str] | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("매크로 정보")
        self.setModal(True)
        self.setMinimumWidth(420)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(10)

        title = QLabel("매크로 정보", self)
        title.setProperty("role", "title")
        root.addWidget(title)

        form = QFormLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        self.name_edit = QLineEdit(name, self)
        self.name_edit.setMaxLength(100)
        form.addRow("매크로 이름", self.name_edit)
        self.desc_edit = QPlainTextEdit(description or "", self)
        self.desc_edit.setFixedHeight(80)
        form.addRow("설명", self.desc_edit)
        root.addLayout(form)

        for line in info_lines or []:
            lbl = QLabel(line, self)
            lbl.setProperty("muted", "true")
            lbl.setWordWrap(True)
            root.addWidget(lbl)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("확인")
        buttons.button(QDialogButtonBox.StandardButton.Ok).setProperty("role", "primary")
        buttons.button(QDialogButtonBox.StandardButton.Ok).style().polish(buttons.button(QDialogButtonBox.StandardButton.Ok))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("취소")
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _on_accept(self) -> None:
        if not self.name_edit.text().strip():
            QMessageBox.warning(self, "입력 확인", "매크로 이름을 입력해 주세요.")
            return
        self.accept()

    def values(self) -> tuple[str, str]:
        return self.name_edit.text().strip()[:100], self.desc_edit.toPlainText().strip()[:1000]
