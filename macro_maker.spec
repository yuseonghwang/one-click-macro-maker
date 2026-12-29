# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec — 원클릭 매크로 메이커(Windows 단일 실행 파일)
# 빌드:  python -m PyInstaller --noconfirm --clean macro_maker.spec
# 결과:  dist/OneClickMacroMaker.exe
#
# - data/settings.json, data/macros(기본 예제), assets(아이콘·스타일 이미지)를 함께 묶는다.
# - 실행 파일 이름에는 한글을 쓰지 않아 호환성 문제를 피한다(창 제목과 메뉴는 한글).

from pathlib import Path

spec_dir = Path(SPECPATH).resolve()
icon_file = spec_dir / "assets" / "icon.ico"

datas = [
    (str(spec_dir / "data" / "settings.json"), "data"),
    (str(spec_dir / "data" / "macros"), "data/macros"),
    (str(spec_dir / "assets"), "assets"),
]

hiddenimports = [
    # pynput은 Windows 백엔드를 지연 import 하므로 명시한다
    "pynput.keyboard._win32",
    "pynput.mouse._win32",
    "pyautogui",
    "pyscreeze",
    "pytweening",
    "pymsgbox",
    "mouseinfo",
]

a = Analysis(
    [str(spec_dir / "main.py")],
    pathex=[str(spec_dir)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "matplotlib", "numpy", "pandas", "scipy", "tkinter", "IPython", "jupyter",
        "PyQt5", "PyQt6", "PySide6.QtWebEngineCore", "PySide6.QtQml",
        "PySide6.QtQuick", "PySide6.Qt3DCore", "PySide6.QtMultimedia",
        "PySide6.QtPdf", "PySide6.QtSql", "PySide6.QtCharts", "PySide6.QtNetwork",
        "PySide6.QtOpenGLWidgets",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="OneClickMacroMaker",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    icon=str(icon_file) if icon_file.exists() else None,
)
