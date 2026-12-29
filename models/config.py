"""사용자 설정 데이터 모델(녹화 옵션·단축키·앱 설정)."""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Any

APP_NAME = "원클릭 매크로 메이커"
APP_NAME_EN = "One-Click Macro Maker"
APP_VERSION = "1.0.0"

#: 녹화 옵션 중 외부 파일에 저장해도 되는 항목 이름
RECORDING_OPTION_KEYS = (
    "record_mouse_move",
    "move_interval_ms",
    "min_move_distance_px",
    "clicks_only",
    "record_keyboard",
    "record_key_release",
    "merge_typed_text",
    "excluded_keys",
    "sensitive_pause_enabled",
    "max_recorded_delay_ms",
)

#: 단축키 항목 이름 → 한국어 설명
HOTKEY_ACTION_LABELS = {
    "record_start": "녹화 시작",
    "record_stop": "녹화 중지",
    "play": "매크로 실행",
    "pause": "일시정지 / 다시 시작",
    "stop": "실행 중지",
    "emergency_stop": "긴급 중지",
    "privacy_toggle": "민감정보 보호 (녹화 일시 중지)",
}

#: 단축키 기본값
DEFAULT_HOTKEYS = {
    "record_start": "f6",
    "record_stop": "f7",
    "play": "f8",
    "pause": "f9",
    "stop": "f10",
    "emergency_stop": "esc",
    "privacy_toggle": "f12",
}

#: 단축키 항목 순서
HOTKEY_ORDER = [
    "record_start",
    "record_stop",
    "play",
    "pause",
    "stop",
    "emergency_stop",
    "privacy_toggle",
]


@dataclass
class RecordingOptions:
    """녹화 세부 설정."""

    record_mouse_move: bool = True          # 마우스 이동 기록
    move_interval_ms: int = 50              # 마우스 이동 최소 기록 간격(ms)
    min_move_distance_px: int = 5           # 이보다 짧은 이동은 기록하지 않음(px)
    clicks_only: bool = False               # 클릭 동작만 기록하는 간소화 모드
    record_keyboard: bool = True            # 키보드 기록
    record_key_release: bool = True         # 키를 떼는 동작까지 기록(끄면 키 한 번 누르기로 기록)
    merge_typed_text: bool = True           # 연속으로 친 문자를 하나의 텍스트 입력으로 묶기
    excluded_keys: list[str] = field(default_factory=list)  # 녹화에서 제외할 키
    sensitive_pause_enabled: bool = True    # 민감정보 보호(녹화 일시 중지) 토글 사용
    max_recorded_delay_ms: int = 600_000    # 녹화 중 기록하는 최대 대기시간(10분)

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_mouse_move": bool(self.record_mouse_move),
            "move_interval_ms": int(self.move_interval_ms),
            "min_move_distance_px": int(self.min_move_distance_px),
            "clicks_only": bool(self.clicks_only),
            "record_keyboard": bool(self.record_keyboard),
            "record_key_release": bool(self.record_key_release),
            "merge_typed_text": bool(self.merge_typed_text),
            "excluded_keys": [str(k) for k in self.excluded_keys],
            "sensitive_pause_enabled": bool(self.sensitive_pause_enabled),
            "max_recorded_delay_ms": int(self.max_recorded_delay_ms),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "RecordingOptions":
        data = data or {}
        opts = cls()
        opts.record_mouse_move = _as_bool(data.get("record_mouse_move"), opts.record_mouse_move)
        opts.move_interval_ms = _as_int(data.get("move_interval_ms"), opts.move_interval_ms, 0, 5000)
        opts.min_move_distance_px = _as_int(data.get("min_move_distance_px"), opts.min_move_distance_px, 0, 500)
        opts.clicks_only = _as_bool(data.get("clicks_only"), opts.clicks_only)
        opts.record_keyboard = _as_bool(data.get("record_keyboard"), opts.record_keyboard)
        opts.record_key_release = _as_bool(data.get("record_key_release"), opts.record_key_release)
        opts.merge_typed_text = _as_bool(data.get("merge_typed_text"), opts.merge_typed_text)
        raw_excluded = data.get("excluded_keys", opts.excluded_keys)
        if isinstance(raw_excluded, list):
            opts.excluded_keys = [str(k).strip().lower() for k in raw_excluded if str(k).strip()][:50]
        opts.sensitive_pause_enabled = _as_bool(data.get("sensitive_pause_enabled"), opts.sensitive_pause_enabled)
        opts.max_recorded_delay_ms = _as_int(
            data.get("max_recorded_delay_ms"), opts.max_recorded_delay_ms, 1000, 3_600_000
        )
        return opts

    def clone(self) -> "RecordingOptions":
        return RecordingOptions.from_dict(self.to_dict())


