"""메인 창 — 녹화·편집·실행을 한 화면에서 다룬다."""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QSize, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from core import action_manager as am
from core.backends import get_screen_size, input_backend_available
from core.hotkey_manager import hotkey_display
from core.macro_engine import MacroEngine
from core.playback import (
    PlaybackResult,
    PlaybackState,
    estimate_total_ms,
    format_duration,
    summarize_actions,
)
from core.recorder import RecordingResult
from core.resolution import needs_scaling
from core.safety_manager import SafetyManager
from models.action import Action, ActionType
from models.config import APP_NAME, APP_VERSION, AppSettings
from models.macro import REPEAT_MODE_LABELS, Macro, PlaybackOptions, RepeatMode
from storage.macro_file import (
    EXTENSION,
    FILE_FILTER,
    MacroFileError,
    MacroFileStore,
    MacroLibrary,
    RecentFiles,
    ensure_extension,
    sanitize_filename,
    summarize_macro,
)
from storage.settings import SettingsStore
from storage.validator import MAX_REPEAT_COUNT, MAX_REPEAT_INTERVAL_MS, MAX_SPEED, MIN_SPEED
from .action_list import ActionTable
from .editor_dialog import ActionEditorDialog, MacroInfoDialog
from .help_dialog import HelpDialog
from .preview_dialog import PreviewDialog
from .settings_dialog import TAB_HOTKEYS, TAB_RECORDING, SettingsDialog
from .templates_dialog import MacroLibraryDialog
from .timeline import TimelinePanel
from .toolbar import MainToolBar
from .widgets import Banner, HotkeyEdit  # noqa: F401
from . import icons, theme


def _fmt_elapsed(ms: int) -> str:
    s = max(0, ms) / 1000.0
    return f"{int(s // 60):02d}:{s % 60:04.1f}"


