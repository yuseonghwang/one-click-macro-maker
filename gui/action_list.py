"""매크로 동작 목록 표(ActionTable)."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal, QPoint
from PySide6.QtGui import QBrush, QColor, QAction
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QMenu,
    QTableWidget,
    QTableWidgetItem,
    QTableWidgetSelectionRange,
)

from models.action import Action, TYPE_LABELS
from . import theme

COLUMNS = ["#", "동작 유형", "입력 내용", "좌표", "대기(ms)", "시각(ms)", "이름"]


class ActionTable(QTableWidget):
    """동작 목록을 보여 주고 선택·편집 요청을 신호로 알린다."""

    selectionChangedIndices = Signal(list)
    editRequested = Signal(int)
    copyRequested = Signal(list)
    pasteRequested = Signal(int)
    deleteRequested = Signal(list)
    duplicateRequested = Signal(list)
    moveUpRequested = Signal(list)
    moveDownRequested = Signal(list)
    addRequested = Signal(int)
    runFromRequested = Signal(int)

    def __init__(self, parent=None):
        super().__init__(0, len(COLUMNS), parent)
        self._actions: list[Action] = []
        self._playhead: int | None = None
        self._type_colors: dict[str, QColor] = {}

        self.setHorizontalHeaderLabels(COLUMNS)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(30)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)

        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.Fixed)
        self.setColumnWidth(0, 46)
        self.setColumnWidth(1, 104)
        self.setColumnWidth(3, 96)
        self.setColumnWidth(4, 82)
        self.setColumnWidth(5, 82)
        self.setColumnWidth(6, 120)

        self.itemSelectionChanged.connect(self._on_selection_changed)
        self.cellDoubleClicked.connect(lambda row, _col: self.editRequested.emit(row))
        self.customContextMenuRequested.connect(self._show_context_menu)

    # ------------------------------------------------------------ 데이터
    def actions(self) -> list[Action]:
        return self._actions

    def set_actions(self, actions: list[Action]) -> None:
        self._actions = actions
        self._playhead = None
        self.refresh()

    def refresh(self, keep_selection: bool = True) -> None:
        selected = self.selected_indices() if keep_selection else []
        sb = self.verticalScrollBar()
        scroll = sb.value()
        self.blockSignals(True)
        self.setRowCount(len(self._actions))
        for row, a in enumerate(self._actions):
            self._fill_row(row, a)
        self.blockSignals(False)
        # 선택 복원
        self.blockSignals(True)
        self.clearSelection()
        for i in selected:
            if 0 <= i < len(self._actions):
                self.setRangeSelected(QTableWidgetSelectionRange(i, 0, i, len(COLUMNS) - 1), True)
        self.blockSignals(False)
        sb.setValue(min(scroll, sb.maximum()))
        self.selectionChangedIndices.emit(self.selected_indices())

    def _fill_row(self, row: int, a: Action) -> None:
        pal = theme.current_palette()
        marker = "▶" if self._playhead == row else str(row + 1)
        values = [
            marker,
            a.type_label,
            a.detail_text(),
            a.coord_text(),
            f"{a.delay_ms:,}" if a.type != "wait" else f"{a.delay_ms:,}",
            f"{a.time_ms:,}",
            a.label or "",
        ]
        for col, text in enumerate(values):
            item = self.item(row, col)
            if item is None:
                item = QTableWidgetItem(text)
                self.setItem(row, col, item)
            else:
                item.setText(text)
            if col == 0:
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                item.setForeground(QBrush(QColor(pal["accent"] if self._playhead == row else pal["text_muted"])))
            elif col in (4, 5):
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            elif col == 3:
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if col == 1:
                item.setForeground(QBrush(self._color_for_type(a.type)))
            item.setToolTip(f"{row + 1}. {a.describe()}\n대기 {a.delay_ms:,} ms · 시각 {a.time_ms:,} ms")

    def _color_for_type(self, atype: str) -> QColor:
        pal = theme.current_palette()
        t = atype
        if t in ("move",):
            col = pal["text_muted"]
        elif t in ("click", "double_click", "mouse_down", "mouse_up"):
            col = pal["accent"]
        elif t == "scroll":
            col = "#b98cff" if pal["name"] == "dark" else "#7c3aed"
        elif t in ("key_down", "key_up", "key_press", "key_type"):
            col = pal["success"]
        else:
            col = pal["warning"]
        return QColor(col)

    # ------------------------------------------------------------ 선택
    def selected_indices(self) -> list[int]:
        rows = {idx.row() for idx in self.selectedIndexes()}
        return sorted(rows)

    def select_indices(self, indices: list[int]) -> None:
        self.blockSignals(True)
        self.clearSelection()
        for i in indices:
            if 0 <= i < self.rowCount():
                self.setRangeSelected(QTableWidgetSelectionRange(i, 0, i, len(COLUMNS) - 1), True)
        if indices:
            self.scrollToItem(self.item(indices[0], 0))
        self.blockSignals(False)
        self.selectionChangedIndices.emit(self.selected_indices())

    def _on_selection_changed(self) -> None:
        self.selectionChangedIndices.emit(self.selected_indices())

    # ------------------------------------------------------------ 재생 위치 표시
    def set_playhead(self, index: int | None) -> None:
        prev = self._playhead
        self._playhead = index
        for r in (prev, index):
            if r is not None and 0 <= r < len(self._actions):
                self._fill_row(r, self._actions[r])
        if index is not None and 0 <= index < self.rowCount():
            item = self.item(index, 0)
            if item is not None:
                self.scrollToItem(item, QAbstractItemView.ScrollHint.PositionAtCenter)

    # ------------------------------------------------------------ 우클릭 메뉴
    def _show_context_menu(self, pos: QPoint) -> None:
        row = self.rowAt(pos.y())
        if row >= 0 and row not in self.selected_indices():
            self.select_indices([row])
        sel = self.selected_indices()
        menu = QMenu(self)

        act_edit = QAction("동작 편집…", menu)
        act_edit.setEnabled(len(sel) == 1)
        act_edit.triggered.connect(lambda: self.editRequested.emit(sel[0]) if sel else None)
        menu.addAction(act_edit)

        act_run = QAction("선택한 동작부터 실행", menu)
        act_run.setEnabled(len(sel) == 1)
        act_run.triggered.connect(lambda: self.runFromRequested.emit(sel[0]) if sel else None)
        menu.addAction(act_run)
        menu.addSeparator()

        act_add = QAction("이 위치에 동작 추가…", menu)
        target = sel[0] if sel else len(self._actions)
        act_add.triggered.connect(lambda: self.addRequested.emit(target))
        menu.addAction(act_add)
        menu.addSeparator()

        act_dup = QAction("복제", menu)
        act_dup.setEnabled(bool(sel))
        act_dup.triggered.connect(lambda: self.duplicateRequested.emit(sel))
        menu.addAction(act_dup)

        act_copy = QAction("복사", menu)
        act_copy.setEnabled(bool(sel))
        act_copy.triggered.connect(lambda: self.copyRequested.emit(sel))
        menu.addAction(act_copy)

        act_paste = QAction("붙여넣기 (이 위치 앞)", menu)
        paste_at = sel[0] if sel else len(self._actions)
        act_paste.triggered.connect(lambda: self.pasteRequested.emit(paste_at))
        menu.addAction(act_paste)
        menu.addSeparator()

        act_up = QAction("위로 이동", menu)
        act_up.setEnabled(bool(sel))
        act_up.triggered.connect(lambda: self.moveUpRequested.emit(sel))
        menu.addAction(act_up)

        act_down = QAction("아래로 이동", menu)
        act_down.setEnabled(bool(sel))
        act_down.triggered.connect(lambda: self.moveDownRequested.emit(sel))
        menu.addAction(act_down)
        menu.addSeparator()

        act_del = QAction(f"삭제 ({len(sel)}개)" if len(sel) > 1 else "삭제", menu)
        act_del.setEnabled(bool(sel))
        act_del.triggered.connect(lambda: self.deleteRequested.emit(sel))
        menu.addAction(act_del)

        menu.exec(self.viewport().mapToGlobal(pos))
