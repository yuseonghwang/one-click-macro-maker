"""메인 화면 상단 도구 모음."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QToolBar, QToolButton, QWidget, QSizePolicy

from core.hotkey_manager import hotkey_display
from . import icons, theme


class MainToolBar(QToolBar):
    """녹화·실행·긴급 중지 버튼을 담은 도구 모음."""

    def __init__(self, parent=None):
        super().__init__("주요 도구", parent)
        self.setObjectName("mainToolBar")
        self.setMovable(False)
        self.setFloatable(False)
        self.setIconSize(QSize(18, 18))
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)

        self.act_record = self._add("record", "녹화 시작", "record", "record",
                                    "마우스와 키보드 동작을 기록하기 시작합니다")
        self.act_record_stop = self._add("stop_record", "녹화 중지", "stop", None,
                                         "현재 녹화를 멈추고 동작 목록을 만듭니다")
        self.addSeparator()
        self.act_play = self._add("play", "실행", "play", "play",
                                  "녹화하거나 불러온 매크로를 실행합니다")
        self.act_pause = self._add("pause", "일시정지", "pause", None,
                                   "실행 중인 매크로를 잠시 멈추거나 다시 시작합니다")
        self.act_stop = self._add("stop", "중지", "stop", "danger",
                                  "실행 중인 매크로를 중지합니다")
        self.act_emergency = self._add("emergency", "긴급 중지", "emergency", "danger",
                                       "무슨 일이 있어도 즉시 실행을 멈춥니다")
        self.addSeparator()
        self.act_privacy = self._add("privacy", "민감정보 보호", "privacy", "privacy",
                                     "녹화 중에 누르면 비밀번호 입력 등이 기록되지 않도록 잠시 멈춥니다")
        self.act_privacy.setCheckable(True)

        spacer = QWidget(self)
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.addWidget(spacer)

        self.act_theme = self._add("theme", "테마", "theme", None,
                                   "다크 테마와 라이트 테마를 바꿉니다")

        self.update_hotkey_hints({})

    def _add(self, key: str, text: str, icon_kind: str, role: str | None, tip: str) -> QAction:
        pal = theme.current_palette()
        color = "#ffffff" if role in ("record", "play") else pal["text"]
        if role == "danger":
            color = pal["danger"]
        if role == "privacy":
            color = pal["text_muted"]
        action = QAction(icons.make_icon(icon_kind, color, 18), text, self)
        action.setToolTip(tip)
        action.setData(key)
        self.addAction(action)
        btn = self.widgetForAction(action)
        if isinstance(btn, QToolButton):
            if role:
                btn.setProperty("role", role)
                btn.style().unpolish(btn)
                btn.style().polish(btn)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
        return action

    def refresh_icons(self) -> None:
        """테마가 바뀌면 아이콘 색을 다시 칠한다."""
        pal = theme.current_palette()
        mapping = {
            self.act_record: ("record", "#ffffff"),
            self.act_record_stop: ("stop", pal["text"]),
            self.act_play: ("play", "#ffffff"),
            self.act_pause: ("pause", pal["text"]),
            self.act_stop: ("stop", pal["danger"]),
            self.act_emergency: ("emergency", pal["danger"]),
            self.act_privacy: ("privacy", pal["text_muted"]),
            self.act_theme: ("theme", pal["text"]),
        }
        for action, (kind, color) in mapping.items():
            action.setIcon(icons.make_icon(kind, color, 18))
        self.update_hotkey_hints(self._hotkeys)

    _hotkeys: dict[str, str] = {}

    def update_hotkey_hints(self, hotkeys: dict[str, str]) -> None:
        """버튼 이름 뒤에 현재 단축키를 표시한다(예: '녹화 시작 (F6)')."""
        self._hotkeys = dict(hotkeys or {})
        pal = theme.current_palette()
        theme_name = "라이트" if pal["name"] == "dark" else "다크"
        self.act_theme.setText(f"{theme_name} 테마")
        self.act_theme.setToolTip("다크 테마와 라이트 테마를 바꿉니다")

        def with_key(title: str, key: str) -> str:
            hk = self._hotkeys.get(key)
            return f"{title} ({hotkey_display(hk)})" if hk else title

        self.act_record.setText(with_key("녹화 시작", "record_start"))
        self.act_record_stop.setText(with_key("녹화 중지", "record_stop"))
        self.act_play.setText(with_key("실행", "play"))
        self.act_pause.setText("다시 시작" if self.act_pause.property("paused") else with_key("일시정지", "pause"))
        self.act_stop.setText(with_key("중지", "stop"))
        self.act_emergency.setText(with_key("긴급 중지", "emergency_stop"))
        self.act_privacy.setText(with_key("민감정보 보호", "privacy_toggle"))
        self.act_privacy.setToolTip(
            f"녹화 중에 누르면 비밀번호 입력 등이 기록되지 않도록 잠시 멈춥니다 ({hotkey_display(self._hotkeys.get('privacy_toggle', '')) or '단축키 없음'})"
        )

    def set_paused(self, paused: bool) -> None:
        """일시정지 상태일 때 버튼 이름을 '다시 시작'으로."""
        self.act_pause.setProperty("paused", bool(paused))
        icon_kind = "play" if paused else "pause"
        self.act_pause.setIcon(icons.make_icon(icon_kind, theme.current_palette()["text"], 18))
        self.update_hotkey_hints(self._hotkeys)
