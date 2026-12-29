"""설정 대화상자(단축키·저장 경로·테마·녹화·재생·안전)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.hotkey_manager import find_conflicts, hotkey_display
from models.config import (
    AppSettings,
    DEFAULT_HOTKEYS,
    HOTKEY_ACTION_LABELS,
    HOTKEY_ORDER,
)
from storage import paths
from storage.validator import MAX_ACTIONS, MAX_COORD, MAX_DELAY_MS, MAX_FILE_BYTES, MAX_REPEAT_COUNT
from .widgets import Banner, HotkeyEdit, repolish

TAB_HOTKEYS = 0
TAB_SAVE = 1
TAB_THEME = 2
TAB_RECORDING = 3
TAB_PLAYBACK = 4
TAB_SAFETY = 5


class SettingsDialog(QDialog):
    """프로그램 설정을 바꾸는 대화상자."""

    def __init__(self, settings: AppSettings, parent=None, initial_tab: int = 0):
        super().__init__(parent)
        self.setWindowTitle("설정")
        self.setModal(True)
        self.resize(620, 700)
        self.setMinimumSize(560, 520)
        self._settings = settings.clone()

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 12)
        root.setSpacing(10)

        title = QLabel("설정", self)
        title.setProperty("role", "title")
        root.addWidget(title)

        self.tabs = QTabWidget(self)
        root.addWidget(self.tabs, 1)
        self._build_hotkeys_tab()
        self._build_save_tab()
        self._build_theme_tab()
        self._build_recording_tab()
        self._build_playback_tab()
        self._build_safety_tab()
        self.tabs.setCurrentIndex(max(0, min(initial_tab, self.tabs.count() - 1)))

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.Apply,
            self,
        )
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok_btn.setText("확인")
        ok_btn.setProperty("role", "primary")
        repolish(ok_btn)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("취소")
        apply_btn = buttons.button(QDialogButtonBox.StandardButton.Apply)
        apply_btn.setText("적용")
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        apply_btn.clicked.connect(self._on_apply)
        root.addWidget(buttons)

        self._conflict_banner: Banner | None = None
        self._refresh_conflict_banner()

    # ================================================================ 단축키
    def _build_hotkeys_tab(self) -> None:
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(14, 14, 14, 12)
        lay.setSpacing(10)

        self.chk_hotkeys_enabled = QCheckBox("전역 단축키 사용 (프로그램 창이 비활성화되어 있어도 단축키로 제어)", page)
        self.chk_hotkeys_enabled.setChecked(self._settings.hotkeys.enabled)
        lay.addWidget(self.chk_hotkeys_enabled)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        self.hotkey_edits: dict[str, HotkeyEdit] = {}
        mapping = self._settings.hotkeys.mapping()
        for row, action in enumerate(HOTKEY_ORDER):
            label = QLabel(HOTKEY_ACTION_LABELS.get(action, action), page)
            edit = HotkeyEdit(mapping.get(action, ""), page)
            edit.hotkeyChanged.connect(lambda _hk=None: self._refresh_conflict_banner())
            self.hotkey_edits[action] = edit
            grid.addWidget(label, row, 0)
            grid.addWidget(edit, row, 1, Qt.AlignmentFlag.AlignLeft)
        grid.setColumnStretch(2, 1)
        lay.addLayout(grid)

        btn_reset = QPushButton("기본 단축키로 되돌리기", page)
        btn_reset.clicked.connect(self._reset_hotkeys)
        row = QHBoxLayout()
        row.addWidget(btn_reset)
        row.addStretch(1)
        lay.addLayout(row)

        self._conflict_holder = QVBoxLayout()
        lay.addLayout(self._conflict_holder)

        tip = QLabel(
            "· 단축키 칸을 클릭한 뒤 원하는 키를 누르세요. (예: F6, Ctrl+F8, Alt+Shift+P)\n"
            "· 수정자 없이 쓰는 단축키는 F1~F24, Esc, Pause, Print Screen, Insert, Delete, Home, End, "
            "Page Up/Down, 화살표 키만 가능합니다.\n"
            "· 다른 프로그램이 같은 키를 쓰고 있으면 그 키는 동작하지 않을 수 있습니다. 그럴 때는 조합키(Ctrl+F8 등)로 바꿔 주세요.",
            page,
        )
        tip.setProperty("muted", "true")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        lay.addStretch(1)
        self.tabs.addTab(page, "단축키")

    def _reset_hotkeys(self) -> None:
        for action, edit in self.hotkey_edits.items():
            edit.set_hotkey(DEFAULT_HOTKEYS.get(action, ""))
        self._refresh_conflict_banner()

    def _current_hotkey_mapping(self) -> dict[str, str]:
        return {action: edit.hotkey() for action, edit in self.hotkey_edits.items()}

    def _refresh_conflict_banner(self) -> None:
        if not hasattr(self, "_conflict_holder"):
            return
        # 이전 배너 제거
        while self._conflict_holder.count():
            item = self._conflict_holder.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        problems = find_conflicts(self._current_hotkey_mapping())
        if problems:
            banner = Banner("단축키 확인 필요 · " + " / ".join(problems), "error", self)
            self._conflict_holder.addWidget(banner)
            self._conflict_banner = banner
        else:
            self._conflict_banner = None

    # ================================================================ 저장 경로
    def _build_save_tab(self) -> None:
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(14, 14, 14, 12)
        lay.setSpacing(10)

        form = QFormLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        self.dir_edit = QLineEdit(self._settings.default_save_dir, page)
        self.dir_edit.setPlaceholderText(f"비워 두면 기본 폴더 사용: {paths.user_macros_dir()}")
        btn_browse = QPushButton("찾아보기…", page)
        btn_browse.clicked.connect(self._browse_dir)
        row = QHBoxLayout()
        row.addWidget(self.dir_edit, 1)
        row.addWidget(btn_browse)
        form.addRow("기본 저장 폴더", row)
        lay.addLayout(form)

        info = QLabel(
            f"· 매크로 파일 확장자는 .ocmacro 이고, 내용은 JSON 텍스트입니다.\n"
            f"· 기본 저장 폴더: {paths.user_macros_dir()}\n"
            f"· 설정 파일: {paths.settings_path()}",
            page,
        )
        info.setProperty("muted", "true")
        info.setWordWrap(True)
        lay.addWidget(info)
        lay.addStretch(1)
        self.tabs.addTab(page, "저장")

    def _browse_dir(self) -> None:
        start = self.dir_edit.text().strip() or str(paths.user_macros_dir())
        chosen = QFileDialog.getExistingDirectory(self, "기본 저장 폴더 선택", start)
        if chosen:
            self.dir_edit.setText(chosen)

    # ================================================================ 테마
    def _build_theme_tab(self) -> None:
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(14, 14, 14, 12)
        lay.setSpacing(10)
        self.radio_dark = QRadioButton("다크 테마 (기본)", page)
        self.radio_light = QRadioButton("라이트 테마", page)
        (self.radio_dark if self._settings.theme != "light" else self.radio_light).setChecked(True)
        lay.addWidget(self.radio_dark)
        lay.addWidget(self.radio_light)
        note = QLabel("확인을 누르면 프로그램 전체에 바로 적용됩니다.", page)
        note.setProperty("muted", "true")
        lay.addWidget(note)
        lay.addStretch(1)
        self.tabs.addTab(page, "테마")

    # ================================================================ 녹화 옵션
    def _build_recording_tab(self) -> None:
        rec = self._settings.recording
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(14, 14, 14, 12)
        lay.setSpacing(10)

        box_mouse = QGroupBox("마우스 녹화", page)
        gm = QFormLayout(box_mouse)
        gm.setHorizontalSpacing(12)
        gm.setVerticalSpacing(8)
        self.chk_record_mouse_move = QCheckBox("마우스 이동 기록", box_mouse)
        self.chk_record_mouse_move.setChecked(rec.record_mouse_move)
        gm.addRow(self.chk_record_mouse_move)
        self.chk_clicks_only = QCheckBox("클릭 동작만 기록 (간소화 모드 — 이동은 기록하지 않음)", box_mouse)
        self.chk_clicks_only.setChecked(rec.clicks_only)
        gm.addRow(self.chk_clicks_only)
        self.spin_move_interval = QSpinBox(box_mouse)
        self.spin_move_interval.setRange(0, 5000)
        self.spin_move_interval.setSingleStep(10)
        self.spin_move_interval.setSuffix(" ms")
        self.spin_move_interval.setValue(rec.move_interval_ms)
        gm.addRow("이동 기록 간격", self.spin_move_interval)
        self.spin_min_distance = QSpinBox(box_mouse)
        self.spin_min_distance.setRange(0, 500)
        self.spin_min_distance.setSuffix(" px")
        self.spin_min_distance.setValue(rec.min_move_distance_px)
        gm.addRow("최소 이동 거리 (짧은 이동 합치기)", self.spin_min_distance)
        lay.addWidget(box_mouse)

        box_key = QGroupBox("키보드 녹화", page)
        gk = QFormLayout(box_key)
        gk.setHorizontalSpacing(12)
        gk.setVerticalSpacing(8)
        self.chk_record_keyboard = QCheckBox("키보드 입력 기록", box_key)
        self.chk_record_keyboard.setChecked(rec.record_keyboard)
        gk.addRow(self.chk_record_keyboard)
        self.chk_key_release = QCheckBox("키를 떼는 동작까지 기록 (끄면 '키 한 번 누르기'로 기록)", box_key)
        self.chk_key_release.setChecked(rec.record_key_release)
        gk.addRow(self.chk_key_release)
        self.chk_merge_text = QCheckBox("연속으로 친 글자를 하나의 텍스트 입력으로 묶기 (한글 조합 지원)", box_key)
        self.chk_merge_text.setChecked(rec.merge_typed_text)
        gk.addRow(self.chk_merge_text)
        self.edit_excluded_keys = QLineEdit(", ".join(rec.excluded_keys), box_key)
        self.edit_excluded_keys.setPlaceholderText("예: capslock, win  (쉼표로 구분)")
        gk.addRow("녹화에서 제외할 키", self.edit_excluded_keys)
        note = QLabel("단축키로 쓰는 키(F6~F10, Esc 등)는 자동으로 제외됩니다.", box_key)
        note.setProperty("muted", "true")
        gk.addRow(note)
        lay.addWidget(box_key)

        box_etc = QGroupBox("개인정보 보호 · 기타", page)
        ge = QFormLayout(box_etc)
        ge.setHorizontalSpacing(12)
        ge.setVerticalSpacing(8)
        self.chk_privacy = QCheckBox("민감정보 보호 사용 (녹화를 잠시 멈추는 토글 — 기본 F12)", box_etc)
        self.chk_privacy.setChecked(rec.sensitive_pause_enabled)
        ge.addRow(self.chk_privacy)
        self.spin_max_delay = QSpinBox(box_etc)
        self.spin_max_delay.setRange(1, 3600)
        self.spin_max_delay.setSuffix(" 초")
        self.spin_max_delay.setValue(max(1, rec.max_recorded_delay_ms // 1000))
        ge.addRow("녹화 중 기록할 최대 대기시간", self.spin_max_delay)
        lay.addWidget(box_etc)
        lay.addStretch(1)
        self.tabs.addTab(self._wrap_scroll(page), "녹화")

    def _wrap_scroll(self, page: QWidget) -> QScrollArea:
        """탭 내용이 길면 스크롤할 수 있게 감싼다."""
        sa = QScrollArea(self)
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.Shape.NoFrame)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sa.setWidget(page)
        return sa

    # ================================================================ 재생 옵션
    def _build_playback_tab(self) -> None:
        s = self._settings
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(14, 14, 14, 12)
        lay.setSpacing(10)

        form = QFormLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        self.spin_default_speed = QDoubleSpinBox(page)
        self.spin_default_speed.setRange(0.25, 4.0)
        self.spin_default_speed.setSingleStep(0.25)
        self.spin_default_speed.setDecimals(2)
        self.spin_default_speed.setSuffix(" 배")
        self.spin_default_speed.setValue(s.default_speed)
        form.addRow("새 매크로 기본 실행 속도", self.spin_default_speed)
        lay.addLayout(form)

        self.chk_confirm_run = QCheckBox("실행 전에 미리보기 확인 창 보기", page)
        self.chk_confirm_run.setChecked(s.confirm_before_run)
        lay.addWidget(self.chk_confirm_run)
        self.chk_auto_fit = QCheckBox("해상도가 다르면 좌표 비율 자동 보정", page)
        self.chk_auto_fit.setChecked(s.auto_fit_resolution)
        lay.addWidget(self.chk_auto_fit)
        self.chk_warn_resolution = QCheckBox("해상도 차이 경고 표시", page)
        self.chk_warn_resolution.setChecked(s.warn_resolution_change)
        lay.addWidget(self.chk_warn_resolution)
        self.chk_check_coords = QCheckBox("실행 전 비정상 좌표 검사", page)
        self.chk_check_coords.setChecked(s.check_coordinates)
        lay.addWidget(self.chk_check_coords)
        lay.addStretch(1)
        self.tabs.addTab(page, "재생")

    # ================================================================ 안전 설정
    def _build_safety_tab(self) -> None:
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(14, 14, 14, 12)
        lay.setSpacing(8)
        title = QLabel("안전 한도 (프로그램에 고정된 보호 기준)", page)
        title.setProperty("role", "section")
        lay.addWidget(title)
        lines = [
            f"· 최대 반복 횟수: {MAX_REPEAT_COUNT:,}회",
            "· 무한 반복: 중지(F10/ESC)할 때까지 계속되며, 안전 한도 100,000회에서 자동 정지",
            f"· 동작 하나의 최대 대기시간: {MAX_DELAY_MS // 60000}분",
            f"· 좌표 허용 범위: 0 ~ {MAX_COORD:,}",
            f"· 매크로 파일 최대 크기: {MAX_FILE_BYTES // (1024 * 1024)} MB, 최대 동작 수 {MAX_ACTIONS:,}개",
            "· 실행 중 ESC를 누르면 즉시 멈춥니다(긴급 중지).",
            "· 실행 오류가 나면 누르고 있던 키·마우스 버튼을 모두 떼고 자동으로 중지합니다.",
            "· 외부 매크로 파일은 검증을 통과한 것만 열 수 있고, 어떤 코드도 실행하지 않습니다.",
        ]
        for line in lines:
            lbl = QLabel(line, page)
            lbl.setWordWrap(True)
            lay.addWidget(lbl)
        lay.addStretch(1)
        self.tabs.addTab(page, "안전")

    # ================================================================ 결과
    def _collect(self) -> AppSettings:
        s = self._settings.clone()
        s.theme = "light" if self.radio_light.isChecked() else "dark"
        s.default_save_dir = self.dir_edit.text().strip()
        # 단축키
        s.hotkeys.enabled = self.chk_hotkeys_enabled.isChecked()
        s.hotkeys.set_from_mapping(self._current_hotkey_mapping())
        # 녹화
        r = s.recording
        r.record_mouse_move = self.chk_record_mouse_move.isChecked()
        r.clicks_only = self.chk_clicks_only.isChecked()
        r.move_interval_ms = int(self.spin_move_interval.value())
        r.min_move_distance_px = int(self.spin_min_distance.value())
        r.record_keyboard = self.chk_record_keyboard.isChecked()
        r.record_key_release = self.chk_key_release.isChecked()
        r.merge_typed_text = self.chk_merge_text.isChecked()
        raw_ex = self.edit_excluded_keys.text().replace(";", ",").split(",")
        r.excluded_keys = [k.strip().lower() for k in raw_ex if k.strip()][:50]
        r.sensitive_pause_enabled = self.chk_privacy.isChecked()
        r.max_recorded_delay_ms = int(self.spin_max_delay.value()) * 1000
        # 재생
        s.default_speed = float(self.spin_default_speed.value())
        s.confirm_before_run = self.chk_confirm_run.isChecked()
        s.auto_fit_resolution = self.chk_auto_fit.isChecked()
        s.warn_resolution_change = self.chk_warn_resolution.isChecked()
        s.check_coordinates = self.chk_check_coords.isChecked()
        return s

    def _validate(self) -> bool:
        problems = find_conflicts(self._current_hotkey_mapping())
        if problems:
            self.tabs.setCurrentIndex(TAB_HOTKEYS)
            self._refresh_conflict_banner()
            QMessageBox.warning(
                self,
                "단축키 확인",
                "단축키 설정에 문제가 있어 저장할 수 없습니다.\n\n" + "\n".join(f"· {p}" for p in problems),
            )
            return False
        return True

    def _on_accept(self) -> None:
        if not self._validate():
            return
        self._settings = self._collect()
        self.accept()

    def _on_apply(self) -> None:
        if not self._validate():
            return
        self._settings = self._collect()

    def result_settings(self) -> AppSettings:
        """확인을 누른 뒤의 설정."""
        return self._settings.clone()

    def hotkey_summary_text(self) -> str:
        mapping = self._current_hotkey_mapping()
        return " · ".join(f"{HOTKEY_ACTION_LABELS[a]} {hotkey_display(mapping[a])}" for a in HOTKEY_ORDER)