@dataclass
class HotkeySettings:
    """전역 단축키 설정. 값은 'f6', 'esc', 'ctrl+f8' 같은 문자열."""

    enabled: bool = True
    record_start: str = DEFAULT_HOTKEYS["record_start"]
    record_stop: str = DEFAULT_HOTKEYS["record_stop"]
    play: str = DEFAULT_HOTKEYS["play"]
    pause: str = DEFAULT_HOTKEYS["pause"]
    stop: str = DEFAULT_HOTKEYS["stop"]
    emergency_stop: str = DEFAULT_HOTKEYS["emergency_stop"]
    privacy_toggle: str = DEFAULT_HOTKEYS["privacy_toggle"]

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"enabled": bool(self.enabled)}
        for key in HOTKEY_ORDER:
            data[key] = str(getattr(self, key))
        return data

    def mapping(self) -> dict[str, str]:
        return {key: str(getattr(self, key)) for key in HOTKEY_ORDER}

    def set_from_mapping(self, mapping: dict[str, str]) -> None:
        for key in HOTKEY_ORDER:
            if key in mapping:
                setattr(self, key, str(mapping[key]))

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "HotkeySettings":
        data = data or {}
        hk = cls()
        hk.enabled = _as_bool(data.get("enabled"), True)
        for key in HOTKEY_ORDER:
            value = data.get(key)
            if isinstance(value, str) and value.strip():
                setattr(hk, key, value.strip().lower())
        return hk

    def clone(self) -> "HotkeySettings":
        return HotkeySettings.from_dict(self.to_dict())


@dataclass
class AppSettings:
    """프로그램 전체 설정."""

    theme: str = "dark"                     # "dark" | "light"
    hotkeys: HotkeySettings = field(default_factory=HotkeySettings)
    default_save_dir: str = ""              # 빈 값이면 사용자 데이터 폴더의 macros 사용
    recording: RecordingOptions = field(default_factory=RecordingOptions)
    default_speed: float = 1.0              # 새 매크로의 기본 실행 속도
    confirm_before_run: bool = True         # 실행 전 미리보기 확인 창 표시
    auto_fit_resolution: bool = True        # 해상도가 다르면 좌표 비율 자동 보정
    warn_resolution_change: bool = True     # 해상도 차이 경고
    check_coordinates: bool = True          # 실행 전 비정상 좌표 검사
    show_timeline: bool = True              # 메인 화면에 타임라인 표시
    recent_files: list[str] = field(default_factory=list)
    version: str = APP_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": APP_VERSION,
            "theme": self.theme,
            "hotkeys": self.hotkeys.to_dict(),
            "default_save_dir": self.default_save_dir,
            "recording": self.recording.to_dict(),
            "default_speed": float(self.default_speed),
            "confirm_before_run": bool(self.confirm_before_run),
            "auto_fit_resolution": bool(self.auto_fit_resolution),
            "warn_resolution_change": bool(self.warn_resolution_change),
            "check_coordinates": bool(self.check_coordinates),
            "show_timeline": bool(self.show_timeline),
            "recent_files": [str(p) for p in self.recent_files[:15]],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "AppSettings":
        data = data or {}
        s = cls()
        theme = str(data.get("theme", s.theme)).lower()
        s.theme = theme if theme in ("dark", "light") else "dark"
        s.hotkeys = HotkeySettings.from_dict(data.get("hotkeys"))
        raw_dir = data.get("default_save_dir", "")
        s.default_save_dir = raw_dir if isinstance(raw_dir, str) else ""
        s.recording = RecordingOptions.from_dict(data.get("recording"))
        s.default_speed = _as_float(data.get("default_speed"), s.default_speed, 0.25, 4.0)
        s.confirm_before_run = _as_bool(data.get("confirm_before_run"), s.confirm_before_run)
        s.auto_fit_resolution = _as_bool(data.get("auto_fit_resolution"), s.auto_fit_resolution)
        s.warn_resolution_change = _as_bool(data.get("warn_resolution_change"), s.warn_resolution_change)
        s.check_coordinates = _as_bool(data.get("check_coordinates"), s.check_coordinates)
        s.show_timeline = _as_bool(data.get("show_timeline"), s.show_timeline)
        raw_recent = data.get("recent_files", [])
        if isinstance(raw_recent, list):
            s.recent_files = [str(p) for p in raw_recent if isinstance(p, str)][:15]
        return s

    def clone(self) -> "AppSettings":
        return AppSettings.from_dict(self.to_dict())


def _as_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on", "예")
    return default


def _as_int(value: Any, default: int, lo: int, hi: int) -> int:
    if isinstance(value, bool):
        return default
    try:
        iv = int(value)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, iv))


def _as_float(value: Any, default: float, lo: float, hi: float) -> float:
    if isinstance(value, bool):
        return default
    try:
        fv = float(value)
    except (TypeError, ValueError):
        return default
    if fv != fv:  # NaN
        return default
    return max(lo, min(hi, fv))
