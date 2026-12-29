"""테마(다크/라이트)와 공통 스타일시트."""
from __future__ import annotations

from string import Template
from pathlib import Path

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

DARK = {
    "name": "dark",
    "bg": "#17191d",
    "bg_alt": "#1c1f24",
    "surface": "#22252b",
    "surface2": "#2a2e36",
    "surface3": "#333844",
    "border": "#3a3f4a",
    "border_strong": "#4a505e",
    "text": "#e9ecf1",
    "text_muted": "#98a1b0",
    "text_disabled": "#5f6775",
    "accent": "#4c8dff",
    "accent_hover": "#6a9fff",
    "accent_pressed": "#3b78e0",
    "accent_text": "#ffffff",
    "accent_soft": "#243a5e",
    "danger": "#e5484d",
    "danger_hover": "#f26065",
    "danger_soft": "#4a2226",
    "success": "#3fb950",
    "success_soft": "#1f3a27",
    "warning": "#e3a008",
    "warning_soft": "#453612",
    "selection": "#2f4a78",
    "selection_text": "#ffffff",
    "timeline_bg": "#1b1e23",
    "grid": "#30343d",
}

LIGHT = {
    "name": "light",
    "bg": "#eef1f5",
    "bg_alt": "#e6eaf0",
    "surface": "#ffffff",
    "surface2": "#f4f6f9",
    "surface3": "#e9edf3",
    "border": "#d5dbe4",
    "border_strong": "#b9c2cf",
    "text": "#1d2430",
    "text_muted": "#5f6b7d",
    "text_disabled": "#9aa4b2",
    "accent": "#2563eb",
    "accent_hover": "#3b74f0",
    "accent_pressed": "#1d4fd0",
    "accent_text": "#ffffff",
    "accent_soft": "#dbe7ff",
    "danger": "#d92d35",
    "danger_hover": "#e84a52",
    "danger_soft": "#fde4e5",
    "success": "#1a7f37",
    "success_soft": "#dcf3e2",
    "warning": "#b26a00",
    "warning_soft": "#fff1cc",
    "selection": "#cfe0ff",
    "selection_text": "#0f1e3d",
    "timeline_bg": "#f7f9fc",
    "grid": "#dde3ec",
}

PALETTES = {"dark": DARK, "light": LIGHT}

#: 한글 폰트 우선순위(Windows → Linux/macOS)
FONT_CANDIDATES = (
    "Malgun Gothic",
    "맑은 고딕",
    "NanumGothic",
    "Noto Sans CJK KR",
    "Noto Sans KR",
    "Apple SD Gothic Neo",
    "Noto Sans",
)

_CURRENT = {"theme": "dark", "palette": DARK, "family": "Malgun Gothic"}


def palette_for(theme: str) -> dict:
    return PALETTES.get((theme or "dark").lower(), DARK)


def current_palette() -> dict:
    return _CURRENT["palette"]


def current_theme() -> str:
    return _CURRENT["theme"]


def korean_font_family() -> str:
    """설치된 한글 폰트 중 가장 알맞은 것을 고른다."""
    try:
        families = set(QFontDatabase.families())
        for name in FONT_CANDIDATES:
            if name in families:
                return name
    except Exception:
        pass
    return "Malgun Gothic"


_FONT_STACK = '"Malgun Gothic", "맑은 고딕", "NanumGothic", "Noto Sans CJK KR", "Noto Sans KR", "Apple SD Gothic Neo", sans-serif'


