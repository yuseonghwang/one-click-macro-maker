"""앱 데이터 경로 관리.

Windows: %APPDATA%\\OneClickMacroMaker
Linux/macOS: ~/.config/oneclick-macro-maker

환경변수 OCM_DATA_DIR 으로 경로를 바꿀 수 있다(테스트·이식용).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR_NAME = "OneClickMacroMaker"


def bundled_data_dir() -> Path:
    """프로그램에 함께 들어 있는 data 폴더."""
    return Path(__file__).resolve().parent.parent / "data"


def app_data_dir() -> Path:
    env = os.environ.get("OCM_DATA_DIR")
    if env:
        return Path(env).expanduser()
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / APP_DIR_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DIR_NAME
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "oneclick-macro-maker"


def user_macros_dir() -> Path:
    return app_data_dir() / "macros"


def settings_path() -> Path:
    return app_data_dir() / "settings.json"


def ensure_app_dirs() -> None:
    """데이터 폴더가 없으면 만든다."""
    app_data_dir().mkdir(parents=True, exist_ok=True)
    user_macros_dir().mkdir(parents=True, exist_ok=True)


def default_settings_dict() -> dict:
    """data/settings.json 이 있으면 읽고, 없으면 빈 dict."""
    path = bundled_data_dir() / "settings.json"
    try:
        import json

        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}
