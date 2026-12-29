"""실행 안전장치.

- 비정상 좌표/키/시간 감지
- 무한 반복·과도한 반복 경고
- 실행 전 확인이 필요한 항목 정리
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from models.action import Action, ActionType, COORD_ACTION_TYPES, KEY_ACTION_TYPES
from models.macro import Macro, PlaybackOptions, RepeatMode

from .resolution import needs_scaling

#: 무한 반복 시 자동으로 안전 정지하는 최대 반복 횟수
MAX_INFINITE_ITERATIONS = 100_000
#: 이보다 동작이 많으면 경고
MAX_ACTIONS_WARNING = 5_000
#: 이보다 긴 대기시간은 경고(ms)
LONG_DELAY_WARNING_MS = 60_000
#: 이보다 많이 반복하면 경고
MANY_REPEAT_WARNING = 100
#: 이보다 긴 시간 반복은 경고(ms)
LONG_DURATION_WARNING_MS = 60 * 60 * 1000
#: 이보다 긴 반복 간격은 경고(ms)
LONG_INTERVAL_WARNING_MS = 10 * 60 * 1000
#: 허용 좌표 상한(validator와 같은 값)
MAX_COORD = 16_384


@dataclass
class SafetyIssue:
    """실행 전 점검 항목 하나."""

    level: str      # "error" | "warning" | "info"
    code: str
    message: str
    index: int | None = None

    @property
    def is_error(self) -> bool:
        return self.level == "error"

    @property
    def is_warning(self) -> bool:
        return self.level == "warning"


def _fmt_sec(ms: int) -> str:
    s = ms / 1000.0
    if s >= 60:
        return f"{int(s // 60)}분 {int(s % 60)}초"
    return f"{s:.1f}초"


class SafetyManager:
    """매크로 실행 전 점검 담당."""

    def __init__(
        self,
        *,
        check_coordinates: bool = True,
        warn_resolution_change: bool = True,
        max_infinite_iterations: int = MAX_INFINITE_ITERATIONS,
    ):
        self.check_coordinates = bool(check_coordinates)
        self.warn_resolution_change = bool(warn_resolution_change)
        self.max_infinite_iterations = int(max_infinite_iterations)

    # ------------------------------------------------------------ 동작 검사
    def check_actions(
        self,
        actions: Iterable[Action],
        screen_size: tuple[int, int] | None = None,
    ) -> list[SafetyIssue]:
        actions = list(actions)
        issues: list[SafetyIssue] = []
        if not actions:
            issues.append(SafetyIssue("error", "empty", "실행할 동작이 없습니다. 먼저 녹화하거나 매크로를 불러와 주세요."))
            return issues

        if len(actions) > MAX_ACTIONS_WARNING:
            issues.append(
                SafetyIssue(
                    "warning",
                    "many_actions",
                    f"동작이 {len(actions):,}개로 많습니다. 실행 전에 내용을 확인해 주세요.",
                )
            )

        w, h = (screen_size if screen_size else (0, 0))
        for i, a in enumerate(actions):
            try:
                atype = ActionType(a.type)
            except ValueError:
                issues.append(SafetyIssue("error", "unknown_type", f"동작 {i + 1}: 알 수 없는 동작 유형입니다 ({a.type!r}).", i))
                continue

            if atype in KEY_ACTION_TYPES and not a.key:
                issues.append(SafetyIssue("error", "missing_key", f"동작 {i + 1}: 키 값이 비어 있습니다.", i))
            if atype == ActionType.KEY_TYPE and not (a.text or ""):
                issues.append(SafetyIssue("error", "empty_text", f"동작 {i + 1}: 입력할 텍스트가 비어 있습니다.", i))

            if atype in COORD_ACTION_TYPES:
                if a.x is None or a.y is None:
                    issues.append(SafetyIssue("error", "missing_coord", f"동작 {i + 1}: 좌표가 비어 있습니다.", i))
                elif self.check_coordinates:
                    x, y = int(a.x), int(a.y)
                    if x < 0 or y < 0 or x > MAX_COORD or y > MAX_COORD:
                        issues.append(
                            SafetyIssue(
                                "error",
                                "bad_coord",
                                f"동작 {i + 1}: 좌표({x}, {y})가 허용 범위를 벗어났습니다.",
                                i,
                            )
                        )
                    elif w > 0 and h > 0 and (x >= w or y >= h):
                        issues.append(
                            SafetyIssue(
                                "warning",
                                "off_screen",
                                f"동작 {i + 1}: 좌표({x}, {y})가 현재 화면({w}×{h}) 밖에 있습니다. "
                                "다른 모니터라면 정상일 수 있습니다.",
                                i,
                            )
                        )

            if a.delay_ms > LONG_DELAY_WARNING_MS:
                issues.append(
                    SafetyIssue(
                        "info",
                        "long_delay",
                        f"동작 {i + 1}: 대기 시간이 {_fmt_sec(a.delay_ms)}로 깁니다.",
                        i,
                    )
                )
        return issues

    # ------------------------------------------------------------ 옵션 검사
    def check_options(self, options: PlaybackOptions, action_count: int | None = None) -> list[SafetyIssue]:
        issues: list[SafetyIssue] = []
        try:
            mode = RepeatMode(options.repeat_mode)
        except ValueError:
            issues.append(SafetyIssue("error", "bad_mode", "반복 방식이 올바르지 않습니다."))
            mode = RepeatMode.ONCE

        if mode == RepeatMode.INFINITE:
            issues.append(
                SafetyIssue(
                    "warning",
                    "infinite",
                    "무한 반복은 중지(F10 또는 ESC)할 때까지 계속됩니다. "
                    f"안전을 위해 최대 {self.max_infinite_iterations:,}회에서 자동으로 멈춥니다.",
                )
            )
        elif mode == RepeatMode.COUNT and options.repeat_count > MANY_REPEAT_WARNING:
            issues.append(
                SafetyIssue(
                    "warning",
                    "many_repeat",
                    f"반복 횟수가 {options.repeat_count:,}회로 많습니다. 실행 속도와 간격을 확인해 주세요.",
                )
            )
        elif mode == RepeatMode.DURATION:
            if options.duration_ms < 100:
                issues.append(SafetyIssue("error", "bad_duration", "시간 반복은 0.1초 이상으로 설정해 주세요."))
            elif options.duration_ms > LONG_DURATION_WARNING_MS:
                issues.append(
                    SafetyIssue(
                        "warning",
                        "long_duration",
                        f"실행 시간이 {_fmt_sec(options.duration_ms)}로 깁니다. 중간에 중지할 수 있는지 확인해 주세요.",
                    )
                )

        if options.repeat_interval_ms > LONG_INTERVAL_WARNING_MS:
            issues.append(
                SafetyIssue(
                    "info",
                    "long_interval",
                    f"반복 간격이 {_fmt_sec(options.repeat_interval_ms)}로 깁니다.",
                )
            )

        if options.speed >= 3.0:
            issues.append(
                SafetyIssue(
                    "info",
                    "fast_speed",
                    f"실행 속도가 {options.speed:g}배로 매우 빠릅니다. 일부 프로그램이 입력을 놓칠 수 있습니다.",
                )
            )
        elif options.speed <= 0.5:
            issues.append(SafetyIssue("info", "slow_speed", f"실행 속도가 {options.speed:g}배로 느립니다."))

        if action_count is not None and options.start_index >= action_count and action_count > 0:
            issues.append(
                SafetyIssue(
                    "error",
                    "bad_start_index",
                    "선택한 동작부터 실행할 수 없습니다. 시작 위치를 다시 선택해 주세요.",
                )
            )
        if options.start_index > 0:
            issues.append(
                SafetyIssue("info", "start_index", f"{options.start_index + 1}번째 동작부터 실행합니다.")
            )
        return issues

    # ------------------------------------------------------------ 전체 검사
    def check_macro(
        self,
        macro: Macro,
        *,
        current_resolution: tuple[int, int] | None = None,
        options: PlaybackOptions | None = None,
    ) -> list[SafetyIssue]:
        opts = options or macro.playback
        screen = current_resolution if current_resolution else macro.resolution
        issues = self.check_actions(macro.actions, screen_size=screen)
        issues.extend(self.check_options(opts, action_count=len(macro.actions)))
        if self.warn_resolution_change and current_resolution is not None:
            if needs_scaling(macro.resolution, current_resolution):
                issues.insert(
                    0,
                    SafetyIssue(
                        "warning",
                        "resolution",
                        f"녹화 해상도({macro.screen_width}×{macro.screen_height})와 현재 화면"
                        f"({current_resolution[0]}×{current_resolution[1]})이 다릅니다. 좌표 비율 보정이 필요합니다.",
                    ),
                )
        return issues

    # ------------------------------------------------------------ 분류 도우미
    @staticmethod
    def errors(issues: Iterable[SafetyIssue]) -> list[SafetyIssue]:
        return [i for i in issues if i.level == "error"]

    @staticmethod
    def warnings(issues: Iterable[SafetyIssue]) -> list[SafetyIssue]:
        return [i for i in issues if i.level == "warning"]

    @staticmethod
    def infos(issues: Iterable[SafetyIssue]) -> list[SafetyIssue]:
        return [i for i in issues if i.level == "info"]

    @staticmethod
    def has_blocking(issues: Iterable[SafetyIssue]) -> bool:
        return any(i.level == "error" for i in issues)

    @staticmethod
    def needs_confirmation(issues: Iterable[SafetyIssue]) -> bool:
        return any(i.level in ("error", "warning") for i in issues)