_QSS = Template(
    """
* { font-family: $font_stack; }
QWidget { background-color: transparent; color: $text; font-size: 13px; }
QMainWindow, QDialog { background-color: $bg; }
QWidget#centralRoot { background-color: $bg; }

/* ---- 메뉴 ---- */
QMenuBar { background-color: $bg_alt; color: $text; border-bottom: 1px solid $border; padding: 2px 6px; }
QMenuBar::item { padding: 5px 10px; background: transparent; border-radius: 4px; }
QMenuBar::item:selected { background-color: $surface3; }
QMenuBar::item:pressed { background-color: $surface3; }
QMenu { background-color: $surface; border: 1px solid $border; padding: 5px; }
QMenu::item { padding: 6px 26px 6px 12px; border-radius: 4px; color: $text; }
QMenu::item:selected { background-color: $selection; color: $selection_text; }
QMenu::item:disabled { color: $text_disabled; }
QMenu::separator { height: 1px; background: $border; margin: 4px 8px; }

/* ---- 툴바 ---- */
QToolBar { background-color: $bg_alt; border: none; border-bottom: 1px solid $border; spacing: 6px; padding: 6px 10px; }
QToolBar QToolButton { background-color: $surface2; color: $text; border: 1px solid $border; border-radius: 6px; padding: 6px 12px; font-weight: 600; }
QToolBar QToolButton:hover { background-color: $surface3; border-color: $border_strong; }
QToolBar QToolButton:pressed { background-color: $surface3; }
QToolBar QToolButton:disabled { color: $text_disabled; background-color: $surface; border-color: $border; }
QToolBar QToolButton[role="record"] { background-color: $danger; color: #ffffff; border-color: $danger; }
QToolBar QToolButton[role="record"]:hover { background-color: $danger_hover; }
QToolBar QToolButton[role="record"]:disabled, QToolBar QToolButton[role="danger"]:disabled,
QToolBar QToolButton[role="play"]:disabled, QToolBar QToolButton[role="record"]:checked { background-color: $surface; color: $text_disabled; border-color: $border; }
QToolBar QToolButton[role="play"] { background-color: $accent; color: #ffffff; border-color: $accent; }
QToolBar QToolButton[role="play"]:hover { background-color: $accent_hover; }
QToolBar QToolButton[role="danger"] { background-color: $danger_soft; color: $danger; border-color: $danger; }
QToolBar QToolButton[role="danger"]:hover { background-color: $danger; color: #ffffff; }
QToolBar QToolButton[role="privacy"] { background-color: $surface2; color: $text_muted; }
QToolBar QToolButton[role="privacy"]:checked { background-color: $warning_soft; color: $warning; border-color: $warning; }
QToolBar::separator { width: 1px; background: $border; margin: 4px 6px; }

/* ---- 버튼 ---- */
QPushButton { background-color: $surface2; color: $text; border: 1px solid $border; border-radius: 6px; padding: 6px 14px; min-height: 18px; }
QPushButton:hover { background-color: $surface3; border-color: $border_strong; }
QPushButton:pressed { background-color: $surface3; }
QPushButton:disabled { color: $text_disabled; background-color: $surface; border-color: $border; }
QPushButton[role="primary"] { background-color: $accent; color: $accent_text; border-color: $accent; font-weight: 700; }
QPushButton[role="primary"]:hover { background-color: $accent_hover; }
QPushButton[role="primary"]:pressed { background-color: $accent_pressed; }
QPushButton[role="danger"] { background-color: $danger_soft; color: $danger; border-color: $danger; font-weight: 600; }
QPushButton[role="danger"]:hover { background-color: $danger; color: #ffffff; }
QPushButton[role="ghost"] { background-color: transparent; border-color: transparent; color: $text_muted; }
QPushButton[role="ghost"]:hover { background-color: $surface2; color: $text; }
QPushButton[role="link"] { background: transparent; border: none; color: $accent; padding: 2px 4px; text-align: left; }
QPushButton[role="link"]:hover { text-decoration: underline; }
QPushButton:checked { background-color: $accent_soft; border-color: $accent; color: $text; }

/* ---- 입력 ---- */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTextEdit, QPlainTextEdit, QTextBrowser {
    background-color: $surface; color: $text; border: 1px solid $border; border-radius: 5px; padding: 4px 7px;
    selection-background-color: $accent; selection-color: $accent_text;
}
QLineEdit { min-height: 18px; }
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus { border-color: $accent; }
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled { color: $text_disabled; background-color: $surface2; }
QComboBox QAbstractItemView { background-color: $surface; color: $text; border: 1px solid $border; selection-background-color: $selection; selection-color: $selection_text; outline: none; }
QSpinBox, QDoubleSpinBox { padding-right: 22px; }
QSpinBox::up-button, QDoubleSpinBox::up-button { subcontrol-origin: border; subcontrol-position: top right; width: 18px; border-left: 1px solid $border; background-color: $surface2; border-top-right-radius: 5px; }
QSpinBox::down-button, QDoubleSpinBox::down-button { subcontrol-origin: border; subcontrol-position: bottom right; width: 18px; border-left: 1px solid $border; background-color: $surface2; border-bottom-right-radius: 5px; }
QSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover { background-color: $surface3; }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { image: url($asset_dir/spin_up_$theme_name.png); width: 9px; height: 9px; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { image: url($asset_dir/spin_down_$theme_name.png); width: 9px; height: 9px; }
QSpinBox::up-arrow:disabled, QSpinBox::down-arrow:disabled, QDoubleSpinBox::up-arrow:disabled, QDoubleSpinBox::down-arrow:disabled { image: none; }

/* ---- 체크박스 / 라디오 ---- */
QCheckBox, QRadioButton { spacing: 7px; color: $text; }
QCheckBox:disabled, QRadioButton:disabled { color: $text_disabled; }
QCheckBox::indicator, QRadioButton::indicator { width: 16px; height: 16px; }
QCheckBox::indicator { border: 1px solid $border_strong; border-radius: 4px; background-color: $surface; }
QCheckBox::indicator:checked { background-color: $accent; border-color: $accent; image: url($asset_dir/check.png); }
QCheckBox::indicator:disabled { background-color: $surface2; border-color: $border; }
QRadioButton::indicator { border: 1px solid $border_strong; border-radius: 9px; background-color: $surface; }
QRadioButton::indicator:checked { background-color: $accent; border: 1px solid $accent; image: url($asset_dir/radio_dot.png); }

/* ---- 그룹 박스 ---- */
QGroupBox { background-color: $surface; border: 1px solid $border; border-radius: 8px; margin-top: 14px; padding: 12px 10px 10px 10px; font-weight: 700; }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left; left: 10px; top: 2px; padding: 0 4px; color: $text_muted; font-size: 12px; background-color: transparent; }

/* ---- 표 ---- */
QTableWidget, QTableView {
    background-color: $surface; alternate-background-color: $surface2; gridline-color: $border; border: 1px solid $border;
    border-radius: 6px; selection-background-color: $selection; selection-color: $selection_text; outline: none;
}
QTableWidget::item, QTableView::item { padding: 4px 6px; border: none; }
QHeaderView::section { background-color: $surface3; color: $text_muted; padding: 6px 8px; border: none; border-right: 1px solid $border; border-bottom: 1px solid $border; font-weight: 700; font-size: 12px; }
QTableCornerButton::section { background-color: $surface3; border: none; }

/* ---- 탭 ---- */
QTabWidget::pane { border: 1px solid $border; border-radius: 6px; background-color: $surface; top: -1px; }
QTabBar::tab { background-color: $bg_alt; color: $text_muted; border: 1px solid $border; border-bottom: none; padding: 8px 16px; border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 3px; }
QTabBar::tab:selected { background-color: $surface; color: $text; font-weight: 700; }
QTabBar::tab:hover:!selected { color: $text; }

/* ---- 스크롤바 ---- */
QScrollBar:vertical { background: transparent; width: 12px; margin: 2px; }
QScrollBar::handle:vertical { background: $border_strong; border-radius: 4px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: $text_muted; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 2px; }
QScrollBar::handle:horizontal { background: $border_strong; border-radius: 4px; min-width: 28px; }
QScrollBar::handle:horizontal:hover { background: $text_muted; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

/* ---- 상태 표시줄 ---- */
QStatusBar { background-color: $bg_alt; color: $text_muted; border-top: 1px solid $border; }
QStatusBar QLabel { color: $text_muted; }
QStatusBar::item { border: none; }
QProgressBar { background-color: $surface3; border: none; border-radius: 4px; text-align: center; color: $text; font-size: 11px; min-height: 14px; max-height: 14px; }
QProgressBar::chunk { background-color: $accent; border-radius: 4px; }

/* ---- 기타 ---- */
QSplitter::handle { background-color: $border; }
QSplitter::handle:horizontal { width: 1px; }
QSplitter::handle:vertical { height: 1px; }
QToolTip { background-color: $surface3; color: $text; border: 1px solid $border_strong; padding: 4px 6px; }
QLabel[muted="true"] { color: $text_muted; }
QLabel[role="title"] { font-size: 15px; font-weight: 700; color: $text; }
QLabel[role="section"] { font-size: 12px; font-weight: 700; color: $text_muted; }
QLabel[role="value"] { font-size: 16px; font-weight: 700; color: $text; }
QLabel[role="pill"] { background-color: $surface3; color: $text; border-radius: 9px; padding: 3px 10px; font-weight: 600; }
QLabel[role="pill-running"] { background-color: $accent_soft; color: $accent; border-radius: 9px; padding: 3px 10px; font-weight: 700; }
QLabel[role="pill-recording"] { background-color: $danger_soft; color: $danger; border-radius: 9px; padding: 3px 10px; font-weight: 700; }
QLabel[role="pill-paused"] { background-color: $warning_soft; color: $warning; border-radius: 9px; padding: 3px 10px; font-weight: 700; }
QLabel[role="pill-success"] { background-color: $success_soft; color: $success; border-radius: 9px; padding: 3px 10px; font-weight: 700; }
QFrame[role="panel"] { background-color: $surface; border: 1px solid $border; border-radius: 8px; }
QFrame[role="banner-warn"] { background-color: $warning_soft; border: 1px solid $warning; border-radius: 6px; }
QFrame[role="banner-error"] { background-color: $danger_soft; border: 1px solid $danger; border-radius: 6px; }
QFrame[role="banner-info"] { background-color: $accent_soft; border: 1px solid $accent; border-radius: 6px; }
QFrame[role="card"] { background-color: $surface2; border: 1px solid $border; border-radius: 8px; }
QFrame[role="stat-card"] { background-color: $surface2; border: 1px solid $border; border-radius: 8px; }
QWidget[role="sidebar"] { background-color: $surface; border-left: 1px solid $border; }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QDialogButtonBox QPushButton { min-width: 76px; }
"""
)


