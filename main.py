#!/usr/bin/env python3
"""원클릭 매크로 메이커(One-Click Macro Maker) 실행 진입점.

사용법:
    python main.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main(argv: list[str] | None = None) -> int:
    from PySide6.QtWidgets import QApplication

    from gui import icons, theme
    from gui.main_window import MainWindow
    from models.config import APP_NAME, APP_NAME_EN, APP_VERSION
    from storage.paths import ensure_app_dirs
    from storage.settings import SettingsStore

    try:
        ensure_app_dirs()
    except OSError:
        pass

    app = QApplication(list(sys.argv if argv is None else argv))
    app.setApplicationName(APP_NAME_EN)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName("OneClickMacroMaker")
    app.setApplicationVersion(APP_VERSION)

    store = SettingsStore()
    settings = store.load()
    theme.apply_theme(app, settings.theme)
    app.setWindowIcon(icons.app_icon())

    window = MainWindow(settings_store=store, settings=settings)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
