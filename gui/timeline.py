"""타임라인 뷰 — 시간 흐름으로 동작을 보고 순서를 바꾸는 위젯."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal, QRectF, QSize
from PySide6.QtGui import QAction, QBrush, QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollBar,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from models.action import Action, ActionType
from . import theme

SHORT_LABELS = {
    ActionType.MOVE.value: "이동",
    ActionType.CLICK.value: "클릭",
    ActionType.DOUBLE_CLICK.value: "더블클릭",
    ActionType.MOUSE_DOWN.value: "누르기",
    ActionType.MOUSE_UP.value: "놓기",
    ActionType.SCROLL.value: "휠",
    ActionType.KEY_DOWN.value: "키↓",
    ActionType.KEY_UP.value: "키↑",
    ActionType.KEY_PRESS.value: "키",
    ActionType.KEY_TYPE.value: "텍스트",
    ActionType.WAIT.value: "대기",
}

LEGEND = [
    ("이동", "#8a94a6"),
    ("클릭", "#4c8dff"),
    ("휠", "#b98cff"),
    ("키보드", "#3fb950"),
    ("대기", "#e3a008"),
]

MIN_ZOOM = 0.001      # px / sec
MAX_ZOOM = 5000.0
RULER_H = 26
LANE_TOP = 34
LANE_H = 66
PAD = 14


def action_color(atype: str, pal: dict | None = None) -> QColor:
    pal = pal or theme.current_palette()
    if atype == ActionType.MOVE.value:
        col = pal["text_muted"]
    elif atype in (ActionType.CLICK.value, ActionType.DOUBLE_CLICK.value,
                   ActionType.MOUSE_DOWN.value, ActionType.MOUSE_UP.value):
        col = pal["accent"]
    elif atype == ActionType.SCROLL.value:
        col = "#b98cff" if pal["name"] == "dark" else "#7c3aed"
    elif atype in (ActionType.KEY_DOWN.value, ActionType.KEY_UP.value,
                   ActionType.KEY_PRESS.value, ActionType.KEY_TYPE.value):
        col = pal["success"]
    else:
        col = pal["warning"]
    return QColor(col)


def _fmt_axis(sec: float, step: float) -> str:
    if step < 1:
        return f"{sec:.1f}s"
    if sec >= 60:
        return f"{int(sec // 60)}:{int(round(sec % 60)):02d}"
    return f"{int(round(sec))}s"


class TimelineWidget(QWidget):
    """동작 셀을 시간 비율로 그리는 타임라인."""

    selectionChanged = Signal(list)
    actionActivated = Signal(int)
    reorderRequested = Signal(list, int)       # 선택 인덱스, 삽입 위치
    moveStepRequested = Signal(list, int)      # 선택 인덱스, -1/+1
    editRequested = Signal(int)
    duplicateRequested = Signal(list)
    copyRequested = Signal(list)
    pasteRequested = Signal(int)
    deleteRequested = Signal(list)
    runFromRequested = Signal(int)
    scrollChanged = Signal(int)
    rangeChanged = Signal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._actions: list[Action] = []
        self._selected: set[int] = set()
        self._zoom = 120.0  # px/sec
        self._offset = 0.0
        self._playhead: int | None = None
        self._anchor: int | None = None
        self._press_pos = None
        self._press_idx: int | None = None
        self._dragging = False
        self._drop_target: int | None = None

        self.setMinimumHeight(LANE_TOP + LANE_H + 26)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setToolTip("클릭: 선택 · Ctrl/Shift+클릭: 여러 개 선택 · 끌어서 순서 변경 · Ctrl+휠: 확대/축소")

    # ------------------------------------------------------------ 데이터
    def set_actions(self, actions: list[Action], *, fit: bool = False) -> None:
        self._actions = actions
        self._selected = {i for i in self._selected if 0 <= i < len(actions)}
        self._playhead = None if self._playhead is None else min(self._playhead, max(0, len(actions) - 1))
        if fit:
            self.fit()
        else:
            self._update_scroll_range()
        self.update()

    def selected_indices(self) -> list[int]:
        return sorted(i for i in self._selected if 0 <= i < len(self._actions))

    def set_selected(self, indices: list[int]) -> None:
        new = {int(i) for i in indices if 0 <= int(i) < len(self._actions)}
        if new != self._selected:
            self._selected = new
            self.update()

    def select_all(self) -> None:
        self._selected = set(range(len(self._actions)))
        self.selectionChanged.emit(self.selected_indices())
        self.update()

    def set_playhead(self, index: int | None) -> None:
        self._playhead = index
        if index is not None:
            self._ensure_visible(index)
        self.update()

    # ------------------------------------------------------------ 시간 ↔ 좌표
    def _starts(self) -> list[int]:
        starts: list[int] = []
        t = 0
        for a in self._actions:
            starts.append(t)
            t += max(0, int(a.delay_ms))
        return starts

    def total_ms(self) -> int:
        return sum(max(0, int(a.delay_ms)) for a in self._actions)

    def _px_per_ms(self) -> float:
        return self._zoom / 1000.0

    def _x_of(self, t_ms: float) -> float:
        return PAD + t_ms * self._px_per_ms() - self._offset

    def _time_of(self, x: float) -> float:
        return (x - PAD + self._offset) / self._px_per_ms()

    def _lane_geometry(self) -> tuple[float, float, float, float]:
        """(트랙 위, 트랙 높이, 블록 위, 블록 높이) — 위젯 높이에 따라 블록을 키운다."""
        avail = self.height() - LANE_TOP - 30
        lane_h = float(max(LANE_H - 8, min(avail, 124)))
        block_h = float(min(lane_h - 14, 62))
        block_top = LANE_TOP + (lane_h - block_h) / 2.0
        return float(LANE_TOP), lane_h, block_top, block_h

    def _block_rect(self, i: int, starts: list[int]) -> QRectF:
        n = len(self._actions)
        t0 = starts[i]
        t1 = starts[i + 1] if i + 1 < n else t0 + max(0, int(self._actions[i].delay_ms))
        x0 = self._x_of(t0)
        x1 = self._x_of(t1) if i + 1 < n else max(x0 + 8, self._x_of(t1))
        width = max(8.0, x1 - x0 - 1.5)
        _, _, block_top, block_h = self._lane_geometry()
        return QRectF(x0, block_top, width, block_h)

    def _index_at(self, x: float) -> int | None:
        if not self._actions:
            return None
        starts = self._starts()
        best = None
        for i in range(len(self._actions)):
            rect = self._block_rect(i, starts)
            if rect.left() <= x <= rect.right():
                return i
            if rect.right() < x:
                best = i
        return best

    def _drop_index_at(self, x: float) -> int:
        """x 위치에 놓았을 때의 삽입 위치(0..n)."""
        starts = self._starts()
        for i in range(len(self._actions)):
            rect = self._block_rect(i, starts)
            if x < rect.center().x():
                return i
        return len(self._actions)

    def _ensure_visible(self, index: int) -> None:
        starts = self._starts()
        rect = self._block_rect(index, starts)
        view_w = max(1, self.width())
        if rect.left() < PAD or rect.right() > view_w - PAD:
            target = max(0.0, rect.left() - PAD - 20)
            self.set_scroll(int(target))

    # ------------------------------------------------------------ 확대/축소·스크롤
    def zoom(self) -> float:
        return self._zoom

    def set_zoom(self, zoom: float, center_x: float | None = None) -> None:
        zoom = max(MIN_ZOOM, min(MAX_ZOOM, float(zoom)))
        if self._zoom == zoom:
            return
        if center_x is not None:
            t_center = self._time_of(center_x)
            self._zoom = zoom
            new_x = PAD + t_center * self._px_per_ms()
            self._offset = max(0.0, new_x - center_x)
        else:
            self._zoom = zoom
        self._update_scroll_range()
        self.update()

    def zoom_in(self) -> None:
        self.set_zoom(self._zoom * 1.4, self.width() / 2)

    def zoom_out(self) -> None:
        self.set_zoom(self._zoom / 1.4, self.width() / 2)

    def fit(self) -> None:
        total_s = max(0.001, self.total_ms() / 1000.0)
        avail = max(40, self.width() - PAD * 2 - 12)
        self._zoom = max(MIN_ZOOM, min(MAX_ZOOM, avail / total_s))
        self._offset = 0.0
        self._update_scroll_range()
        self.update()

    def _content_px(self) -> float:
        return self.total_ms() * self._px_per_ms()

    def _update_scroll_range(self) -> None:
        view_w = max(100, self.width())
        max_off = max(0, int(self._content_px() + PAD * 2 - view_w))
        self._offset = max(0.0, min(self._offset, float(max_off)))
        self.rangeChanged.emit(0, max_off)
        self.scrollChanged.emit(int(self._offset))

    def set_scroll(self, value: int) -> None:
        view_w = max(100, self.width())
        max_off = max(0, int(self._content_px() + PAD * 2 - view_w))
        self._offset = float(max(0, min(int(value), max_off)))
        self.update()

    # ------------------------------------------------------------ 그리기
    def paintEvent(self, event) -> None:  # noqa: N802
        pal = theme.current_palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()

        path = QPainterPath()
        path.addRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), 8, 8)
        p.fillPath(path, QColor(pal["timeline_bg"]))
        p.setPen(QPen(QColor(pal["border"]), 1))
        p.drawPath(path)

        if not self._actions:
            p.setPen(QColor(pal["text_muted"]))
            f = QFont(self.font())
            f.setPointSize(10)
            p.setFont(f)
            p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter,
                       "아직 동작이 없습니다.\n녹화를 시작하거나 매크로 라이브러리에서 템플릿을 불러오세요.")
            p.end()
            return

        starts = self._starts()
        total = self.total_ms()
        px_ms = self._px_per_ms()

        # ---- 눈금자
        p.fillRect(QRectF(1, 1, w - 2, RULER_H - 1), QColor(pal["bg_alt"]))
        p.setPen(QPen(QColor(pal["border"]), 1))
        p.drawLine(0, RULER_H, w, RULER_H)
        steps = [0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1800, 3600]
        step = steps[-1]
        for s in steps:
            if s * self._zoom >= 70:
                step = s
                break
        t_start = max(0.0, self._time_of(0))
        t_end = self._time_of(w)
        first = int(t_start // step) * step
        t = first
        small_font = QFont(self.font())
        small_font.setPointSize(8)
        fm = QFontMetrics(small_font)
        p.setFont(small_font)
        while t <= t_end + step:
            x = self._x_of(t * 1000.0)
            if x >= PAD - 1 and x <= w - 2:
                p.setPen(QPen(QColor(pal["text_muted"]), 1))
                p.drawLine(int(x), RULER_H - 8, int(x), RULER_H)
                label = _fmt_axis(t, step)
                tw = fm.horizontalAdvance(label)
                lx = min(max(x + 3, 2), w - tw - 4)
                p.setPen(QColor(pal["text_muted"]))
                p.drawText(QRectF(lx, 2, tw + 4, RULER_H - 8), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, label)
            t += step
            if t > 3600 * 24:
                break

        # ---- 구간 배경(트랙)
        lane_top, lane_h, _block_top, _block_h = self._lane_geometry()
        p.setPen(Qt.PenStyle.NoPen)
        track_col = QColor(pal["surface"])
        p.setBrush(QBrush(track_col))
        p.drawRoundedRect(QRectF(6, lane_top, w - 12, lane_h), 5, 5)

        # ---- 동작 블록
        label_font = QFont(self.font())
        label_font.setPointSize(8)
        label_font.setBold(True)
        p.setFont(label_font)
        lfm = QFontMetrics(label_font)
        for i, a in enumerate(self._actions):
            rect = self._block_rect(i, starts)
            if rect.right() < 0 or rect.left() > w:
                continue
            col = action_color(a.type, pal)
            wait_col = QColor(col)
            wait_col.setAlpha(60 if pal["name"] == "dark" else 48)
            # 전체 셀(다음 동작까지의 대기 구간 포함)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(wait_col))
            radius = 4.0 if rect.width() >= 10 else 2.0
            p.drawRoundedRect(rect, radius, radius)
            # 이벤트가 일어나는 앞부분을 진하게
            strip_w = min(rect.width(), max(5.0, 0.0 if a.type == ActionType.WAIT.value else min(7.0, rect.width())))
            if a.type != ActionType.WAIT.value and strip_w > 0:
                strip = QRectF(rect.left(), rect.top(), strip_w, rect.height())
                p.setBrush(QBrush(col))
                p.drawRoundedRect(strip, min(radius, strip_w / 2), min(radius, strip_w / 2))
            # 선택 표시
            if i in self._selected:
                pen = QPen(QColor(pal["accent"]), 2.0)
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(rect.adjusted(-1, -1, 1, 1), radius + 1, radius + 1)
            # 재생 위치 표시
            if self._playhead == i:
                pen = QPen(QColor("#ffffff" if pal["name"] == "dark" else "#111827"), 2.0)
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(rect.adjusted(-2, -2, 2, 2), radius + 2, radius + 2)
            # 라벨
            label = SHORT_LABELS.get(a.type, a.type)
            tw = lfm.horizontalAdvance(label)
            if rect.width() >= tw + 14 and rect.height() >= 20:
                p.setPen(QColor(pal["text"]))
                text_rect = QRectF(rect.left() + strip_w + 3, rect.top(), rect.width() - strip_w - 5, rect.height())
                p.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, label)

        # ---- 끌어서 순서 바꾸기 삽입선
        if self._dragging and self._drop_target is not None:
            if self._drop_target < len(self._actions):
                tx = self._block_rect(self._drop_target, starts).left() - 1
            else:
                last = self._block_rect(len(self._actions) - 1, starts)
                tx = last.right() + 1
            p.setPen(QPen(QColor(pal["accent"]), 2.5))
            p.drawLine(int(tx), int(lane_top) - 4, int(tx), int(lane_top + lane_h) + 4)
            p.setBrush(QBrush(QColor(pal["accent"])))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QRectF(tx - 4, lane_top - 8, 8, 8))
            p.drawEllipse(QRectF(tx - 4, lane_top + lane_h, 8, 8))

        # ---- 아래쪽 안내(전체 시간)
        p.setFont(small_font)
        p.setPen(QColor(pal["text_muted"]))
        info = f"전체 {len(self._actions)}개 동작 · {total / 1000.0:.2f}초"
        p.drawText(QRectF(PAD, h - 22, w - PAD * 2, 18),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, info)
        p.end()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._update_scroll_range()

    # ------------------------------------------------------------ 마우스
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        x = event.position().x()
        idx = self._index_at(x)
        mods = event.modifiers()
        if idx is None:
            if not mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
                self._selected.clear()
                self.selectionChanged.emit([])
                self.update()
            return
        if mods & Qt.KeyboardModifier.ShiftModifier and self._anchor is not None:
            lo, hi = sorted((self._anchor, idx))
            self._selected = set(range(lo, hi + 1))
        elif mods & Qt.KeyboardModifier.ControlModifier:
            if idx in self._selected:
                self._selected.discard(idx)
            else:
                self._selected.add(idx)
            self._anchor = idx
        else:
            self._selected = {idx}
            self._anchor = idx
        self.selectionChanged.emit(self.selected_indices())
        self._press_pos = event.position()
        self._press_idx = idx
        self._dragging = False
        self._drop_target = None
        self.update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._press_pos is None or self._press_idx is None:
            return
        if not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        dx = event.position().x() - self._press_pos.x()
        if not self._dragging and abs(dx) > 6:
            self._dragging = True
        if self._dragging:
            self._drop_target = self._drop_index_at(event.position().x())
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if self._dragging and self._drop_target is not None:
            sel = self.selected_indices()
            target = self._drop_target
            if sel:
                self.reorderRequested.emit(sel, target)
        self._press_pos = None
        self._press_idx = None
        self._dragging = False
        self._drop_target = None
        self.update()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        idx = self._index_at(event.position().x())
        if idx is not None:
            self._selected = {idx}
            self.selectionChanged.emit(self.selected_indices())
            self.actionActivated.emit(idx)
        self.update()

    def wheelEvent(self, event) -> None:  # noqa: N802
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta > 0:
                self.zoom_in()
            elif delta < 0:
                self.zoom_out()
        else:
            dx = event.angleDelta().y() or event.angleDelta().x()
            self.set_scroll(int(self._offset - dx))
        event.accept()

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        idx = self._index_at(event.pos().x())
        if idx is not None and idx not in self._selected:
            self._selected = {idx}
            self.selectionChanged.emit(self.selected_indices())
            self.update()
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
        act_dup = QAction("복제", menu)
        act_dup.setEnabled(bool(sel))
        act_dup.triggered.connect(lambda: self.duplicateRequested.emit(sel))
        menu.addAction(act_dup)
        act_copy = QAction("복사", menu)
        act_copy.setEnabled(bool(sel))
        act_copy.triggered.connect(lambda: self.copyRequested.emit(sel))
        menu.addAction(act_copy)
        paste_at = sel[0] if sel else len(self._actions)
        act_paste = QAction("붙여넣기", menu)
        act_paste.triggered.connect(lambda: self.pasteRequested.emit(paste_at))
        menu.addAction(act_paste)
        menu.addSeparator()
        act_left = QAction("왼쪽으로 이동", menu)
        act_left.setEnabled(bool(sel))
        act_left.triggered.connect(lambda: self.moveStepRequested.emit(sel, -1))
        menu.addAction(act_left)
        act_right = QAction("오른쪽으로 이동", menu)
        act_right.setEnabled(bool(sel))
        act_right.triggered.connect(lambda: self.moveStepRequested.emit(sel, 1))
        menu.addAction(act_right)
        menu.addSeparator()
        act_del = QAction(f"선택 구간 삭제 ({len(sel)}개)" if len(sel) > 1 else "삭제", menu)
        act_del.setEnabled(bool(sel))
        act_del.triggered.connect(lambda: self.deleteRequested.emit(sel))
        menu.addAction(act_del)
        menu.exec(event.globalPos())


class TimelinePanel(QWidget):
    """타임라인 머리글(범례·확대 버튼) + 타임라인 + 가로 스크롤바."""

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)

        header = QHBoxLayout()
        header.setContentsMargins(2, 0, 2, 0)
        self.title = QLabel("타임라인", self)
        self.title.setProperty("role", "section")
        header.addWidget(self.title)
        self.legend = QLabel(self)
        self.legend.setTextFormat(Qt.TextFormat.RichText)
        header.addSpacing(10)
        header.addWidget(self.legend)
        header.addStretch(1)
        self.btn_zoom_out = QPushButton("-", self)
        self.btn_zoom_out.setProperty("role", "ghost")
        self.btn_zoom_out.setFixedWidth(28)
        self.btn_zoom_out.setToolTip("축소 (Ctrl+휠 아래)")
        self.btn_zoom_in = QPushButton("+", self)
        self.btn_zoom_in.setProperty("role", "ghost")
        self.btn_zoom_in.setFixedWidth(28)
        self.btn_zoom_in.setToolTip("확대 (Ctrl+휠 위)")
        for b in (self.btn_zoom_out, self.btn_zoom_in):
            b.setStyleSheet("font-size: 16px; font-weight: 700; padding: 0px;")
        self.btn_fit = QPushButton("화면에 맞춤", self)
        self.btn_fit.setProperty("role", "ghost")
        self.btn_fit.setToolTip("전체 타임라인이 화면에 맞도록 축소")
        header.addWidget(self.btn_zoom_out)
        header.addWidget(self.btn_zoom_in)
        header.addWidget(self.btn_fit)
        lay.addLayout(header)

        self.widget = TimelineWidget(self)
        lay.addWidget(self.widget, 1)

        self.scroll = QScrollBar(Qt.Orientation.Horizontal, self)
        self.scroll.setFixedHeight(12)
        lay.addWidget(self.scroll)

        self.btn_zoom_in.clicked.connect(self.widget.zoom_in)
        self.btn_zoom_out.clicked.connect(self.widget.zoom_out)
        self.btn_fit.clicked.connect(self.widget.fit)
        self.widget.scrollChanged.connect(self._on_scroll_changed)
        self.widget.rangeChanged.connect(self._on_range_changed)
        self.scroll.valueChanged.connect(self.widget.set_scroll)
        self.refresh_legend()

    def refresh_legend(self) -> None:
        pal = theme.current_palette()
        parts = []
        for label, color in LEGEND:
            parts.append(
                f'<span style="color:{color}; font-size:11px;">■</span> '
                f'<span style="color:{pal["text_muted"]}; font-size:11px;">{label}</span>'
            )
        self.legend.setText("&nbsp;&nbsp;".join(parts))

    def _on_scroll_changed(self, value: int) -> None:
        if self.scroll.value() != value:
            self.scroll.blockSignals(True)
            self.scroll.setValue(value)
            self.scroll.blockSignals(False)

    def _on_range_changed(self, lo: int, hi: int) -> None:
        self.scroll.blockSignals(True)
        self.scroll.setRange(lo, hi)
        self.scroll.setPageStep(max(1, self.widget.width()))
        self.scroll.blockSignals(False)
        visible = hi > lo
        self.scroll.setVisible(True)
        self.scroll.setEnabled(visible)

    # 위임 ---------------------------------------------------------------
    def set_actions(self, actions: list[Action], fit: bool = True) -> None:
        self.widget.set_actions(actions, fit=fit)

    def set_selected(self, indices: list[int]) -> None:
        self.widget.set_selected(indices)

    def set_playhead(self, index: int | None) -> None:
        self.widget.set_playhead(index)

    def fit(self) -> None:
        self.widget.fit()

    def sizeHint(self) -> QSize:
        return QSize(600, 160)
