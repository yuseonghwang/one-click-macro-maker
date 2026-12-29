"""실행 전 미리보기 대화상자."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.playback import (
    estimate_total_ms,
    format_duration,
    summarize_actions,
    total_iterations_for,
)
from core.resolution import needs_scaling, scaling_preview
from core.safety_manager import SafetyIssue, SafetyManager
from models.action import Action, COORD_ACTION_TYPES
from models.macro import Macro, PlaybackOptions, RepeatMode
from .widgets import Banner, StatCard, repolish


def _make_table(headers: list[str], parent=None) -> QTableWidget:
    table = QTableWidget(0, len(headers), parent)
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(26)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setAlternatingRowColors(True)
    table.setShowGrid(False)
    table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    header = table.horizontalHeader()
    header.setHighlightSections(False)
    header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    return table


class PreviewDialog(QDialog):
    """실행 전에 동작 요약·경고·해상도 보정을 보여 주고 확인을 받는다."""

    def __init__(
        self,
        macro: Macro,
        options: PlaybackOptions | None = None,
        *,
        current_resolution: tuple[int, int] | None = None,
        issues: list[SafetyIssue] | None = None,
        auto_scale: bool = True,
        parent=None,
    ):
        super().__init__(parent)
        self.macro = macro
        self.options = (options or macro.playback).clone()
        self.current_resolution = current_resolution or macro.resolution
        self.actions: list[Action] = list(macro.actions)

        self.setWindowTitle("실행 전 미리보기")
        self.setModal(True)
        self.resize(780, 720)
        self.setMinimumSize(680, 560)

        safety = SafetyManager()
        if issues is None:
            issues = safety.check_macro(macro, current_resolution=self.current_resolution, options=self.options)
        self.issues = issues
        blocking = safety.has_blocking(issues)
        self._scaling_needed = needs_scaling(macro.resolution, self.current_resolution)
        self._recorded = macro.resolution

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 14)
        root.setSpacing(10)

        # ---- 제목
        head = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("실행 전 미리보기", self)
        title.setProperty("role", "title")
        self.name_label = QLabel(f"{macro.name}", self)
        self.name_label.setStyleSheet("font-size: 14px; font-weight: 600;")
        title_box.addWidget(title)
        title_box.addWidget(self.name_label)
        head.addLayout(title_box, 1)
        res_info = QLabel(
            f"녹화 해상도  {macro.screen_width}×{macro.screen_height}\n"
            f"현재 화면  {self.current_resolution[0]}×{self.current_resolution[1]}",
            self,
        )
        res_info.setProperty("muted", "true")
        res_info.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        head.addWidget(res_info)
        root.addLayout(head)

        # ---- 요약 카드
        summary = summarize_actions(self.actions)
        est_ms = estimate_total_ms(self.actions, self.options)
        total_iters = total_iterations_for(self.options)
        mode = self.options.mode_enum

        if mode == RepeatMode.ONCE:
            repeat_text = "1회"
        elif mode == RepeatMode.COUNT:
            repeat_text = f"{self.options.repeat_count:,}회"
        elif mode == RepeatMode.INFINITE:
            repeat_text = "무한 반복"
        else:
            repeat_text = f"{format_duration(self.options.duration_ms)} 동안"

        cards_layout = QGridLayout()
        cards_layout.setHorizontalSpacing(8)
        self.card_total = StatCard("전체 동작", f"{summary['total']:,}개", f"이동 {summary['moves']} · 클릭 {summary['clicks']} · 휠 {summary['scrolls']}")
        self.card_time = StatCard("예상 실행 시간", format_duration(est_ms) if est_ms is not None else "무한", f"속도 {self.options.speed:g}배 기준")
        self.card_repeat = StatCard("반복 횟수", repeat_text, f"간격 {self.options.repeat_interval_ms:,} ms")
        self.card_click = StatCard("마우스 클릭", f"{summary['clicks']:,}회", f"더블클릭 {summary['doubles']}회 포함")
        self.card_key = StatCard("키보드 입력", f"{summary['keys']:,}회", f"텍스트 입력 {summary['texts']}건")
        self.card_move = StatCard("마우스 이동", f"{summary['moves']:,}회", f"대기 동작 {summary['waits']}개")
        for i, card in enumerate((self.card_total, self.card_time, self.card_repeat, self.card_click, self.card_key, self.card_move)):
            cards_layout.addWidget(card, 0, i)
        root.addLayout(cards_layout)

        # ---- 반복 옵션 한 줄 요약
        opt_parts = [
            f"반복: {self.options.mode_label}",
            f"속도: {self.options.speed:g}배",
        ]
        if self.options.repeat_interval_ms:
            opt_parts.append(f"반복 간격: {self.options.repeat_interval_ms:,} ms")
        if self.options.start_index > 0:
            opt_parts.append(f"{self.options.start_index + 1}번째 동작부터 실행")
        if total_iters is not None:
            opt_parts.append(f"총 {total_iters:,}회")
        opt_label = QLabel("  ·  ".join(opt_parts), self)
        opt_label.setProperty("muted", "true")
        opt_label.setWordWrap(True)
        root.addWidget(opt_label)

        # ---- 좌표 요약
        coord_points: list[tuple[int, int]] = []
        xs: list[int] = []
        ys: list[int] = []
        coord_values = {t.value for t in COORD_ACTION_TYPES}
        for a in self.actions:
            if a.type in coord_values and a.x is not None and a.y is not None:
                xs.append(int(a.x))
                ys.append(int(a.y))
                if (a.x, a.y) not in coord_points:
                    coord_points.append((int(a.x), int(a.y)))
        if xs:
            sample = ", ".join(f"({x}, {y})" for x, y in coord_points[:4])
            more = f" 외 {len(coord_points) - 4}곳" if len(coord_points) > 4 else ""
            coord_label = QLabel(
                f"이동·클릭 좌표: {len(coord_points)}곳 — {sample}{more}   (범위 X {min(xs)}~{max(xs)}, Y {min(ys)}~{max(ys)})",
                self,
            )
            coord_label.setProperty("muted", "true")
            coord_label.setWordWrap(True)
            root.addWidget(coord_label)

        # ---- 경고·안내
        errors = [i for i in issues if i.level == "error"]
        warnings = [i for i in issues if i.level == "warning"]
        infos = [i for i in issues if i.level == "info"]
        if errors or warnings:
            banner_box = QVBoxLayout()
            banner_box.setSpacing(6)
            for issue in errors:
                b = Banner(f"실행할 수 없음 · {issue.message}", "error", self)
                banner_box.addWidget(b)
            for issue in warnings:
                b = Banner(f"주의 · {issue.message}", "warn", self)
                banner_box.addWidget(b)
            root.addLayout(banner_box)
        if infos:
            info_label = QLabel("참고: " + "  ".join(f"· {i.message}" for i in infos), self)
            info_label.setProperty("muted", "true")
            info_label.setWordWrap(True)
            root.addWidget(info_label)

        # ---- 해상도 보정
        self.scale_checkbox: QCheckBox | None = None
        self.scale_table: QTableWidget | None = None
        if self._scaling_needed:
            box = QFrame(self)
            box.setProperty("role", "panel")
            bl = QVBoxLayout(box)
            bl.setContentsMargins(12, 10, 12, 10)
            bl.setSpacing(6)
            self.scale_banner = Banner(
                f"해상도가 달라요: 녹화 {macro.screen_width}×{macro.screen_height} → 현재 "
                f"{self.current_resolution[0]}×{self.current_resolution[1]}. "
                "좌표를 화면 비율에 맞게 보정합니다. (창 배치는 직접 확인해 주세요)",
                "info",
                box,
            )
            bl.addWidget(self.scale_banner)
            self.scale_checkbox = QCheckBox("좌표 비율 보정 사용 (끄면 녹화 당시 좌표 그대로 실행)", box)
            self.scale_checkbox.setChecked(bool(auto_scale))
            self.scale_checkbox.toggled.connect(self._update_scale_table)
            bl.addWidget(self.scale_checkbox)
            self.scale_table = _make_table(["순서", "동작", "녹화 좌표", "보정 후 좌표"], box)
            self.scale_table.setFixedHeight(150)
            self.scale_table.setColumnWidth(0, 50)
            bl.addWidget(self.scale_table)
            root.addWidget(box)
        self._update_scale_table()

        # ---- 동작 순서
        seq_title = QLabel(f"동작 순서 ({len(self.actions)}개)", self)
        seq_title.setProperty("role", "section")
        root.addWidget(seq_title)
        self.action_table = _make_table(["#", "동작 유형", "입력 내용", "좌표", "대기(ms)"], self)
        self.action_table.setRowCount(len(self.actions))
        for row, a in enumerate(self.actions):
            vals = [str(row + 1), a.type_label, a.detail_text(), a.coord_text(), f"{a.delay_ms:,}"]
            for col, text in enumerate(vals):
                item = QTableWidgetItem(text)
                if col in (0, 3, 4):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter if col in (0, 3) else (Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter))
                self.action_table.setItem(row, col, item)
        self.action_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.action_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.action_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.action_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.action_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.action_table.setColumnWidth(0, 46)
        self.action_table.setColumnWidth(1, 108)
        self.action_table.setColumnWidth(3, 96)
        self.action_table.setColumnWidth(4, 84)
        root.addWidget(self.action_table, 1)

        # ---- 아래 버튼
        bottom = QHBoxLayout()
        hint = QLabel("실행 중에는 ESC(긴급 중지)로 언제든 멈출 수 있습니다.", self)
        hint.setProperty("muted", "true")
        bottom.addWidget(hint)
        bottom.addStretch(1)
        self.btn_cancel = QPushButton("취소", self)
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_run = QPushButton("실행", self)
        self.btn_run.setProperty("role", "primary")
        repolish(self.btn_run)
        self.btn_run.setDefault(True)
        self.btn_run.setMinimumWidth(110)
        if blocking:
            self.btn_run.setEnabled(False)
            self.btn_run.setToolTip("오류를 먼저 해결해야 실행할 수 있습니다.")
        self.btn_run.clicked.connect(self.accept)
        bottom.addWidget(self.btn_cancel)
        bottom.addWidget(self.btn_run)
        root.addLayout(bottom)

    # ------------------------------------------------------------ 해상도 보정 표
    def _update_scale_table(self, *_args) -> None:
        if self.scale_table is None or self.scale_checkbox is None:
            return
        enabled = self.scale_checkbox.isChecked()
        rows = scaling_preview(self.actions, self._recorded, self.current_resolution, limit=60)
        self.scale_table.setRowCount(0)
        if not enabled:
            self.scale_table.setRowCount(1)
            self.scale_table.setItem(0, 0, QTableWidgetItem("—"))
            msg = QTableWidgetItem("비율 보정을 사용하지 않습니다. 녹화 당시 좌표를 그대로 사용합니다.")
            self.scale_table.setItem(0, 1, msg)
            self.scale_table.setSpan(0, 1, 1, 3)
            return
        self.scale_table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            bx, by = row["before"]
            ax, ay = row["after"]
            self.scale_table.setItem(r, 0, QTableWidgetItem(str(row["index"] + 1)))
            self.scale_table.setItem(r, 1, QTableWidgetItem(row["detail"]))
            self.scale_table.setItem(r, 2, QTableWidgetItem(f"({bx}, {by})"))
            self.scale_table.setItem(r, 3, QTableWidgetItem(f"({ax}, {ay})"))

    # ------------------------------------------------------------ 결과
    @property
    def apply_scaling(self) -> bool:
        if not self._scaling_needed or self.scale_checkbox is None:
            return False
        return bool(self.scale_checkbox.isChecked())