def build_stylesheet(palette: dict) -> str:
    asset_dir = str((Path(__file__).resolve().parent.parent / "assets" / "styles").as_posix())
    return _QSS.safe_substitute(
        font_stack=_FONT_STACK, asset_dir=asset_dir, theme_name=palette.get("name", "dark"), **palette
    )


def build_qpalette(palette: dict) -> QPalette:
    p = QPalette()
    from PySide6.QtGui import QPalette as QP

    def c(hex_color: str) -> QColor:
        return QColor(hex_color)

    p.setColor(QP.ColorRole.Window, c(palette["bg"]))
    p.setColor(QP.ColorRole.WindowText, c(palette["text"]))
    p.setColor(QP.ColorRole.Base, c(palette["surface"]))
    p.setColor(QP.ColorRole.AlternateBase, c(palette["surface2"]))
    p.setColor(QP.ColorRole.ToolTipBase, c(palette["surface3"]))
    p.setColor(QP.ColorRole.ToolTipText, c(palette["text"]))
    p.setColor(QP.ColorRole.Text, c(palette["text"]))
    p.setColor(QP.ColorRole.Button, c(palette["surface2"]))
    p.setColor(QP.ColorRole.ButtonText, c(palette["text"]))
    p.setColor(QP.ColorRole.BrightText, c(palette["danger"]))
    p.setColor(QP.ColorRole.Highlight, c(palette["accent"]))
    p.setColor(QP.ColorRole.HighlightedText, c(palette["accent_text"]))
    p.setColor(QP.ColorRole.Link, c(palette["accent"]))
    try:
        p.setColor(QP.ColorRole.PlaceholderText, c(palette["text_muted"]))
    except Exception:
        pass
    for role in (QP.ColorRole.WindowText, QP.ColorRole.Text, QP.ColorRole.ButtonText):
        p.setColor(QP.ColorGroup.Disabled, role, c(palette["text_disabled"]))
    return p


def apply_theme(app: QApplication | None, theme: str) -> dict:
    """앱 전체에 테마를 적용하고 팔레트를 돌려준다."""
    theme = (theme or "dark").lower()
    if theme not in PALETTES:
        theme = "dark"
    pal = palette_for(theme)
    family = korean_font_family()
    _CURRENT.update(theme=theme, palette=pal, family=family)
    if app is not None:
        try:
            app.setStyle("Fusion")
        except Exception:
            pass
        app.setPalette(build_qpalette(pal))
        app.setStyleSheet(build_stylesheet(pal))
        font = QFont(family)
        font.setPointSize(10)
        app.setFont(font)
    return pal
