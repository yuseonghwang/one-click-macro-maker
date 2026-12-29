"""GUI 오프스크린 스모크 테스트(PySide6 + QT_QPA_PLATFORM=offscreen).

Qt를 불러올 수 없는 환경에서는 자동으로 건너뛴다.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def gui(qapp, tmp_data_dir, tmp_path):
    """메인 창을 띄운 뒤 끝나면 닫는다."""
    from gui import theme
    from gui.main_window import MainWindow
    from models.config import AppSettings
    from storage.settings import SettingsStore

    settings = AppSettings()
    theme.apply_theme(qapp, settings.theme)
    store = SettingsStore(tmp_path / "settings.json")
    win = MainWindow(
        settings_store=store,
        settings=settings,
        current_resolution=(1920, 1080),
        start_hotkeys=False,
    )
    win.resize(1440, 900)
    win.show()
    qapp.processEvents()
    yield win
    win.dirty = False
    win.close()
    qapp.processEvents()


def _demo_macro():
    from models.action import Action, ActionType
    from models.macro import Macro, PlaybackOptions

    acts = [
        Action(type=ActionType.CLICK.value, x=640, y=380, button="left", delay_ms=100),
        Action(type=ActionType.KEY_TYPE.value, text="안녕하세요", delay_ms=200),
        Action(type=ActionType.KEY_PRESS.value, key="enter", delay_ms=100),
        Action(type=ActionType.SCROLL.value, x=980, y=510, scroll_amount=-5, delay_ms=150),
    ]
    return Macro(name="샘플", screen_width=1920, screen_height=1080, actions=acts,
                 playback=PlaybackOptions(repeat_mode="count", repeat_count=3, repeat_interval_ms=500))


def test_main_window_title_and_empty_state(gui):
    from models.config import APP_NAME

    assert APP_NAME in gui.windowTitle()
    assert gui.action_table.rowCount() == 0
    assert gui.toolbar_widget.act_record.isEnabled()
    assert gui.toolbar_widget.act_play.isEnabled()
    assert not gui.toolbar_widget.act_record_stop.isEnabled()
    assert not gui.toolbar_widget.act_pause.isEnabled()


def test_main_window_loads_macro_into_table_timeline_and_options(gui, qapp):
    macro = _demo_macro()
    gui._set_macro_object(macro, path=None, dirty=False)
    qapp.processEvents()
    assert gui.action_table.rowCount() == 4
    assert gui.name_edit.text() == "샘플"
    assert gui.mode_combo.currentData() == "count"
    assert gui.count_spin.value() == 3
    assert gui.interval_spin.value() == 500
    assert len(gui.timeline_panel.widget._actions) == 4
    assert gui.sum_labels["total"].text() == "4개"
    assert gui.sum_labels["clicks"].text() == "1회"
    assert "총 3회" not in gui.est_value_label.text()
    assert "초" in gui.est_value_label.text()
    # 선택 동기화
    gui.action_table.select_indices([1])
    qapp.processEvents()
    assert gui.timeline_panel.widget.selected_indices() == [1]
    gui.timeline_panel.widget.set_selected([0, 2])
    gui.timeline_panel.widget.selectionChanged.emit([0, 2])
    qapp.processEvents()
    assert gui.action_table.selected_indices() == [0, 2]


def test_edit_operations_update_ui_and_dirty_flag(gui, qapp):
    gui._set_macro_object(_demo_macro(), path=None, dirty=False)
    qapp.processEvents()
    # 복사 → 붙여넣기
    gui._copy_indices([0])
    gui._paste_at(1)
    assert gui.action_table.rowCount() == 5
    assert gui.dirty is True
    # 복제
    gui._duplicate_indices([0])
    assert len(gui.macro.actions) == 6
    # 위로/아래로/순서 변경
    gui._move_indices_up([1])
    gui._move_indices_down([0])
    gui._reorder_indices([5], 0)
    # 삭제
    gui._delete_indices([0, 1])
    assert len(gui.macro.actions) == 4
    assert gui.action_table.rowCount() == 4
    assert "*" in gui.windowTitle()


def test_sidebar_options_sync_into_macro(gui, qapp):
    gui._set_macro_object(_demo_macro(), path=None, dirty=False)
    qapp.processEvents()
    gui.mode_combo.setCurrentIndex(gui.mode_combo.findData("infinite"))
    qapp.processEvents()
    assert gui.macro.playback.repeat_mode == "infinite"
    assert not gui.count_spin.isEnabled()
    assert gui.duration_spin.isEnabled() is False
    assert "무한" in gui.est_value_label.text()
    gui.mode_combo.setCurrentIndex(gui.mode_combo.findData("duration"))
    gui.duration_spin.setValue(2)
    assert gui.macro.playback.duration_ms == 120_000
    gui.speed_spin.setValue(2.0)
    assert gui.macro.playback.speed == 2.0
    assert gui.speed_slider.value() == 200


def test_theme_toggle_switches_palette(gui, qapp):
    from gui import theme

    assert theme.current_theme() == "dark"
    gui._toggle_theme()
    qapp.processEvents()
    assert gui.settings.theme == "light"
    assert theme.current_theme() == "light"
    gui._toggle_theme()
    assert gui.settings.theme == "dark"


def test_resolution_label_warns_when_different(gui, qapp):
    gui._resolution_override = (2560, 1440)
    gui._set_macro_object(_demo_macro(), path=None, dirty=False)
    qapp.processEvents()
    assert "비율 보정" in gui.res_label.text()


def test_window_grab_produces_image(gui, qapp):
    gui._set_macro_object(_demo_macro(), path=None, dirty=False)
    qapp.processEvents()
    gui.timeline_panel.fit()
    qapp.processEvents()
    pix = gui.grab()
    assert not pix.isNull()
    assert pix.width() >= 1000 and pix.height() >= 700


def test_action_editor_dialog_builds_and_validates(qapp):
    from gui.editor_dialog import ActionEditorDialog
    from models.action import Action, ActionType

    dlg = ActionEditorDialog(Action(type="click", x=10, y=20, delay_ms=100))
    dlg.x_spin.setValue(333)
    dlg.y_spin.setValue(444)
    dlg.delay_spin.setValue(250)
    dlg.label_edit.setText("로그인 버튼")
    built = dlg._build()
    assert (built.x, built.y, built.delay_ms, built.label) == (333, 444, 250, "로그인 버튼")
    assert built.type == "click"
    assert built.id == dlg._original.id

    # 키 동작: 빈 키는 거부
    key_dlg = ActionEditorDialog(Action(type="key_press", key="enter"))
    key_dlg.key_combo.setCurrentText("")
    with pytest.raises(ValueError):
        key_dlg._build()
    key_dlg.key_combo.setCurrentText("F5")
    key_dlg.mod_checks["ctrl"].setChecked(True)
    kb = key_dlg._build()
    assert kb.key == "f5" and kb.modifiers == ["ctrl"]

    # 텍스트 동작
    t_dlg = ActionEditorDialog(Action(type="key_type", text="abc"))
    t_dlg.text_edit.setPlainText("")
    with pytest.raises(ValueError):
        t_dlg._build()
    t_dlg.text_edit.setPlainText("한글 텍스트")
    assert t_dlg._build().text == "한글 텍스트"

    # 스크롤 0은 거부
    s_dlg = ActionEditorDialog(Action(type="scroll", x=1, y=1, scroll_amount=1))
    s_dlg.scroll_spin.setValue(0)
    with pytest.raises(ValueError):
        s_dlg._build()


def test_preview_dialog_scaling_and_summary(qapp):
    from gui.preview_dialog import PreviewDialog
    from core.safety_manager import SafetyManager

    macro = _demo_macro()
    opts = macro.playback.clone()
    issues = SafetyManager().check_macro(macro, current_resolution=(2560, 1440), options=opts)
    dlg = PreviewDialog(macro, opts, current_resolution=(2560, 1440), issues=issues, auto_scale=True)
    assert dlg.scale_checkbox is not None and dlg.scale_checkbox.isChecked() is True
    assert dlg.apply_scaling is True
    assert dlg.scale_table.rowCount() >= 1
    assert dlg.scale_table.item(0, 3).text().startswith("(")
    assert dlg.scale_table.item(0, 3).text() != dlg.scale_table.item(0, 2).text()
    assert dlg.scale_table.columnSpan(0, 1) == 1
    dlg.scale_checkbox.setChecked(False)
    assert dlg.apply_scaling is False
    assert dlg.scale_table.columnSpan(0, 1) == 3
    assert dlg.card_total.value_label.text() == "4개"
    assert dlg.card_repeat.value_label.text() == "3회"
    assert dlg.btn_run.isEnabled() is True
    dlg.close()


def test_preview_dialog_disables_run_when_blocking(qapp):
    from gui.preview_dialog import PreviewDialog

    empty_macro = _demo_macro()
    empty_macro.actions = []
    dlg = PreviewDialog(empty_macro, empty_macro.playback, current_resolution=(1920, 1080), auto_scale=False)
    assert dlg.btn_run.isEnabled() is False
    dlg.close()


def test_settings_dialog_collects_values_and_detects_duplicate_hotkeys(qapp):
    from core.hotkey_manager import find_conflicts
    from gui.settings_dialog import SettingsDialog
    from models.config import AppSettings

    settings = AppSettings()
    dlg = SettingsDialog(settings)
    assert len(dlg.hotkey_edits) == 7
    dlg.radio_light.setChecked(True)
    dlg.hotkey_edits["play"].set_hotkey("ctrl+f8")
    dlg.chk_clicks_only.setChecked(True)
    dlg.spin_move_interval.setValue(120)
    dlg.edit_excluded_keys.setText("capslock, win")
    dlg.spin_default_speed.setValue(1.5)
    dlg.chk_confirm_run.setChecked(False)
    dlg.dir_edit.setText("/tmp/macros")
    assert find_conflicts(dlg._current_hotkey_mapping()) == []
    result = dlg._collect()
    assert result.theme == "light"
    assert result.hotkeys.play == "ctrl+f8"
    assert result.recording.clicks_only is True
    assert result.recording.move_interval_ms == 120
    assert result.recording.excluded_keys == ["capslock", "win"]
    assert result.default_speed == 1.5
    assert result.confirm_before_run is False
    assert result.default_save_dir == "/tmp/macros"
    # 중복 단축키 감지
    dlg.hotkey_edits["play"].set_hotkey("f6")
    assert find_conflicts(dlg._current_hotkey_mapping())
    dlg.close()


def test_help_dialog_contains_sections(qapp):
    from gui.help_dialog import HelpDialog, build_help_html

    html = build_help_html()
    for text in ("빠른 시작", "녹화하기", "실행하기", "타임라인", "자주 묻는 질문", "오류 해결", "F6"):
        assert text in html
    dlg = HelpDialog()
    assert "사용 설명서" in dlg.windowTitle()
    dlg.close()


def test_library_dialog_lists_templates_and_loads(qapp, tmp_path):
    from gui.templates_dialog import MacroLibraryDialog
    from storage.macro_file import MacroLibrary

    lib = MacroLibrary(user_dir=tmp_path / "user", bundled_dir=tmp_path / "none")
    dlg = MacroLibraryDialog(lib, screen_size=(1920, 1080), current_macro=_demo_macro())
    assert dlg.list_widget.count() >= 6
    dlg._load_selected()
    assert dlg.chosen_macro is not None
    assert dlg.chosen_macro.name
    assert len(dlg.chosen_macro.actions) >= 1


def test_main_window_menu_actions_exist(gui):
    texts = []
    for act in gui.menuBar().actions():
        menu = act.menu()
        if menu is not None:
            texts.append(act.text())
            assert len(menu.actions()) >= 1
    for name in ("파일(&F)", "편집(&E)", "보기(&V)", "도구(&T)", "설정(&S)", "도움말(&H)"):
        assert name in texts