class MainWindow(QMainWindow):
    """프로그램 메인 창."""

    def __init__(
        self,
        *,
        settings_store: SettingsStore | None = None,
        settings: AppSettings | None = None,
        engine: MacroEngine | None = None,
        current_resolution: tuple[int, int] | None = None,
        start_hotkeys: bool = True,
        parent=None,
    ):
        super().__init__(parent)
        self.settings_store = settings_store or SettingsStore()
        self.settings: AppSettings = (settings or self.settings_store.load()).clone()
        self._resolution_override = current_resolution
        self._owns_engine = engine is None
        self.engine: MacroEngine = engine or MacroEngine(self.settings)

        self.macro: Macro = self._new_empty_macro()
        self.file_path: str | None = None
        self.dirty = False
        self.clipboard: list[dict] = []
        self._recording = False
        self._playing = False
        self._paused = False
        self._loading_options = False
        self._loading_rec_opts = False
        self._syncing_selection = False
        self._did_first_fit = False
        self._rec_timer = QTimer(self)
        self._rec_timer.setInterval(100)
        self._rec_timer.timeout.connect(self._on_rec_tick)

        theme.apply_theme(QApplication.instance(), self.settings.theme)
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(icons.app_icon())
        self.resize(1440, 900)
        self.setMinimumSize(1100, 700)

        self._build_menus()
        self._build_toolbar()
        self._build_central()
        self._build_statusbar()
        self._connect_engine()
        self._load_settings_to_ui()
        self._load_macro_to_ui()
        self._update_actions_enabled()

        if start_hotkeys and self._owns_engine:
            self.engine.start_hotkeys()
            self.engine.hotkeyListeningChanged.emit(self.engine.hotkey_listening)
            self._on_hotkey_listening(self.engine.hotkey_listening)
        else:
            self._on_hotkey_listening(self.engine.hotkey_listening)

    # ================================================================ 모델
    def _get_current_resolution(self) -> tuple[int, int]:
        if self._resolution_override is not None:
            return (int(self._resolution_override[0]), int(self._resolution_override[1]))
        return get_screen_size()

    def _new_empty_macro(self) -> Macro:
        w, h = self._get_current_resolution()
        return Macro(
            name="새 매크로",
            screen_width=w,
            screen_height=h,
            playback=PlaybackOptions(speed=float(getattr(self, "settings", AppSettings()).default_speed)),
        )

    def _make_library(self) -> MacroLibrary:
        d = (self.settings.default_save_dir or "").strip()
        if d:
            return MacroLibrary(user_dir=Path(d))
        return MacroLibrary()

    def _default_save_dir(self) -> Path:
        d = (self.settings.default_save_dir or "").strip()
        if d:
            return Path(d)
        return self._make_library().user_dir

    # ================================================================ 메뉴
    def _make_action(self, text: str, slot, shortcut=None, icon_kind: str | None = None, tip: str = "") -> QAction:
        act = QAction(text, self)
        if shortcut is not None:
            act.setShortcut(shortcut)
        if icon_kind:
            act.setIcon(icons.make_icon(icon_kind, theme.current_palette()["text"], 16))
        if tip:
            act.setToolTip(tip)
            act.setStatusTip(tip)
        act.triggered.connect(lambda _checked=False: slot())
        return act

    def _build_menus(self) -> None:
        mb = self.menuBar()

        m_file = mb.addMenu("파일(&F)")
        m_file.addAction(self._make_action("새 매크로", self._new_macro, QKeySequence.StandardKey.New, "new"))
        m_file.addAction(self._make_action("열기…", self._open_macro_dialog, QKeySequence.StandardKey.Open, "open"))
        self.menu_recent = m_file.addMenu("최근 파일")
        self.menu_recent.aboutToShow.connect(self._build_recent_menu)
        m_file.addSeparator()
        m_file.addAction(self._make_action("저장", self._save_macro, QKeySequence.StandardKey.Save, "save"))
        m_file.addAction(self._make_action("다른 이름으로 저장…", self._save_macro_as, "Ctrl+Shift+S", "save"))
        m_file.addSeparator()
        m_file.addAction(self._make_action("가져오기…", self._import_macro, None, "folder", "다른 사람이 준 매크로 파일(.ocmacro)을 검증 후 엽니다"))
        m_file.addAction(self._make_action("내보내기…", self._export_macro, None, "folder", "현재 매크로를 파일로 저장해 다른 사람에게 줍니다"))
        m_file.addSeparator()
        m_file.addAction(self._make_action("종료", self.close, "Ctrl+Q"))

        m_edit = mb.addMenu("편집(&E)")
        self.act_add = self._make_action("동작 추가…", self._add_action_dialog, "Ctrl+Shift+A", "plus")
        self.act_edit = self._make_action("선택한 동작 편집…", self._edit_selected_action, None, "edit")
        self.act_delete = self._make_action("선택한 동작 삭제", self._delete_selected, QKeySequence.StandardKey.Delete, "trash")
        self.act_duplicate = self._make_action("복제", self._duplicate_selected, "Ctrl+Shift+D")
        self.act_copy = self._make_action("복사", self._copy_selected, QKeySequence.StandardKey.Copy, "copy")
        self.act_paste = self._make_action("붙여넣기", self._paste_after_selection, QKeySequence.StandardKey.Paste)
        self.act_up = self._make_action("위로 이동", self._move_selected_up, "Alt+Up")
        self.act_down = self._make_action("아래로 이동", self._move_selected_down, "Alt+Down")
        self.act_select_all = self._make_action("전체 선택", self._select_all, QKeySequence.StandardKey.SelectAll)
        m_edit.addAction(self.act_add)
        m_edit.addAction(self.act_edit)
        m_edit.addAction(self.act_delete)
        m_edit.addSeparator()
        m_edit.addAction(self.act_duplicate)
        m_edit.addAction(self.act_copy)
        m_edit.addAction(self.act_paste)
        m_edit.addSeparator()
        m_edit.addAction(self.act_up)
        m_edit.addAction(self.act_down)
        m_edit.addSeparator()
        m_edit.addAction(self.act_select_all)
        m_edit.addSeparator()
        m_edit.addAction(self._make_action("매크로 정보…", self._edit_macro_info))

        m_view = mb.addMenu("보기(&V)")
        self.act_show_timeline = QAction("타임라인 표시", self)
        self.act_show_timeline.setCheckable(True)
        self.act_show_timeline.setChecked(bool(self.settings.show_timeline))
        self.act_show_timeline.setShortcut("Ctrl+T")
        self.act_show_timeline.toggled.connect(self._on_toggle_timeline)
        m_view.addAction(self.act_show_timeline)
        self.act_theme = self._make_action("다크/라이트 테마 바꾸기", self._toggle_theme, "Ctrl+Shift+T", "theme")
        m_view.addAction(self.act_theme)

        m_tools = mb.addMenu("도구(&T)")
        m_tools.addAction(self._make_action("실행 전 미리보기…", self._open_preview_dialog, "Ctrl+P", "preview"))
        m_tools.addAction(self._make_action("매크로 라이브러리…", self._open_library, "Ctrl+L", "library"))
        m_tools.addSeparator()
        m_tools.addAction(self._make_action("녹화 옵션…", lambda: self._open_settings(TAB_RECORDING)))
        m_tools.addAction(self._make_action("해상도 보정 미리보기…", self._open_preview_dialog))

        m_settings = mb.addMenu("설정(&S)")
        m_settings.addAction(self._make_action("설정…", lambda: self._open_settings(0), "Ctrl+,"))
        m_settings.addAction(self._make_action("단축키 설정…", lambda: self._open_settings(TAB_HOTKEYS)))

        m_help = mb.addMenu("도움말(&H)")
        m_help.addAction(self._make_action("사용 설명서", self._open_help, "F1", "help"))
        m_help.addAction(self._make_action(f"{APP_NAME} 정보", self._show_about))

    def _build_recent_menu(self) -> None:
        self.menu_recent.clear()
        items = RecentFiles(self.settings.recent_files).existing()
        if not items:
            empty = QAction("최근 파일이 없습니다", self)
            empty.setEnabled(False)
            self.menu_recent.addAction(empty)
            return
        for p in items:
            act = QAction(p, self)
            act.triggered.connect(lambda _c=False, path=p: self._open_macro(path))
            self.menu_recent.addAction(act)
        self.menu_recent.addSeparator()
        self.menu_recent.addAction(self._make_action("목록 지우기", self._clear_recent))

    def _clear_recent(self) -> None:
        self.settings.recent_files = []
        self._save_settings_quietly()

    # ================================================================ 툴바
    def _build_toolbar(self) -> None:
        self.toolbar_widget = MainToolBar(self)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.toolbar_widget)
        tb = self.toolbar_widget
        tb.act_record.triggered.connect(self._start_recording)
        tb.act_record_stop.triggered.connect(self._stop_recording)
        tb.act_play.triggered.connect(self._run_macro)
        tb.act_pause.triggered.connect(self._toggle_pause)
        tb.act_stop.triggered.connect(self._stop_playback)
        tb.act_emergency.triggered.connect(self._emergency_stop)
        tb.act_privacy.toggled.connect(self._on_privacy_toggled)
        tb.act_theme.triggered.connect(self._toggle_theme)

    def _refresh_toolbar(self) -> None:
        self.toolbar_widget.refresh_icons()
        self.toolbar_widget.update_hotkey_hints(self.settings.hotkeys.mapping())

    # ================================================================ 본문
    def _build_central(self) -> None:
        central = QWidget(self)
        central.setObjectName("centralRoot")
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---------------- 왼쪽: 목록 + 타임라인
        left = QWidget(central)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(12, 10, 10, 10)
        ll.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(8)
        name_caption = QLabel("매크로 이름", left)
        name_caption.setProperty("role", "section")
        header.addWidget(name_caption)
        self.name_edit = QLineEdit(self.macro.name, left)
        self.name_edit.setStyleSheet("font-size: 15px; font-weight: 700; padding: 5px 8px;")
        self.name_edit.setMaxLength(100)
        self.name_edit.setToolTip("매크로 이름(파일에 저장됩니다)")
        self.name_edit.editingFinished.connect(self._on_name_edited)
        header.addWidget(self.name_edit, 1)
        self.btn_info = QPushButton("정보", left)
        self.btn_info.setProperty("role", "ghost")
        self.btn_info.setToolTip("매크로 이름·설명·녹화 정보를 편집합니다")
        self.btn_info.clicked.connect(self._edit_macro_info)
        header.addWidget(self.btn_info)
        ll.addLayout(header)

        self.notice_banner = Banner("", "info", left)
        self.notice_banner.setVisible(False)
        ll.addWidget(self.notice_banner)

        self.center_splitter = QSplitter(Qt.Orientation.Vertical, left)
        self.center_splitter.setChildrenCollapsible(False)
        ll.addWidget(self.center_splitter, 1)

        # ---- 목록 패널
        list_panel = QWidget(self.center_splitter)
        lp = QVBoxLayout(list_panel)
        lp.setContentsMargins(0, 0, 0, 0)
        lp.setSpacing(6)
        lp_header = QHBoxLayout()
        lp_header.setSpacing(4)
        self.list_title = QLabel("매크로 동작", list_panel)
        self.list_title.setProperty("role", "section")
        lp_header.addWidget(self.list_title)
        self.list_count_label = QLabel("0개", list_panel)
        self.list_count_label.setProperty("muted", "true")
        lp_header.addWidget(self.list_count_label)
        lp_header.addStretch(1)

        self.btn_run_from = QPushButton("선택한 동작부터 실행", list_panel)
        self.btn_run_from.setProperty("role", "ghost")
        self.btn_run_from.setIcon(icons.make_icon("play", theme.current_palette()["accent"], 14))
        self.btn_run_from.setIconSize(QSize(14, 14))
        self.btn_run_from.setToolTip("목록에서 고른 동작부터 매크로를 실행합니다")
        self.btn_run_from.clicked.connect(self._run_from_selected)
        lp_header.addWidget(self.btn_run_from)
        lp_header.addSpacing(6)

        self._list_buttons: list[QPushButton] = []
        for kind, tip, slot in (
            ("plus", "동작 추가", self._add_action_dialog),
            ("edit", "선택한 동작 편집", self._edit_selected_action),
            ("copy", "복사", self._copy_selected),
            ("clone", "복제", self._duplicate_selected),
            ("up", "위로 이동", self._move_selected_up),
            ("down", "아래로 이동", self._move_selected_down),
            ("trash", "선택한 동작 삭제", self._delete_selected),
        ):
            icon_kind = "copy" if kind == "clone" else kind
            b = QPushButton("", list_panel)
            b.setProperty("role", "ghost")
            b.setIcon(icons.make_icon(icon_kind, theme.current_palette()["text_muted"], 16))
            b.setIconSize(QSize(16, 16))
            b.setFixedSize(30, 28)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            lp_header.addWidget(b)
            self._list_buttons.append(b)
        lp.addLayout(lp_header)

        self.action_table = ActionTable(list_panel)
        self.action_table.setObjectName("actionTable")
        lp.addWidget(self.action_table, 1)

        # ---- 타임라인 패널
        self.timeline_panel = TimelinePanel(self.center_splitter)
        self.center_splitter.addWidget(list_panel)
        self.center_splitter.addWidget(self.timeline_panel)
        self.center_splitter.setStretchFactor(0, 3)
        self.center_splitter.setStretchFactor(1, 2)
        self.center_splitter.setSizes([440, 230])
        self.timeline_panel.setVisible(bool(self.settings.show_timeline))

        root.addWidget(left, 1)

        # ---------------- 오른쪽: 설정 사이드바
        sidebar_scroll = QScrollArea(central)
        sidebar_scroll.setWidgetResizable(True)
        sidebar_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sidebar_scroll.setFixedWidth(336)
        sidebar_scroll.setStyleSheet(f"QScrollArea {{ background-color: {theme.current_palette()['surface']}; border-left: 1px solid {theme.current_palette()['border']}; }}")
        self._sidebar_scroll = sidebar_scroll
        sidebar = QWidget(sidebar_scroll)
        sidebar.setObjectName("sidebar")
        sl = QVBoxLayout(sidebar)
        sl.setContentsMargins(14, 12, 14, 12)
        sl.setSpacing(10)

        # 반복·속도
        box_play = QGroupBox("실행 옵션", sidebar)
        fp = QFormLayout(box_play)
        fp.setHorizontalSpacing(10)
        fp.setVerticalSpacing(7)
        self.mode_combo = QComboBox(box_play)
        for m in RepeatMode:
            self.mode_combo.addItem(REPEAT_MODE_LABELS[m.value], m.value)
        self.mode_combo.currentIndexChanged.connect(self._on_option_changed)
        fp.addRow("반복", self.mode_combo)

        self.count_spin = QSpinBox(box_play)
        self.count_spin.setRange(1, MAX_REPEAT_COUNT)
        self.count_spin.setSuffix(" 회")
        self.count_spin.setGroupSeparatorShown(True)
        self.count_spin.valueChanged.connect(self._on_option_changed)
        fp.addRow("반복 횟수", self.count_spin)

        self.duration_spin = QSpinBox(box_play)
        self.duration_spin.setRange(1, 1440)
        self.duration_spin.setSuffix(" 분")
        self.duration_spin.setValue(5)
        self.duration_spin.valueChanged.connect(self._on_option_changed)
        fp.addRow("실행 시간", self.duration_spin)

        self.interval_spin = QSpinBox(box_play)
        self.interval_spin.setRange(0, MAX_REPEAT_INTERVAL_MS)
        self.interval_spin.setSingleStep(100)
        self.interval_spin.setSuffix(" ms")
        self.interval_spin.valueChanged.connect(self._on_option_changed)
        fp.addRow("반복 간격", self.interval_spin)

        speed_row = QWidget(box_play)
        sr = QHBoxLayout(speed_row)
        sr.setContentsMargins(0, 0, 0, 0)
        sr.setSpacing(6)
        self.speed_spin = QDoubleSpinBox(speed_row)
        self.speed_spin.setRange(MIN_SPEED, MAX_SPEED)
        self.speed_spin.setSingleStep(0.25)
        self.speed_spin.setDecimals(2)
        self.speed_spin.setSuffix(" 배")
        self.speed_spin.setFixedWidth(84)
        self.speed_slider = QSlider(Qt.Orientation.Horizontal, speed_row)
        self.speed_slider.setRange(int(MIN_SPEED * 100), int(MAX_SPEED * 100))
        self.speed_slider.setSingleStep(25)
        self.speed_slider.setPageStep(50)
        self.speed_slider.setToolTip("실행 속도: 오른쪽으로 갈수록 빠릅니다(2배 = 대기시간을 절반으로)")
        self.speed_spin.valueChanged.connect(self._on_speed_spin_changed)
        self.speed_slider.valueChanged.connect(self._on_speed_slider_changed)
        sr.addWidget(self.speed_spin)
        sr.addWidget(self.speed_slider, 1)
        fp.addRow("실행 속도", speed_row)
        sl.addWidget(box_play)

        # 예상 실행 시간
        box_est = QFrame(sidebar)
        box_est.setProperty("role", "card")
        el = QVBoxLayout(box_est)
        el.setContentsMargins(12, 10, 12, 10)
        el.setSpacing(2)
        est_cap = QLabel("예상 실행 시간", box_est)
        est_cap.setProperty("role", "section")
        self.est_value_label = QLabel("–", box_est)
        self.est_value_label.setProperty("role", "value")
        self.est_hint_label = QLabel("", box_est)
        self.est_hint_label.setProperty("muted", "true")
        self.est_hint_label.setWordWrap(True)
        self.est_hint_label.setStyleSheet("font-size: 11px;")
        el.addWidget(est_cap)
        el.addWidget(self.est_value_label)
        el.addWidget(self.est_hint_label)
        sl.addWidget(box_est)

        # 주요 버튼(스크롤 없이 바로 보이는 위치)
        self.btn_preview = QPushButton("실행 전 미리보기", sidebar)
        self.btn_preview.setIcon(icons.make_icon("preview", theme.current_palette()["text"], 16))
        self.btn_preview.clicked.connect(self._open_preview_dialog)
        self.btn_preview.setMinimumHeight(34)
        sl.addWidget(self.btn_preview)
        self.btn_library = QPushButton("매크로 라이브러리", sidebar)
        self.btn_library.setIcon(icons.make_icon("library", theme.current_palette()["text"], 16))
        self.btn_library.clicked.connect(self._open_library)
        self.btn_library.setMinimumHeight(34)
        sl.addWidget(self.btn_library)
        self.btn_help = QPushButton("도움말", sidebar)
        self.btn_help.setIcon(icons.make_icon("help", theme.current_palette()["text"], 16))
        self.btn_help.clicked.connect(self._open_help)
        sl.addWidget(self.btn_help)

        # 녹화 옵션(빠른 설정)
        box_rec = QGroupBox("녹화 옵션", sidebar)
        rl = QVBoxLayout(box_rec)
        rl.setSpacing(6)
        self.rec_checks: dict[str, QCheckBox] = {}
        rec_items = [
            ("record_mouse_move", "마우스 이동 기록"),
            ("clicks_only", "클릭 동작만 기록 (간소화 모드)"),
            ("record_keyboard", "키보드 기록"),
            ("record_key_release", "키를 떼는 동작까지 기록"),
            ("merge_typed_text", "연속 글자를 텍스트 하나로 묶기"),
            ("sensitive_pause_enabled", "민감정보 보호 사용 (F12)"),
        ]
        for key, label in rec_items:
            cb = QCheckBox(label, box_rec)
            cb.toggled.connect(lambda checked=False, k=key: self._on_rec_option_toggled(k, checked))
            self.rec_checks[key] = cb
            rl.addWidget(cb)
        btn_rec_more = QPushButton("녹화 옵션 자세히…", box_rec)
        btn_rec_more.setProperty("role", "link")
        btn_rec_more.clicked.connect(lambda: self._open_settings(TAB_RECORDING))
        rl.addWidget(btn_rec_more, 0, Qt.AlignmentFlag.AlignLeft)
        sl.addWidget(box_rec)

        # 요약
        box_sum = QGroupBox("요약", sidebar)
        gs = QGridLayout(box_sum)
        gs.setHorizontalSpacing(8)
        gs.setVerticalSpacing(4)
        self.sum_labels: dict[str, QLabel] = {}
        for i, (key, label) in enumerate((
            ("total", "전체 동작"),
            ("clicks", "마우스 클릭"),
            ("keys", "키보드 입력"),
            ("moves", "마우스 이동"),
        )):
            cap = QLabel(label, box_sum)
            cap.setProperty("muted", "true")
            val = QLabel("0", box_sum)
            val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            val.setStyleSheet("font-weight: 700;")
            gs.addWidget(cap, i, 0)
            gs.addWidget(val, i, 1)
            self.sum_labels[key] = val
        sl.addWidget(box_sum)

        # 해상도 안내
        self.res_label = QLabel("", sidebar)
        self.res_label.setWordWrap(True)
        self.res_label.setStyleSheet("font-size: 12px;")
        sl.addWidget(self.res_label)
        sl.addStretch(1)

        sidebar_scroll.setWidget(sidebar)
        root.addWidget(sidebar_scroll)

        # ---------------- 신호 연결(목록·타임라인)
        self.action_table.selectionChangedIndices.connect(self._on_table_selection)
        self.action_table.editRequested.connect(self._edit_action_at)
        self.action_table.copyRequested.connect(self._copy_indices)
        self.action_table.pasteRequested.connect(self._paste_at)
        self.action_table.deleteRequested.connect(self._delete_indices)
        self.action_table.duplicateRequested.connect(self._duplicate_indices)
        self.action_table.moveUpRequested.connect(self._move_indices_up)
        self.action_table.moveDownRequested.connect(self._move_indices_down)
        self.action_table.addRequested.connect(self._add_action_at)
        self.action_table.runFromRequested.connect(self._run_from_index)

        tw = self.timeline_panel.widget
        tw.selectionChanged.connect(self._on_timeline_selection)
        tw.actionActivated.connect(self._edit_action_at)
        tw.reorderRequested.connect(self._reorder_indices)
        tw.moveStepRequested.connect(self._move_step_indices)
        tw.editRequested.connect(self._edit_action_at)
        tw.duplicateRequested.connect(self._duplicate_indices)
        tw.copyRequested.connect(self._copy_indices)
        tw.pasteRequested.connect(self._paste_at)
        tw.deleteRequested.connect(self._delete_indices)
        tw.runFromRequested.connect(self._run_from_index)

    # ================================================================ 상태 표시줄
    def _build_statusbar(self) -> None:
        sb = self.statusBar()
        sb.setSizeGripEnabled(False)
        self.status_pill = QLabel("대기 중", self)
        self.status_pill.setProperty("role", "pill")
        self.status_message = QLabel("준비되었습니다.", self)
        self.lbl_count = QLabel("동작 0개", self)
        self.lbl_rec_time = QLabel("녹화 시간 00:00.0", self)
        self.progress = QProgressBar(self)
        self.progress.setFixedWidth(180)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(True)
        self.progress.setFormat("%p%")
        self.lbl_hint = QLabel("긴급 중지: Esc", self)

        sb.addWidget(self.status_pill)
        sb.addWidget(self.status_message, 1)
        sb.addPermanentWidget(self.lbl_count)
        sb.addPermanentWidget(self.lbl_rec_time)
        sb.addPermanentWidget(self.progress)
        sb.addPermanentWidget(self.lbl_hint)
        for w in (self.lbl_count, self.lbl_rec_time, self.lbl_hint):
            w.setContentsMargins(6, 0, 6, 0)

    def _set_pill(self, text: str, role: str = "pill") -> None:
        self.status_pill.setText(text)
        self.status_pill.setProperty("role", role)
        self.status_pill.style().unpolish(self.status_pill)
        self.status_pill.style().polish(self.status_pill)

    def _set_status_message(self, text: str) -> None:
        self.status_message.setText(text)

    # ================================================================ 엔진 신호
    def _connect_engine(self) -> None:
        e = self.engine
        e.hotkeyTriggered.connect(self._on_hotkey)
        e.recordingStarted.connect(self._on_recording_started)
        e.recordingStopped.connect(self._on_recording_stopped)
        e.privacyPauseChanged.connect(self._on_privacy_changed)
        e.playbackStateChanged.connect(self._on_playback_state)
        e.playbackProgress.connect(self._on_playback_progress)
        e.playbackFinished.connect(self._on_playback_finished)
        e.hotkeyListeningChanged.connect(self._on_hotkey_listening)

    def _on_hotkey(self, action: str) -> None:
        if action == "record_start":
            if not self._recording and not self._playing:
                self._start_recording()
        elif action == "record_stop":
            if self._recording:
                self._stop_recording()
        elif action == "privacy_toggle":
            if self._recording:
                self.engine.toggle_privacy_pause()
        elif action == "play":
            if not self._recording and not self._playing:
                self._run_macro()
        elif action == "pause":
            if self._playing:
                self._toggle_pause()
        elif action == "stop":
            if self._playing:
                self._stop_playback()
        elif action == "emergency_stop":
            self._emergency_stop()

    def _on_hotkey_listening(self, ok: bool) -> None:
        hk = self.settings.hotkeys.mapping()
        if ok and self.settings.hotkeys.enabled:
            self.lbl_hint.setText(
                f"녹화 {hotkey_display(hk['record_start'])} · 중지 {hotkey_display(hk['record_stop'])} · "
                f"실행 {hotkey_display(hk['play'])} · 긴급 중지 {hotkey_display(hk['emergency_stop'])}"
            )
        elif not input_backend_available():
            self.lbl_hint.setText("전역 단축키 사용 불가 (pynput 패키지 필요)")
        else:
            self.lbl_hint.setText("전역 단축키 꺼짐")

    # ================================================================ 설정 ↔ UI
    def _load_settings_to_ui(self) -> None:
        self._refresh_toolbar()
        self._loading_rec_opts = True
        rec = self.settings.recording
        for key, cb in self.rec_checks.items():
            cb.setChecked(bool(getattr(rec, key)))
        self._loading_rec_opts = False
        self.act_show_timeline.blockSignals(True)
        self.act_show_timeline.setChecked(bool(self.settings.show_timeline))
        self.act_show_timeline.blockSignals(False)
        self.timeline_panel.setVisible(bool(self.settings.show_timeline))

    def _on_rec_option_toggled(self, key: str, checked: bool) -> None:
        if self._loading_rec_opts:
            return
        setattr(self.settings.recording, key, bool(checked))
        self._save_settings_quietly()

    def _save_settings_quietly(self) -> None:
        try:
            self.settings_store.save(self.settings)
        except Exception:
            pass

    def _apply_settings(self, new_settings: AppSettings) -> None:
        self.settings = new_settings.clone()
        theme.apply_theme(QApplication.instance(), self.settings.theme)
        self.engine.apply_settings(self.settings)
        self._refresh_toolbar()
        self._load_settings_to_ui()
        self._apply_sidebar_style()
        self._refresh_all()
        self._save_settings_quietly()
        if self.engine.hotkey_listening:
            self._on_hotkey_listening(True)

    def _apply_sidebar_style(self) -> None:
        pal = theme.current_palette()
        self._sidebar_scroll.setStyleSheet(
            f"QScrollArea {{ background-color: {pal['surface']}; border-left: 1px solid {pal['border']}; }}"
        )
        self.timeline_panel.refresh_legend()

    def _open_settings(self, tab: int = 0) -> None:
        dlg = SettingsDialog(self.settings, self, initial_tab=tab)
        if dlg.exec():
            self._apply_settings(dlg.result_settings())

    def _toggle_theme(self) -> None:
        self.settings.theme = "light" if self.settings.theme == "dark" else "dark"
        theme.apply_theme(QApplication.instance(), self.settings.theme)
        self._refresh_toolbar()
        self._apply_sidebar_style()
        self._refresh_all()
        self._save_settings_quietly()

    # ================================================================ 옵션 위젯
    def _on_speed_slider_changed(self, value: int) -> None:
        if self._loading_options:
            return
        self.speed_spin.blockSignals(True)
        self.speed_spin.setValue(value / 100.0)
        self.speed_spin.blockSignals(False)
        self._on_option_changed()

    def _on_speed_spin_changed(self, value: float) -> None:
        if self._loading_options:
            return
        self.speed_slider.blockSignals(True)
        self.speed_slider.setValue(int(round(value * 100)))
        self.speed_slider.blockSignals(False)
        self._on_option_changed()

    def _on_option_changed(self, *_args) -> None:
        if self._loading_options:
            return
        self._sync_options_to_model()
        self._update_mode_widgets()
        self._update_estimate_label()
        self._set_dirty(True)

    def _sync_options_to_model(self) -> None:
        p = self.macro.playback
        mode = self.mode_combo.currentData() or RepeatMode.ONCE.value
        p.repeat_mode = mode
        p.repeat_count = int(self.count_spin.value())
        p.repeat_interval_ms = int(self.interval_spin.value())
        p.speed = float(self.speed_spin.value())
        p.duration_ms = int(self.duration_spin.value()) * 60_000

    def _load_options_to_widgets(self) -> None:
        p = self.macro.playback
        self._loading_options = True
        idx = self.mode_combo.findData(p.repeat_mode)
        self.mode_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.count_spin.setValue(max(1, min(MAX_REPEAT_COUNT, int(p.repeat_count))))
        self.duration_spin.setValue(max(1, min(1440, int(round((p.duration_ms or 300_000) / 60_000)))))
        self.interval_spin.setValue(max(0, min(MAX_REPEAT_INTERVAL_MS, int(p.repeat_interval_ms))))
        speed = max(MIN_SPEED, min(MAX_SPEED, float(p.speed or 1.0)))
        self.speed_spin.setValue(speed)
        self.speed_slider.setValue(int(round(speed * 100)))
        self._loading_options = False
        self._update_mode_widgets()
        self._update_estimate_label()

    def _update_mode_widgets(self) -> None:
        mode = self.mode_combo.currentData()
        self.count_spin.setEnabled(mode == RepeatMode.COUNT.value and not self._playing)
        self.duration_spin.setEnabled(mode == RepeatMode.DURATION.value and not self._playing)

    def _update_estimate_label(self) -> None:
        est = estimate_total_ms(self.macro.actions, self.macro.playback)
        p = self.macro.playback
        if est is None:
            self.est_value_label.setText("무한 반복")
            self.est_hint_label.setText(
                "중지(F10/ESC)할 때까지 계속됩니다. 안전을 위해 최대 100,000회에서 자동으로 멈춥니다."
            )
        else:
            self.est_value_label.setText(format_duration(est))
            parts = [f"속도 {p.speed:g}배"]
            if p.mode_enum == RepeatMode.COUNT:
                parts.append(f"{p.repeat_count:,}회 반복")
                if p.repeat_interval_ms:
                    parts.append(f"간격 {p.repeat_interval_ms:,}ms")
            elif p.mode_enum == RepeatMode.DURATION:
                parts.append("시간 반복")
            self.est_hint_label.setText(" · ".join(parts))
        self.lbl_count.setText(f"동작 {len(self.macro.actions):,}개")

    # ================================================================ 화면 갱신
    def _load_macro_to_ui(self) -> None:
        self._loading_options = True
        self.name_edit.setText(self.macro.name)
        self._loading_options = False
        self.action_table.set_actions(self.macro.actions)
        self.timeline_panel.set_actions(self.macro.actions, fit=False)
        self._load_options_to_widgets()
        self._update_summary()
        self._update_title()
        self._update_resolution_label()
        self._update_actions_enabled()
        QTimer.singleShot(0, self._fit_timeline_if_visible)

    def _fit_timeline_if_visible(self) -> None:
        if self.timeline_panel.isVisible() and self.macro.actions:
            self.timeline_panel.fit()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if not self._did_first_fit:
            self._did_first_fit = True
            QTimer.singleShot(0, self._fit_timeline_if_visible)

    def _refresh_all(self) -> None:
        selected = self.action_table.selected_indices()
        self.action_table.refresh(keep_selection=True)
        self.timeline_panel.widget.set_actions(self.macro.actions, fit=False)
        self.timeline_panel.widget.set_selected(selected)
        self._update_summary()
        self._update_title()
        self._update_resolution_label()
        self._update_estimate_label()
        self._update_actions_enabled()
        _ = selected

    def _refresh_after_edit(self, select_indices: list[int] | None = None) -> None:
        """동작 목록이 바뀐 뒤 목록·타임라인을 다시 그리고 선택을 맞춘다."""
        self.action_table.set_actions(self.macro.actions)
        if select_indices is not None:
            self.action_table.select_indices(select_indices)
        self.timeline_panel.set_actions(self.macro.actions, fit=False)
        self.timeline_panel.set_selected(self.action_table.selected_indices())
        self._update_summary()
        self._update_title()
        self._update_estimate_label()
        self._update_actions_enabled()
        self._set_dirty(True)

    def _update_summary(self) -> None:
        s = summarize_actions(self.macro.actions)
        self.sum_labels["total"].setText(f"{s['total']:,}개")
        self.sum_labels["clicks"].setText(f"{s['clicks']:,}회")
        self.sum_labels["keys"].setText(f"{s['keys']:,}회")
        self.sum_labels["moves"].setText(f"{s['moves']:,}회")
        self.list_count_label.setText(f"{len(self.macro.actions):,}개")
        self.lbl_count.setText(f"동작 {len(self.macro.actions):,}개")

    def _update_resolution_label(self) -> None:
        cur = self._get_current_resolution()
        mac = self.macro
        if needs_scaling(mac.resolution, cur):
            text = (
                f"녹화 해상도 {mac.screen_width}×{mac.screen_height}\n"
                f"현재 화면 {cur[0]}×{cur[1]} — 비율 보정이 필요합니다."
            )
            color = theme.current_palette()["warning"]
        else:
            text = f"해상도 {mac.screen_width}×{mac.screen_height} (현재 화면과 같음)"
            color = theme.current_palette()["text_muted"]
        self.res_label.setText(text)
        self.res_label.setStyleSheet(f"font-size: 12px; color: {color};")

    def _update_title(self) -> None:
        mark = " *" if self.dirty else ""
        self.setWindowTitle(f"{self.macro.name}{mark} — {APP_NAME}")

    def _set_dirty(self, flag: bool) -> None:
        if self.dirty != flag:
            self.dirty = flag
            self._update_title()

    def _update_actions_enabled(self) -> None:
        busy = self._playing or self._recording
        tb = self.toolbar_widget
        tb.act_record.setEnabled(not busy)
        tb.act_record_stop.setEnabled(self._recording)
        tb.act_play.setEnabled(not busy)
        tb.act_pause.setEnabled(self._playing)
        tb.act_stop.setEnabled(self._playing)
        tb.act_emergency.setEnabled(self._playing or self._recording)
        tb.act_privacy.setEnabled(self._recording)
        self.btn_run_from.setEnabled(not busy and bool(self.action_table.selected_indices()))
        self.btn_preview.setEnabled(not busy)
        self.btn_library.setEnabled(not busy)
        for b in self._list_buttons:
            b.setEnabled(not busy)
        self.action_table.setEnabled(not busy)
        self.timeline_panel.setEnabled(not busy)
        self.mode_combo.setEnabled(not busy)
        self.interval_spin.setEnabled(not busy)
        self.speed_spin.setEnabled(not busy)
        self.speed_slider.setEnabled(not busy)
        if not busy:
            self._update_mode_widgets()

    # ================================================================ 선택 동기화
    def _on_table_selection(self, indices: list[int]) -> None:
        if self._syncing_selection:
            return
        self._syncing_selection = True
        try:
            self.timeline_panel.set_selected(indices)
        finally:
            self._syncing_selection = False
        self._update_actions_enabled()

    def _on_timeline_selection(self, indices: list[int]) -> None:
        if self._syncing_selection:
            return
        self._syncing_selection = True
        try:
            self.action_table.select_indices(indices)
        finally:
            self._syncing_selection = False
        self._update_actions_enabled()

    def _select_all(self) -> None:
        if self._playing or self._recording:
            return
        self.action_table.select_indices(list(range(len(self.macro.actions))))

    def _selected(self) -> list[int]:
        return self.action_table.selected_indices()

    # ================================================================ 매크로 파일
    def _confirm_discard(self) -> bool:
        """저장하지 않은 변경이 있으면 묻는다. 계속 진행해도 되면 True."""
        if not self.dirty:
            return True
        ans = QMessageBox.question(
            self,
            "저장하지 않은 변경",
            f"'{self.macro.name}'에 저장하지 않은 변경사항이 있습니다.\n저장할까요?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if ans == QMessageBox.StandardButton.Save:
            return self._save_macro()
        return ans == QMessageBox.StandardButton.Discard

    def _new_macro(self) -> None:
        if self._playing or self._recording:
            return
        if not self._confirm_discard():
            return
        self.macro = self._new_empty_macro()
        self.file_path = None
        self.dirty = False
        self._load_macro_to_ui()
        self._set_status_message("새 매크로를 만들었습니다.")
        self._set_pill("대기 중", "pill")
        self.progress.setValue(0)

    def _open_macro_dialog(self) -> None:
        if self._playing or self._recording:
            return
        if not self._confirm_discard():
            return
        start_dir = str(self._default_save_dir())
        path, _ = QFileDialog.getOpenFileName(self, "매크로 열기", start_dir, f"{FILE_FILTER};;모든 파일 (*.*)")
        if path:
            self._open_macro(path)

    def _open_macro(self, path: str) -> None:
        if self._playing or self._recording:
            return
        if not self._confirm_discard():
            return
        try:
            macro = MacroFileStore.load(path)
        except MacroFileError as exc:
            QMessageBox.critical(self, "열기 실패", str(exc))
            RecentFiles(self.settings.recent_files).remove(path)
            self.settings.recent_files = RecentFiles(self.settings.recent_files).items()
            self._save_settings_quietly()
            return
        self._set_macro_object(macro, path=str(Path(path).resolve()), dirty=False)
        self._set_status_message(f"불러왔습니다: {Path(path).name}")
        self._set_pill("대기 중", "pill")

    def _set_macro_object(self, macro: Macro, *, path: str | None, dirty: bool) -> None:
        self.macro = macro.clone()
        self.file_path = path
        self.dirty = dirty
        if path:
            rec = RecentFiles(self.settings.recent_files)
            rec.add(path)
            self.settings.recent_files = rec.items()
            self._save_settings_quietly()
        self._load_options_to_widgets()
        self._load_macro_to_ui()

    def _save_macro(self) -> bool:
        if self.file_path:
            return self._write_macro(Path(self.file_path))
        return self._save_macro_as()

    def _save_macro_as(self) -> bool:
        default_dir = self._default_save_dir()
        try:
            default_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        suggested = str(default_dir / (sanitize_filename(self.macro.name) + EXTENSION))
        path, _ = QFileDialog.getSaveFileName(self, "다른 이름으로 저장", suggested, FILE_FILTER)
        if not path:
            return False
        return self._write_macro(Path(path))

    def _write_macro(self, path: Path) -> bool:
        self._sync_options_to_model()
        target = ensure_extension(path)
        try:
            saved = MacroFileStore.save(self.macro, target)
        except MacroFileError as exc:
            QMessageBox.critical(self, "저장 실패", str(exc))
            return False
        self.file_path = str(saved.resolve())
        rec = RecentFiles(self.settings.recent_files)
        rec.add(self.file_path)
        self.settings.recent_files = rec.items()
        self._save_settings_quietly()
        self._set_dirty(False)
        self._set_status_message(f"저장했습니다: {saved.name}")
        return True

    def _import_macro(self) -> None:
        if self._playing or self._recording:
            return
        start_dir = str(self._default_save_dir())
        path, _ = QFileDialog.getOpenFileName(self, "매크로 가져오기", start_dir, f"{FILE_FILTER};;모든 파일 (*.*)")
        if not path:
            return
        try:
            macro = MacroFileStore.import_macro(path)
        except MacroFileError as exc:
            QMessageBox.critical(self, "가져오기 실패", str(exc))
            return
        if not self._confirm_import(macro, path):
            return
        self._set_macro_object(macro, path=str(Path(path).resolve()), dirty=False)
        self._set_status_message(f"가져왔습니다: {Path(path).name} (동작 {len(macro.actions)}개)")

    def _confirm_import(self, macro: Macro, path: str) -> bool:
        """외부 매크로는 실행 전에 내용 요약을 보여 주고 확인을 받는다."""
        s = summarize_macro(macro)
        type_lines = []
        for t, count in sorted(s["type_counts"].items(), key=lambda kv: -kv[1]):
            label = ActionType(t).value if t not in [x.value for x in ActionType] else t
            from models.action import TYPE_LABELS
            type_lines.append(f"  · {TYPE_LABELS.get(label, t)}: {count}개")
        playback = macro.playback
        repeat = playback.mode_label
        if playback.repeat_mode == RepeatMode.COUNT.value:
            repeat += f" {playback.repeat_count}회"
        text = (
            f"이 파일을 가져오면 현재 매크로를 대신합니다.\n\n"
            f"파일: {Path(path).name}\n"
            f"매크로 이름: {macro.name}\n"
            f"설명: {macro.description or '(없음)'}\n"
            f"동작 수: {len(macro.actions)}개\n"
            f"녹화 해상도: {macro.screen_width}×{macro.screen_height}\n"
            f"반복: {repeat} · 속도 {playback.speed:g}배\n\n"
            "동작 종류:\n" + "\n".join(type_lines) + "\n\n"
            "검증을 통과한 파일이며, 가져온 뒤 불러오기 전에 미리보기에서 내용을 확인할 수 있습니다."
        )
        box = QMessageBox(self)
        box.setWindowTitle("가져오기 확인")
        box.setIcon(QMessageBox.Icon.Question)
        box.setText("이 매크로를 가져올까요?")
        box.setInformativeText(text)
        btn_yes = box.addButton("가져오기", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("취소", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(btn_yes)
        box.exec()
        return box.clickedButton() is btn_yes

    def _export_macro(self) -> None:
        if self._playing or self._recording:
            return
        default_dir = self._default_save_dir()
        try:
            default_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        suggested = str(default_dir / (sanitize_filename(self.macro.name) + "_공유" + EXTENSION))
        path, _ = QFileDialog.getSaveFileName(self, "매크로 내보내기", suggested, FILE_FILTER)
        if not path:
            return
        self._sync_options_to_model()
        try:
            saved = MacroFileStore.export(self.macro, Path(path))
        except MacroFileError as exc:
            QMessageBox.critical(self, "내보내기 실패", str(exc))
            return
        self._set_status_message(f"내보냈습니다: {saved.name}")
        QMessageBox.information(
            self,
            "내보내기 완료",
            f"매크로를 파일로 내보냈습니다.\n{saved}\n\n"
            "파일을 공유하기 전에 텍스트 입력 동작에 비밀번호·개인정보가 없는지 확인해 주세요.",
        )

    def _edit_macro_info(self) -> None:
        if self._playing or self._recording:
            return
        info = [
            f"동작 {len(self.macro.actions)}개 · 녹화 해상도 {self.macro.screen_width}×{self.macro.screen_height}",
            f"만든 시각 {self.macro.created_at} · 수정 시각 {self.macro.modified_at}",
            f"파일 {self.file_path or '(아직 저장하지 않음)'}",
        ]
        dlg = MacroInfoDialog(self.macro.name, self.macro.description, info, self)
        if dlg.exec():
            name, desc = dlg.values()
            self.macro.name = name or self.macro.name
            self.macro.description = desc
            self.name_edit.setText(self.macro.name)
            self._set_dirty(True)

    def _on_name_edited(self) -> None:
        name = self.name_edit.text().strip()
        if not name:
            self.name_edit.setText(self.macro.name)
            return
        if name != self.macro.name:
            self.macro.name = name
            self._set_dirty(True)

    # ================================================================ 편집 동작
    def _add_action_dialog(self) -> None:
        if self._playing or self._recording:
            return
        sel = self._selected()
        index = sel[0] if sel else None
        self._add_action_at(index)

    def _add_action_at(self, index: int | None) -> None:
        if self._playing or self._recording:
            return
        dlg = ActionEditorDialog(None, default_type=ActionType.CLICK.value, insert_number=index, parent=self)
        if dlg.exec() and dlg.action() is not None:
            pos = am.add_action(self.macro.actions, dlg.action(), index)
            self._refresh_after_edit([pos])
            self._set_status_message(f"동작을 추가했습니다({pos + 1}번째).")

    def _edit_selected_action(self) -> None:
        sel = self._selected()
        if len(sel) == 1:
            self._edit_action_at(sel[0])
        elif not sel:
            self._set_status_message("편집할 동작을 먼저 선택해 주세요.")

    def _edit_action_at(self, index: int) -> None:
        if self._playing or self._recording:
            return
        if not (0 <= index < len(self.macro.actions)):
            return
        dlg = ActionEditorDialog(self.macro.actions[index], parent=self)
        if dlg.exec() and dlg.action() is not None:
            updated = dlg.action()
            self.macro.actions[index] = updated
            am.recompute_timeline(self.macro.actions)
            self._refresh_after_edit([index])
            self._set_status_message(f"{index + 1}번째 동작을 수정했습니다.")

    def _delete_selected(self) -> None:
        self._delete_indices(self._selected())

    def _delete_indices(self, indices: list[int]) -> None:
        if self._playing or self._recording or not indices:
            return
        removed = am.delete_indices(self.macro.actions, indices)
        if removed:
            self._refresh_after_edit([])
            self._set_status_message(f"동작 {removed}개를 삭제했습니다.")

    def _duplicate_selected(self) -> None:
        self._duplicate_indices(self._selected())

    def _duplicate_indices(self, indices: list[int]) -> None:
        if self._playing or self._recording or not indices:
            return
        new_pos = am.duplicate_indices(self.macro.actions, indices)
        if new_pos:
            self._refresh_after_edit(new_pos)
            self._set_status_message(f"동작 {len(new_pos)}개를 복제했습니다.")

    def _copy_selected(self) -> None:
        self._copy_indices(self._selected())

    def _copy_indices(self, indices: list[int]) -> None:
        if not indices:
            return
        self.clipboard = am.copy_indices(self.macro.actions, indices)
        self._set_status_message(f"동작 {len(self.clipboard)}개를 복사했습니다.")

    def _paste_after_selection(self) -> None:
        sel = self._selected()
        index = (sel[-1] + 1) if sel else len(self.macro.actions)
        self._paste_at(index)

    def _paste_at(self, index: int) -> None:
        if self._playing or self._recording:
            return
        if not self.clipboard:
            self._set_status_message("먼저 복사할 동작을 복사해 주세요.")
            return
        pasted = am.paste_actions(self.macro.actions, self.clipboard, index)
        if pasted:
            self._refresh_after_edit(pasted)
            self._set_status_message(f"동작 {len(pasted)}개를 붙여넣었습니다.")

    def _move_selected_up(self) -> None:
        self._move_indices_up(self._selected())

    def _move_indices_up(self, indices: list[int]) -> None:
        if self._playing or self._recording or not indices:
            return
        new_sel = am.move_up(self.macro.actions, indices)
        self._refresh_after_edit(new_sel)

    def _move_selected_down(self) -> None:
        self._move_indices_down(self._selected())

    def _move_indices_down(self, indices: list[int]) -> None:
        if self._playing or self._recording or not indices:
            return
        new_sel = am.move_down(self.macro.actions, indices)
        self._refresh_after_edit(new_sel)

    def _move_step_indices(self, indices: list[int], step: int) -> None:
        if step < 0:
            self._move_indices_up(indices)
        else:
            self._move_indices_down(indices)

    def _reorder_indices(self, indices: list[int], target: int) -> None:
        if self._playing or self._recording:
            return
        new_sel = am.move_to(self.macro.actions, indices, target)
        if new_sel:
            self._refresh_after_edit(new_sel)

    # ================================================================ 녹화
    def _start_recording(self) -> None:
        if self._playing or self._recording:
            return
        if not input_backend_available():
            QMessageBox.warning(
                self,
                "녹화 기능 사용 불가",
                "녹화 기능을 사용하려면 pynput 패키지가 필요합니다.\n"
                "명령 프롬프트에서 'pip install pynput' 을 실행한 뒤 다시 시작해 주세요.",
            )
            return
        try:
            started = self.engine.start_recording(self.settings.recording)
        except Exception as exc:  # InputBackendError 포함
            QMessageBox.warning(self, "녹화 시작 실패", str(exc))
            return
        if not started:
            return
        self._recording = True
        self._rec_timer.start()
        self._apply_busy_ui()
        self._set_pill("녹화 중", "pill-recording")
        self._set_status_message("녹화 중입니다… 마우스와 키보드로 원하는 작업을 하세요.")
        self.toolbar_widget.act_privacy.setChecked(False)
        self._show_banner(
            f"● 녹화 중 — {hotkey_display(self.settings.hotkeys.record_stop)}(녹화 중지) · "
            f"{hotkey_display(self.settings.hotkeys.privacy_toggle)}(민감정보 보호)",
            "error",
        )
        self.lbl_rec_time.setText("녹화 시간 00:00.0")

    def _on_recording_started(self) -> None:
        pass

    def _on_rec_tick(self) -> None:
        if not self._recording:
            return
        elapsed = self.engine.recording_elapsed_ms()
        self.lbl_rec_time.setText(f"녹화 시간 {_fmt_elapsed(elapsed)}")
        if self.engine.privacy_paused:
            self._set_status_message("민감정보 보호 중 — 녹화가 잠시 멈춰 있습니다. 다시 누르면 이어서 기록합니다.")

    def _stop_recording(self) -> None:
        if not self._recording:
            return
        self._rec_timer.stop()
        result: RecordingResult | None = self.engine.stop_recording()
        self._recording = False
        self._apply_busy_ui()
        self.toolbar_widget.act_privacy.setChecked(False)
        if result is None:
            self._hide_banner()
            return
        if not result.actions:
            self._set_pill("대기 중", "pill")
            self._set_status_message("녹화된 동작이 없습니다.")
            self._show_banner("녹화된 동작이 없습니다. 녹화를 시작한 뒤 마우스나 키보드를 사용해 보세요.", "warn")
            return
        name = self.macro.name if self.macro.name and self.macro.name != "새 매크로" and not self.file_path else (
            f"녹화 매크로 {datetime.now().strftime('%m-%d %H:%M')}"
        )
        macro = result.to_macro(name=name)
        macro.playback.speed = float(self.settings.default_speed or 1.0)
        self.macro = macro
        self.file_path = None
        self.dirty = True
        self.timeline_panel.set_actions(self.macro.actions, fit=True)
        self._load_options_to_widgets()
        self._load_macro_to_ui()
        self._set_pill("대기 중", "pill")
        self._set_status_message(
            f"녹화 완료 — 동작 {len(macro.actions)}개 · {format_duration(result.duration_ms)} · "
            f"해상도 {macro.screen_width}×{macro.screen_height}"
        )
        self._show_banner(
            f"녹화를 마쳤습니다: 동작 {len(macro.actions)}개 ({format_duration(result.duration_ms)}). "
            "필요 없는 동작을 지우거나 대기시간을 고친 뒤 실행해 보세요.",
            "info",
        )
        self.lbl_rec_time.setText(f"녹화 시간 {_fmt_elapsed(result.duration_ms)}")

    def _on_recording_stopped(self, _result) -> None:
        pass

    def _on_privacy_toggled(self, checked: bool) -> None:
        if self._loading_rec_opts:
            return
        if self._recording:
            self.engine.set_privacy_pause(checked)

    def _on_privacy_changed(self, paused: bool) -> None:
        tb = self.toolbar_widget
        tb.act_privacy.blockSignals(True)
        tb.act_privacy.setChecked(paused)
        tb.act_privacy.blockSignals(False)
        if self._recording:
            if paused:
                self._set_status_message("민감정보 보호 중 — 녹화가 잠시 멈춰 있습니다.")
                self._show_banner(
                    f"민감정보 보호: 녹화 일시 중지 중 — 비밀번호 등이 기록되지 않습니다. "
                    f"다시 누르면({hotkey_display(self.settings.hotkeys.privacy_toggle)}) 이어서 기록합니다.",
                    "warn",
                )
            else:
                self._set_status_message("녹화를 이어서 기록합니다.")
                self._show_banner(
                    f"● 녹화 중 — {hotkey_display(self.settings.hotkeys.record_stop)}(녹화 중지) · "
                    f"{hotkey_display(self.settings.hotkeys.privacy_toggle)}(민감정보 보호)",
                    "error",
                )

    def _show_banner(self, text: str, level: str = "info") -> None:
        self.notice_banner.set_text(text, level)
        self.notice_banner.setVisible(True)

    def _hide_banner(self) -> None:
        self.notice_banner.setVisible(False)

    def _apply_busy_ui(self) -> None:
        self._update_actions_enabled()
        if self._recording:
            self.action_table.setEnabled(False)

    # ================================================================ 실행
    def _run_from_selected(self) -> None:
        sel = self._selected()
        if sel:
            self._run_from_index(sel[0])

    def _run_from_index(self, index: int) -> None:
        if self._playing or self._recording:
            return
        self._run_macro(start_index_override=int(index))

    def _current_options(self, start_index_override: int | None = None) -> PlaybackOptions:
        self._sync_options_to_model()
        opts = self.macro.playback.clone()
        if start_index_override is not None:
            opts.start_index = max(0, int(start_index_override))
        return opts

    def _run_macro(self, start_index_override: int | None = None) -> None:
        if self._playing or self._recording:
            return
        if not self.macro.actions:
            QMessageBox.information(
                self,
                "실행할 동작 없음",
                "실행할 동작이 없습니다.\n먼저 녹화를 하거나 매크로 라이브러리에서 템플릿을 불러와 주세요.",
            )
            return
        cur_res = self._get_current_resolution()
        options = self._current_options(start_index_override)
        if options.start_index >= len(self.macro.actions):
            options.start_index = 0

        safety = SafetyManager(
            check_coordinates=self.settings.check_coordinates,
            warn_resolution_change=self.settings.warn_resolution_change,
        )
        issues = safety.check_macro(self.macro, current_resolution=cur_res, options=options)
        blocking = safety.has_blocking(issues)

        apply_scaling = bool(self.settings.auto_fit_resolution and needs_scaling(self.macro.resolution, cur_res))
        if self.settings.confirm_before_run or blocking:
            dlg = PreviewDialog(
                self.macro,
                options,
                current_resolution=cur_res,
                issues=issues,
                auto_scale=apply_scaling,
                parent=self,
            )
            if dlg.exec() != PreviewDialog.DialogCode.Accepted:
                return
            apply_scaling = dlg.apply_scaling
        elif blocking:
            QMessageBox.warning(self, "실행할 수 없음", "\n".join(i.message for i in safety.errors(issues)))
            return

        self._launch_playback(options, cur_res, apply_scaling)

    def _launch_playback(self, options: PlaybackOptions, cur_res: tuple[int, int], apply_scaling: bool) -> None:
        try:
            started = self.engine.start_playback(
                self.macro,
                options=options,
                actions=list(self.macro.actions),
                apply_scaling=apply_scaling,
                recorded_resolution=self.macro.resolution,
                current_resolution=cur_res,
            )
        except Exception as exc:
            QMessageBox.warning(self, "실행할 수 없음", str(exc))
            return
        if not started:
            return
        self._playing = True
        self._paused = False
        self.toolbar_widget.set_paused(False)
        self._apply_busy_ui()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setFormat("%p%")
        self._set_pill("실행 중", "pill-running")
        self._hide_banner()
        self._set_status_message("매크로를 실행합니다…")

    def _toggle_pause(self) -> None:
        if not self._playing:
            return
        self.engine.toggle_pause_playback()

    def _stop_playback(self) -> None:
        if self._playing:
            self.engine.stop_playback()

    def _emergency_stop(self) -> None:
        if self._playing:
            self.engine.stop_playback()
            self._set_status_message("긴급 중지 — 실행을 멈췄습니다.")
        if self._recording:
            self._stop_recording()
            self._set_status_message("긴급 중지 — 녹화를 멈췄습니다.")

    def _on_playback_state(self, state: str) -> None:
        if state == PlaybackState.RUNNING.value:
            self._paused = False
            self.toolbar_widget.set_paused(False)
            self._set_pill("실행 중", "pill-running")
        elif state == PlaybackState.PAUSED.value:
            self._paused = True
            self.toolbar_widget.set_paused(True)
            self._set_pill("일시정지", "pill-paused")
            self._set_status_message("일시정지됨 — 다시 시작을 누르면 이어서 실행합니다.")

    def _on_playback_progress(self, idx: int, total: int, iteration: int, total_iters: int) -> None:
        if not self._playing:
            return
        if total_iters > 0:
            done = (iteration - 1) * total + idx + 1
            all_count = total_iters * total
            self.progress.setRange(0, max(1, all_count))
            self.progress.setValue(done)
            self.progress.setFormat("%p%")
            self._set_status_message(
                f"실행 중 — {iteration}/{total_iters}회차 · 동작 {idx + 1}/{total} "
                f"({self.macro.actions[idx].type_label if idx < len(self.macro.actions) else ''})"
            )
        else:
            self.progress.setRange(0, max(1, total))
            self.progress.setValue(idx + 1)
            self.progress.setFormat(f"{iteration}회차")
            self._set_status_message(
                f"실행 중 — {iteration}회차(무한/시간 반복) · 동작 {idx + 1}/{total}"
            )
        self.action_table.set_playhead(idx)
        self.timeline_panel.set_playhead(idx)

    def _on_playback_finished(self, result: PlaybackResult) -> None:
        self._playing = False
        self._paused = False
        self.toolbar_widget.set_paused(False)
        self.action_table.set_playhead(None)
        self.timeline_panel.set_playhead(None)
        self.progress.setRange(0, 100)
        state = result.state
        if state == PlaybackState.COMPLETED:
            self.progress.setValue(100)
            self._set_pill("실행 완료", "pill-success")
            msg = result.message or (
                f"실행 완료 — {result.iterations}회 · 동작 {result.actions_executed:,}개 · "
                f"{format_duration(result.elapsed_ms)}"
            )
            self._set_status_message(msg)
            if result.message:
                self._show_banner(result.message, "info")
        elif state == PlaybackState.STOPPED:
            self.progress.setValue(0)
            self._set_pill("사용자 중지", "pill")
            self._set_status_message(
                f"사용자가 실행을 중지했습니다. ({result.iterations}회차 · 동작 {result.actions_executed:,}개 실행)"
            )
        elif state == PlaybackState.ERROR:
            self.progress.setValue(0)
            self._set_pill("오류 발생", "pill-recording")
            self._set_status_message("실행 중 오류가 발생했습니다.")
            if self.isVisible():
                QMessageBox.warning(self, "실행 오류", result.message or "실행 중 오류가 발생했습니다.")
        self._apply_busy_ui()
        self._update_title()

    # ================================================================ 미리보기·라이브러리·도움말
    def _open_preview_dialog(self) -> None:
        if self._playing or self._recording:
            return
        cur_res = self._get_current_resolution()
        options = self._current_options()
        if not self.macro.actions:
            QMessageBox.information(self, "실행 전 미리보기", "보여 줄 동작이 없습니다. 먼저 녹화하거나 템플릿을 불러와 주세요.")
            return
        safety = SafetyManager(
            check_coordinates=self.settings.check_coordinates,
            warn_resolution_change=self.settings.warn_resolution_change,
        )
        issues = safety.check_macro(self.macro, current_resolution=cur_res, options=options)
        dlg = PreviewDialog(
            self.macro,
            options,
            current_resolution=cur_res,
            issues=issues,
            auto_scale=bool(self.settings.auto_fit_resolution and needs_scaling(self.macro.resolution, cur_res)),
            parent=self,
        )
        dlg.exec()

    def _open_library(self) -> None:
        if self._playing or self._recording:
            return
        dlg = MacroLibraryDialog(
            self._make_library(),
            screen_size=self._get_current_resolution(),
            current_macro=self.macro,
            parent=self,
        )
        if dlg.exec() and dlg.chosen_macro is not None:
            if not self._confirm_discard():
                return
            self._set_macro_object(dlg.chosen_macro, path=None, dirty=True)
            self._set_status_message(f"라이브러리에서 '{self.macro.name}'을(를) 불러왔습니다.")
            self._set_pill("대기 중", "pill")

    def _open_help(self) -> None:
        HelpDialog(self.settings.hotkeys.mapping(), self).exec()

    def _show_about(self) -> None:
        QMessageBox.about(
            self,
            f"{APP_NAME} 정보",
            f"<b>{APP_NAME}</b> v{APP_VERSION}<br>100% 오프라인 데스크톱 매크로 도구<br><br>"
            "마우스·키보드 동작을 녹화하고 편집해 반복 실행합니다.<br>"
            "모든 데이터는 내 컴퓨터에만 저장되며 외부로 전송하지 않습니다.<br><br>"
            "매크로 파일 확장자: .ocmacro",
        )

    # ================================================================ 보기·타임라인
    def _on_toggle_timeline(self, checked: bool) -> None:
        self.timeline_panel.setVisible(bool(checked))
        self.settings.show_timeline = bool(checked)
        self._save_settings_quietly()
        if checked:
            self.timeline_panel.fit()

    # ================================================================ 종료
    def closeEvent(self, event) -> None:  # noqa: N802
        if self._playing:
            self.engine.stop_playback()
            self.engine.wait_playback(timeout=2.0)
        if self._recording:
            self._rec_timer.stop()
            self.engine.cancel_recording()
            self._recording = False
        if self.dirty and self.isVisible():
            if not self._confirm_discard():
                event.ignore()
                return
        try:
            self.engine.shutdown()
        except Exception:
            pass
        self._save_settings_quietly()
        event.accept()
