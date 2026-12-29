#!/usr/bin/env python3
"""오프스크린(QT_QPA_PLATFORM=offscreen)에서 주요 화면을 렌더링해 PNG로 저장한다.

사용 예(Linux 헤드리스):
    QT_QPA_PLATFORM=offscreen python scripts/render_previews.py
출력: 프로젝트 루트의 preview_*.png
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_TMP_DATA = tempfile.mkdtemp(prefix="ocm_preview_data_")
os.environ["OCM_DATA_DIR"] = _TMP_DATA

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from core import action_manager as am  # noqa: E402
from core.templates import build_template  # noqa: E402
from gui import theme  # noqa: E402
from gui.editor_dialog import ActionEditorDialog  # noqa: E402
from gui.help_dialog import HelpDialog  # noqa: E402
from gui.main_window import MainWindow  # noqa: E402
from gui.preview_dialog import PreviewDialog  # noqa: E402
from gui.settings_dialog import SettingsDialog, TAB_HOTKEYS, TAB_RECORDING  # noqa: E402
from gui.templates_dialog import MacroLibraryDialog  # noqa: E402
from models.action import Action, ActionType  # noqa: E402
from models.config import AppSettings  # noqa: E402
from models.macro import Macro, PlaybackOptions, RepeatMode  # noqa: E402
from core.safety_manager import SafetyManager  # noqa: E402
from storage.macro_file import MacroLibrary  # noqa: E402
from storage.settings import SettingsStore  # noqa: E402


def _act(atype, delay=0, **kw) -> Action:
    return Action(type=atype.value, delay_ms=delay, **kw)


def build_demo_macro() -> Macro:
    """타임라인 확인용 샘플 매크로(약 8~9초, 36개 동작)."""
    A = ActionType
    actions = [
        _act(A.WAIT, 400),
        _act(A.MOVE, 260, x=640, y=380),
        _act(A.CLICK, 180, x=640, y=380, button="left"),
        _act(A.KEY_TYPE, 420, text="안녕하세요. 12월 정산서입니다."),
        _act(A.KEY_PRESS, 200, key="enter"),
        _act(A.KEY_PRESS, 350, key="s", modifiers=["ctrl"]),
        _act(A.WAIT, 900),
        _act(A.MOVE, 200, x=980, y=510),
        _act(A.CLICK, 150, x=980, y=510, button="left"),
        _act(A.DOUBLE_CLICK, 170, x=980, y=510, button="left"),
        _act(A.SCROLL, 420, x=980, y=510, scroll_amount=-5),
        _act(A.MOVE, 320, x=1120, y=640),
        _act(A.CLICK, 260, x=1120, y=640, button="right"),
        _act(A.KEY_PRESS, 240, key="down"),
        _act(A.KEY_PRESS, 130, key="down"),
        _act(A.KEY_PRESS, 140, key="enter"),
        _act(A.KEY_TYPE, 380, text="홍길동"),
        _act(A.KEY_PRESS, 180, key="tab"),
        _act(A.KEY_TYPE, 320, text="영업팀"),
        _act(A.KEY_PRESS, 180, key="tab"),
        _act(A.KEY_TYPE, 300, text="2026-12-29"),
        _act(A.KEY_PRESS, 220, key="enter"),
        _act(A.MOVE, 380, x=760, y=520),
        _act(A.CLICK, 150, x=760, y=520, button="left"),
        _act(A.KEY_DOWN, 300, key="ctrl"),
        _act(A.KEY_DOWN, 0, key="c", modifiers=["ctrl"]),
        _act(A.KEY_UP, 60, key="c"),
        _act(A.KEY_UP, 140, key="ctrl"),
        _act(A.WAIT, 500),
        _act(A.MOVE, 300, x=1240, y=300),
        _act(A.CLICK, 150, x=1240, y=300, button="left"),
        _act(A.MOUSE_DOWN, 210, x=1240, y=300, button="left"),
        _act(A.MOUSE_UP, 480, x=1240, y=300, button="left"),
        _act(A.KEY_TYPE, 260, text="완료했습니다."),
        _act(A.KEY_PRESS, 180, key="enter"),
    ]
    am.recompute_timeline(actions)
    macro = Macro(
        name="사내 문서 정리 자동화",
        description="정산서 양식을 열어 이름·부서·날짜를 입력하고 저장하는 반복 작업 예시입니다.",
        screen_width=1920,
        screen_height=1080,
        actions=actions,
        playback=PlaybackOptions(
            repeat_mode=RepeatMode.COUNT.value,
            repeat_count=3,
            repeat_interval_ms=1000,
            speed=1.0,
        ),
        recording_options={},
    )
    return macro


def grab(widget, path: Path, size=None, delay_events: int = 4) -> None:
    if size is not None:
        widget.resize(*size)
    widget.show()
    for _ in range(delay_events):
        app.processEvents()
    pix = widget.grab()
    pix.save(str(path), "PNG")
    print("saved", path.name, pix.width(), "x", pix.height())


def main() -> int:
    out = ROOT
    store = SettingsStore(Path(_TMP_DATA) / "settings.json")
    settings = AppSettings()
    settings.theme = "dark"
    theme.apply_theme(app, settings.theme)

    demo = build_demo_macro()

    # ---------------------------------------------------------- 메인(다크)
    win = MainWindow(
        settings_store=store,
        settings=settings,
        current_resolution=(1920, 1080),
        start_hotkeys=False,
    )
    win.resize(1440, 900)
    win.show()
    for _ in range(3):
        app.processEvents()
    win._set_macro_object(demo, path="/home/user/매크로/사내_문서_정리.ocmacro", dirty=False)
    for _ in range(3):
        app.processEvents()
    win.timeline_panel.fit()
    win.action_table.select_indices([8])
    app.processEvents()
    grab(win, out / "preview_main.png")
    win.close()
    app.processEvents()

    # ---------------------------------------------------------- 메인(라이트)
    settings_light = settings.clone()
    settings_light.theme = "light"
    theme.apply_theme(app, settings_light.theme)
    win_l = MainWindow(
        settings_store=store,
        settings=settings_light,
        current_resolution=(1920, 1080),
        start_hotkeys=False,
    )
    win_l.resize(1440, 900)
    win_l.show()
    for _ in range(3):
        app.processEvents()
    win_l._set_macro_object(demo, path="/home/user/매크로/사내_문서_정리.ocmacro", dirty=False)
    for _ in range(3):
        app.processEvents()
    win_l.timeline_panel.fit()
    win_l.action_table.select_indices([12])
    app.processEvents()
    grab(win_l, out / "preview_main_light.png")
    win_l.close()
    app.processEvents()

    # ---------------------------------------------------------- 타임라인 중심(다크)
    theme.apply_theme(app, "dark")
    win_t = MainWindow(
        settings_store=store,
        settings=settings,
        current_resolution=(1920, 1080),
        start_hotkeys=False,
    )
    win_t.resize(1440, 900)
    win_t.show()
    for _ in range(3):
        app.processEvents()
    win_t._set_macro_object(demo, path=None, dirty=False)
    for _ in range(3):
        app.processEvents()
    win_t.center_splitter.setSizes([250, 430])
    app.processEvents()
    tw = win_t.timeline_panel.widget
    tw.fit()
    app.processEvents()
    # 확대해서 블록 안 글자가 보이도록
    tw.set_zoom(tw.zoom() * 1.6)
    win_t.action_table.select_indices([3, 4, 5])
    app.processEvents()
    grab(win_t, out / "preview_timeline.png")
    win_t.close()
    app.processEvents()

    # ---------------------------------------------------------- 동작 편집 대화상자
    editor_src = demo.actions[8]  # 왼쪽 클릭
    dlg_editor = ActionEditorDialog(editor_src, parent=None)
    grab(dlg_editor, out / "preview_editor.png", size=(500, 440))
    dlg_editor.close()

    key_demo = Action(type=ActionType.KEY_PRESS.value, key="s", modifiers=["ctrl"], delay_ms=350)
    dlg_key = ActionEditorDialog(key_demo, parent=None)
    grab(dlg_key, out / "preview_editor_key.png", size=(500, 440))
    dlg_key.close()

    # ---------------------------------------------------------- 실행 전 미리보기(해상도 차이)
    cur_res = (2560, 1440)
    opts = demo.playback.clone()
    safety = SafetyManager()
    issues = safety.check_macro(demo, current_resolution=cur_res, options=opts)
    dlg_prev = PreviewDialog(demo, opts, current_resolution=cur_res, issues=issues, auto_scale=True, parent=None)
    grab(dlg_prev, out / "preview_run_preview.png", size=(800, 760))
    dlg_prev.close()

    # 경고가 있는 미리보기(화면 밖 좌표 + 무한 반복)
    demo_warn = demo.clone()
    demo_warn.actions[-1] = Action(type=ActionType.CLICK.value, delay_ms=200, x=2500, y=1300, button="left")
    am.recompute_timeline(demo_warn.actions)
    demo_warn.playback.repeat_mode = RepeatMode.INFINITE.value
    issues_w = safety.check_macro(demo_warn, current_resolution=(1920, 1080), options=demo_warn.playback)
    dlg_warn = PreviewDialog(demo_warn, demo_warn.playback, current_resolution=(1920, 1080), issues=issues_w,
                             auto_scale=False, parent=None)
    grab(dlg_warn, out / "preview_run_warning.png", size=(800, 760))
    dlg_warn.close()

    # ---------------------------------------------------------- 설정 대화상자
    dlg_set = SettingsDialog(settings, None, initial_tab=TAB_HOTKEYS)
    grab(dlg_set, out / "preview_settings.png", size=(620, 700))
    dlg_set.close()

    dlg_set2 = SettingsDialog(settings, None, initial_tab=TAB_RECORDING)
    grab(dlg_set2, out / "preview_settings_recording.png", size=(620, 700))
    dlg_set2.close()

    # ---------------------------------------------------------- 도움말
    dlg_help = HelpDialog(settings.hotkeys.mapping(), None)
    grab(dlg_help, out / "preview_help.png", size=(780, 700))
    dlg_help.close()

    # ---------------------------------------------------------- 매크로 라이브러리
    lib = MacroLibrary(user_dir=Path(_TMP_DATA) / "macros", bundled_dir=ROOT / "data" / "macros")
    dlg_lib = MacroLibraryDialog(lib, screen_size=(1920, 1080), current_macro=demo, parent=None)
    grab(dlg_lib, out / "preview_library.png", size=(880, 620))
    dlg_lib.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
