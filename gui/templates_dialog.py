"""매크로 라이브러리 대화상자(기본 템플릿 + 내 매크로 + 기본 예제)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.templates import build_template, list_templates
from storage.macro_file import LibraryEntry, MacroFileError, MacroFileStore, MacroLibrary, summarize_macro
from models.macro import Macro
from .widgets import repolish

SOURCE_LABELS = {"template": "기본 템플릿", "example": "기본 예제", "user": "내 라이브러리"}
REPEAT_FILTERS = ["전체", "기본 템플릿", "내 라이브러리", "기본 예제"]


class MacroLibraryDialog(QDialog):
    """매크로를 고르거나 내 라이브러리를 관리하는 대화상자."""

    def __init__(
        self,
        library: MacroLibrary,
        screen_size: tuple[int, int] = (1920, 1080),
        current_macro: Macro | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.library = library
        self.screen_size = screen_size
        self.current_macro = current_macro
        self.chosen_macro: Macro | None = None
        self._entries: list[LibraryEntry] = []
        self._current_entry: LibraryEntry | None = None
        self._current_macro_preview: Macro | None = None

        self.setWindowTitle("매크로 라이브러리")
        self.setModal(True)
        self.resize(860, 600)
        self.setMinimumSize(720, 500)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 12)
        root.setSpacing(10)

        head = QHBoxLayout()
        title = QLabel("매크로 라이브러리", self)
        title.setProperty("role", "title")
        head.addWidget(title)
        head.addStretch(1)
        self.combo_filter = QComboBox(self)
        self.combo_filter.addItems(REPEAT_FILTERS)
        self.combo_filter.currentIndexChanged.connect(self._apply_filter)
        head.addWidget(self.combo_filter)
        self.search_edit = QLineEdit(self)
        self.search_edit.setPlaceholderText("이름·설명 검색")
        self.search_edit.setFixedWidth(200)
        self.search_edit.textChanged.connect(self._apply_filter)
        head.addWidget(self.search_edit)
        root.addLayout(head)

        splitter = QSplitter(Qt.Orientation.Horizontal, self)
        root.addWidget(splitter, 1)

        # 왼쪽 목록
        self.list_widget = QListWidget(splitter)
        self.list_widget.setMinimumWidth(240)
        self.list_widget.currentRowChanged.connect(self._on_selected)
        splitter.addWidget(self.list_widget)

        # 오른쪽 상세
        right = QWidget(splitter)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(12, 0, 0, 0)
        rl.setSpacing(6)
        self.name_label = QLabel("항목을 선택하세요", right)
        self.name_label.setStyleSheet("font-size: 16px; font-weight: 700;")
        rl.addWidget(self.name_label)
        self.source_label = QLabel("", right)
        self.source_label.setProperty("muted", "true")
        rl.addWidget(self.source_label)
        self.desc_label = QLabel("", right)
        self.desc_label.setWordWrap(True)
        rl.addWidget(self.desc_label)
        self.info_label = QLabel("", right)
        self.info_label.setProperty("muted", "true")
        rl.addWidget(self.info_label)
        self.preview_table = QTableWidget(0, 4, right)
        self.preview_table.setHorizontalHeaderLabels(["#", "동작 유형", "입력 내용", "좌표"])
        self.preview_table.verticalHeader().setVisible(False)
        self.preview_table.verticalHeader().setDefaultSectionSize(24)
        self.preview_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.preview_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.preview_table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.preview_table.setShowGrid(False)
        self.preview_table.setAlternatingRowColors(True)
        hdr = self.preview_table.horizontalHeader()
        hdr.setHighlightSections(False)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.preview_table.setColumnWidth(0, 40)
        self.preview_table.setColumnWidth(1, 100)
        self.preview_table.setColumnWidth(3, 90)
        rl.addWidget(self.preview_table, 1)

        manage_row = QHBoxLayout()
        self.btn_save_current = QPushButton("현재 매크로를 라이브러리에 저장", right)
        self.btn_save_current.clicked.connect(self._save_current)
        self.btn_save_current.setEnabled(current_macro is not None)
        self.btn_duplicate = QPushButton("복제", right)
        self.btn_duplicate.clicked.connect(self._duplicate)
        self.btn_rename = QPushButton("이름 바꾸기", right)
        self.btn_rename.clicked.connect(self._rename)
        self.btn_delete = QPushButton("삭제", right)
        self.btn_delete.setProperty("role", "danger")
        self.btn_delete.clicked.connect(self._delete)
        manage_row.addWidget(self.btn_save_current)
        manage_row.addStretch(1)
        manage_row.addWidget(self.btn_duplicate)
        manage_row.addWidget(self.btn_rename)
        manage_row.addWidget(self.btn_delete)
        rl.addLayout(manage_row)

        splitter.addWidget(right)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([260, 560])

        bottom = QHBoxLayout()
        note = QLabel("템플릿은 현재 화면 해상도에 맞는 좌표로 만들어집니다. 불러온 뒤 자유롭게 편집하세요.", self)
        note.setProperty("muted", "true")
        bottom.addWidget(note)
        bottom.addStretch(1)
        self.btn_cancel = QPushButton("닫기", self)
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_load = QPushButton("불러오기", self)
        self.btn_load.setProperty("role", "primary")
        repolish(self.btn_load)
        self.btn_load.setMinimumWidth(100)
        self.btn_load.setDefault(True)
        self.btn_load.clicked.connect(self._load_selected)
        bottom.addWidget(self.btn_cancel)
        bottom.addWidget(self.btn_load)
        root.addLayout(bottom)

        self._reload_entries()

    # ------------------------------------------------------------ 목록
    def _reload_entries(self) -> None:
        entries: list[LibraryEntry] = []
        for info in list_templates(self.screen_size):
            entries.append(
                LibraryEntry(
                    name=info.title,
                    description=info.description,
                    source="template",
                    key=info.key,
                    action_count=info.action_count,
                    meta={"repeat": info.repeat_summary, "category": info.category},
                )
            )
        entries.extend(self.library.list_entries())
        self._entries = entries
        self._apply_filter()

    def _apply_filter(self) -> None:
        text = self.search_edit.text().strip().lower()
        idx = self.combo_filter.currentIndex()
        want_source = {1: "template", 2: "user", 3: "example"}.get(idx)
        self.list_widget.blockSignals(True)
        self.list_widget.clear()
        for i, e in enumerate(self._entries):
            if want_source and e.source != want_source:
                continue
            if text and text not in e.name.lower() and text not in (e.description or "").lower():
                continue
            item = QListWidgetItem(f"{e.name}   ·  {SOURCE_LABELS.get(e.source, e.source)}")
            item.setData(Qt.ItemDataRole.UserRole, i)
            self.list_widget.addItem(item)
        self.list_widget.blockSignals(False)
        if self.list_widget.count():
            self.list_widget.setCurrentRow(0)
        else:
            self._on_selected(-1)

    def _on_selected(self, row: int) -> None:
        if row < 0:
            self._current_entry = None
            self._current_macro_preview = None
            self.name_label.setText("항목이 없습니다")
            self.source_label.setText("")
            self.desc_label.setText("검색어나 필터를 바꿔 보세요.")
            self.info_label.setText("")
            self.preview_table.setRowCount(0)
            self.btn_load.setEnabled(False)
            self._update_manage_buttons()
            return
        item = self.list_widget.item(row)
        idx = item.data(Qt.ItemDataRole.UserRole)
        entry: LibraryEntry = self._entries[idx]
        self._current_entry = entry
        self.btn_load.setEnabled(True)
        self.name_label.setText(entry.name)
        self.source_label.setText(f"출처: {SOURCE_LABELS.get(entry.source, entry.source)}")
        self.desc_label.setText(entry.description or "설명이 없습니다.")

        macro: Macro | None = None
        try:
            if entry.source == "template":
                macro = build_template(entry.key, self.screen_size)
            elif entry.path:
                macro = MacroFileStore.load(entry.path)
        except MacroFileError as exc:
            self.desc_label.setText(f"파일을 읽을 수 없습니다: {exc.message}")
        except Exception as exc:  # noqa: BLE001
            self.desc_label.setText(f"미리보기를 만들 수 없습니다: {exc}")
        self._current_macro_preview = macro

        self.preview_table.setRowCount(0)
        if macro is not None:
            info = summarize_macro(macro)
            mode_label = macro.playback.mode_label
            count = macro.playback.repeat_count if macro.playback.repeat_mode == "count" else ""
            repeat = f"{mode_label} {count}" if count else mode_label
            self.info_label.setText(
                f"동작 {len(macro.actions)}개 · 반복: {repeat} · "
                f"녹화 해상도 {macro.screen_width}×{macro.screen_height}"
            )
            shown = macro.actions[:80]
            self.preview_table.setRowCount(len(shown))
            for r, a in enumerate(shown):
                vals = [str(r + 1), a.type_label, a.detail_text(), a.coord_text()]
                for c, val in enumerate(vals):
                    cell = QTableWidgetItem(val)
                    if c in (0, 3):
                        cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    self.preview_table.setItem(r, c, cell)
        self._update_manage_buttons()

    def _update_manage_buttons(self) -> None:
        e = self._current_entry
        is_user = e is not None and e.source == "user" and bool(e.path)
        is_file = e is not None and bool(e.path)
        self.btn_rename.setEnabled(is_user)
        self.btn_delete.setEnabled(is_user)
        self.btn_duplicate.setEnabled(is_file)

    # ------------------------------------------------------------ 동작
    def _load_selected(self) -> None:
        macro = self._current_macro_preview
        if macro is None:
            QMessageBox.warning(self, "불러오기", "불러올 수 있는 매크로가 아닙니다.")
            return
        self.chosen_macro = macro.clone()
        self.accept()

    def _save_current(self) -> None:
        if self.current_macro is None:
            return
        try:
            path = self.library.save_copy(self.current_macro)
        except MacroFileError as exc:
            QMessageBox.warning(self, "저장 실패", exc.message)
            return
        self._reload_entries()
        QMessageBox.information(self, "라이브러리 저장", f"내 라이브러리에 저장했습니다.\n{path}")

    def _duplicate(self) -> None:
        e = self._current_entry
        if e is None or not e.path:
            return
        try:
            path = self.library.duplicate(e.path)
        except MacroFileError as exc:
            QMessageBox.warning(self, "복제 실패", exc.message)
            return
        self._reload_entries()
        QMessageBox.information(self, "복제", f"복사본을 만들었습니다.\n{path}")

    def _rename(self) -> None:
        e = self._current_entry
        if e is None or not e.path:
            return
        new_name, ok = QInputDialog.getText(self, "이름 바꾸기", "새 매크로 이름:", text=e.name)
        if not ok or not new_name.strip():
            return
        try:
            self.library.rename(e.path, new_name.strip())
        except MacroFileError as exc:
            QMessageBox.warning(self, "이름 바꾸기 실패", exc.message)
            return
        self._reload_entries()

    def _delete(self) -> None:
        e = self._current_entry
        if e is None or not e.path:
            return
        ans = QMessageBox.question(self, "삭제", f"'{e.name}'을(를) 내 라이브러리에서 삭제할까요?")
        if ans != QMessageBox.StandardButton.Yes:
            return
        try:
            self.library.delete(e.path)
        except MacroFileError as exc:
            QMessageBox.warning(self, "삭제 실패", exc.message)
            return
        self._reload_entries()
