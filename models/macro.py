"""매크로(Macro)와 재생 옵션 데이터 모델."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

from .action import Action

#: .ocmacro 파일 식별자 / 스키마 버전
FORMAT_ID = "ocmacro"
SCHEMA_VERSION = 1
APP_VERSION = "1.0.0"


class RepeatMode(str, Enum):
    """반복 실행 방식."""

    ONCE = "once"            # 1회 실행
    COUNT = "count"          # 지정 횟수 반복
    INFINITE = "infinite"    # 무한 반복(중지할 때까지)
    DURATION = "duration"    # 특정 시간 동안 반복

    @classmethod
    def values(cls) -> list[str]:
        return [m.value for m in cls]


REPEAT_MODE_LABELS = {
    RepeatMode.ONCE.value: "1회 실행",
    RepeatMode.COUNT.value: "지정 횟수 반복",
    RepeatMode.INFINITE.value: "무한 반복 (중지할 때까지)",
    RepeatMode.DURATION.value: "시간 동안 반복",
}


def now_iso() -> str:
    """현지 시각 ISO 문자열(초 단위)."""
    return datetime.now().replace(microsecond=0).isoformat()


@dataclass
class PlaybackOptions:
    """재생(반복) 설정."""

    repeat_mode: str = RepeatMode.ONCE.value
    repeat_count: int = 1              # COUNT 모드일 때 반복 횟수
    repeat_interval_ms: int = 0        # 반복 사이 대기(ms)
    speed: float = 1.0                 # 실행 속도 배수(2.0 = 2배 빠르게)
    start_index: int = 0               # 몇 번째 동작부터 실행할지(0부터)
    duration_ms: int = 0               # DURATION 모드일 때 실행 시간(ms)

    def to_dict(self) -> dict[str, Any]:
        return {
            "repeat_mode": self.repeat_mode,
            "repeat_count": int(self.repeat_count),
            "repeat_interval_ms": int(self.repeat_interval_ms),
            "speed": float(self.speed),
            "start_index": int(self.start_index),
            "duration_ms": int(self.duration_ms),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "PlaybackOptions":
        data = data or {}
        return cls(
            repeat_mode=str(data.get("repeat_mode", RepeatMode.ONCE.value)),
            repeat_count=int(data.get("repeat_count", 1)),
            repeat_interval_ms=int(data.get("repeat_interval_ms", 0)),
            speed=float(data.get("speed", 1.0)),
            start_index=int(data.get("start_index", 0)),
            duration_ms=int(data.get("duration_ms", 0)),
        )

    def clone(self) -> "PlaybackOptions":
        return PlaybackOptions.from_dict(self.to_dict())

    @property
    def mode_enum(self) -> RepeatMode:
        try:
            return RepeatMode(self.repeat_mode)
        except ValueError:
            return RepeatMode.ONCE

    @property
    def mode_label(self) -> str:
        return REPEAT_MODE_LABELS.get(self.repeat_mode, self.repeat_mode)


@dataclass
class Macro:
    """매크로 한 개 전체."""

    name: str = "새 매크로"
    description: str = ""
    file_version: str = APP_VERSION
    created_at: str = field(default_factory=now_iso)
    modified_at: str = field(default_factory=now_iso)
    screen_width: int = 1920
    screen_height: int = 1080
    actions: list[Action] = field(default_factory=list)
    playback: PlaybackOptions = field(default_factory=PlaybackOptions)
    recording_options: dict[str, Any] = field(default_factory=dict)

    # ------------------------------------------------------------------ 직렬화
    def to_dict(self) -> dict[str, Any]:
        return {
            "format": FORMAT_ID,
            "schema_version": SCHEMA_VERSION,
            "file_version": self.file_version,
            "name": self.name,
            "description": self.description,
            "created_at": self.created_at,
            "modified_at": self.modified_at,
            "screen_width": int(self.screen_width),
            "screen_height": int(self.screen_height),
            "action_count": len(self.actions),
            "actions": [a.to_dict() for a in self.actions],
            "playback": self.playback.to_dict(),
            "recording_options": dict(self.recording_options),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Macro":
        """검증을 마친 dict를 Macro로 바꾼다."""
        return cls(
            name=str(data.get("name", "새 매크로")),
            description=str(data.get("description", "")),
            file_version=str(data.get("file_version", APP_VERSION)),
            created_at=str(data.get("created_at") or now_iso()),
            modified_at=str(data.get("modified_at") or now_iso()),
            screen_width=int(data.get("screen_width", 1920)),
            screen_height=int(data.get("screen_height", 1080)),
            actions=[Action.from_dict(a) for a in data.get("actions", [])],
            playback=PlaybackOptions.from_dict(data.get("playback")),
            recording_options=dict(data.get("recording_options") or {}),
        )

    def clone(self) -> "Macro":
        copy = Macro.from_dict(self.to_dict())
        copy.actions = [a.clone(fresh_id=False) for a in self.actions]
        return copy

    @property
    def resolution(self) -> tuple[int, int]:
        return (int(self.screen_width), int(self.screen_height))

    @property
    def action_count(self) -> int:
        return len(self.actions)

    def touch(self) -> None:
        """수정 시각을 갱신한다."""
        self.modified_at = now_iso()
