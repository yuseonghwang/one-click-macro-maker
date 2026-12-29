"""매크로 파일(.ocmacro) 검증기.

외부에서 받은 매크로 파일은 실행 전에 반드시 이 모듈을 통과해야 한다.
- 파일 크기 제한
- 엄격한 JSON 파싱(NaN/Infinity 거부)
- 허용된 항목만 있는 스키마 검사(알 수 없는 항목·코드 조각 차단)
- 동작 유형·좌표 범위·반복 횟수·시간값·문자열 길이 검사

이 모듈은 순수 데이터만 다루며, 어떤 문자열도 실행(eval/exec)하지 않는다.
"""
from __future__ import annotations

import json
import math
from typing import Any

from models.action import ALLOWED_SPECIAL_KEYS  # type: ignore[attr-defined]
from models.action import BUTTONS, MODIFIER_NAMES, TYPE_LABELS
from models.config import RECORDING_OPTION_KEYS
from models.macro import FORMAT_ID, SCHEMA_VERSION, RepeatMode

# --------------------------------------------------------------------- 제한값
MAX_FILE_BYTES = 2 * 1024 * 1024          # 2 MB
MAX_ACTIONS = 20_000
MAX_DELAY_MS = 60 * 60 * 1000             # 동작 하나의 최대 대기 1시간
MAX_TIME_MS = 30 * 24 * 60 * 60 * 1000    # 녹화 경과 시각 상한 30일
MAX_COORD = 16_384                        # 좌표 상한(8K 해상도까지 허용)
MAX_REPEAT_COUNT = 9_999
MAX_DURATION_MS = 24 * 60 * 60 * 1000     # 24시간
MAX_REPEAT_INTERVAL_MS = 60 * 60 * 1000   # 반복 간격 1시간
MIN_SPEED = 0.25
MAX_SPEED = 4.0
MAX_TEXT_LENGTH = 4_000
MAX_NAME_LENGTH = 100
MAX_LABEL_LENGTH = 100
MAX_DESCRIPTION_LENGTH = 1_000
MAX_KEY_LENGTH = 24
MAX_ID_LENGTH = 40
MAX_OWNED_BYTES = 30_000                  # bytes.decode 결과 문자열 상한
MAX_SCROLL = 100_000
MAX_RECORDING_OPTION_LIST = 50

ACTION_TYPES = frozenset(TYPE_LABELS.keys())

TOP_LEVEL_KEYS = frozenset({
    "format",
    "schema_version",
    "file_version",
    "name",
    "description",
    "created_at",
    "modified_at",
    "screen_width",
    "screen_height",
    "action_count",
    "actions",
    "playback",
    "recording_options",
})

ACTION_KEYS = frozenset({
    "id",
    "type",
    "time_ms",
    "delay_ms",
    "x",
    "y",
    "button",
    "key",
    "text",
    "scroll_amount",
    "modifiers",
    "label",
})

PLAYBACK_KEYS = frozenset({
    "repeat_mode",
    "repeat_count",
    "repeat_interval_ms",
    "speed",
    "start_index",
    "duration_ms",
})

_REC_OPT_TYPES = {
    "record_mouse_move": "bool",
    "move_interval_ms": "int",
    "min_move_distance_px": "int",
    "clicks_only": "bool",
    "record_keyboard": "bool",
    "record_key_release": "bool",
    "merge_typed_text": "bool",
    "excluded_keys": "list_str",
    "sensitive_pause_enabled": "bool",
    "max_recorded_delay_ms": "int",
}

_REC_OPT_RANGES = {
    "move_interval_ms": (0, 5000),
    "min_move_distance_px": (0, 500),
    "max_recorded_delay_ms": (1000, 3_600_000),
}

_ID_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")


class ValidationError(Exception):
    """검증 실패. errors에 한국어 오류 메시지 목록을 담는다."""

    def __init__(self, errors: list[str]):
        self.errors = list(errors)
        super().__init__("\n".join(self.errors))


# ------------------------------------------------------------------ 타입 검사
def _is_int(v: Any) -> bool:
    """bool을 제외한 정수인지."""
    return type(v) is int


def _is_number(v: Any) -> bool:
    return type(v) in (int, float) and math.isfinite(float(v))


def _is_plain_text(s: str, max_len: int, *, allow_newline: bool = False) -> bool:
    if len(s) > max_len:
        return False
    for ch in s:
        if ch in "\n\t" and allow_newline:
            continue
        if not ch.isprintable():
            return False
    return True


def _is_valid_id(v: Any) -> bool:
    return (
        isinstance(v, str)
        and 1 <= len(v) <= MAX_ID_LENGTH
        and all(c in _ID_CHARS for c in v)
    )


def is_valid_key_name(key: Any) -> bool:
    """키 이름이 허용 범위인지(단일 출력 가능 문자 또는 허용된 특수키)."""
    if not isinstance(key, str) or not key:
        return False
    if len(key) == 1:
        return key.isprintable()
    if len(key) > MAX_KEY_LENGTH:
        return False
    return key in ALLOWED_SPECIAL_KEYS


def _check_modifiers(value: Any, path: str, errors: list[str]) -> None:
    if value is None:
        return
    if not isinstance(value, list):
        errors.append(f"{path}: 조합키 목록은 배열이어야 합니다.")
        return
    if len(value) > 4:
        errors.append(f"{path}: 조합키는 최대 4개까지 지정할 수 있습니다.")
        return
    seen = set()
    for i, m in enumerate(value):
        if not isinstance(m, str) or m not in MODIFIER_NAMES:
            errors.append(f"{path}[{i}]: 허용되지 않은 조합키입니다 ({m!r}).")
        elif m in seen:
            errors.append(f"{path}[{i}]: 같은 조합키가 중복되었습니다 ({m}).")
        else:
            seen.add(m)


# ----------------------------------------------------------------- JSON 파싱
def _reject_constant(value: str) -> None:
    raise ValueError(f"허용되지 않는 숫자 값({value})")


def parse_json_strict(text: str) -> Any:
    """NaN/Infinity를 거부하는 엄격한 JSON 파싱."""
    return json.loads(text, parse_constant=_reject_constant)


def decode_and_parse(raw: bytes) -> tuple[dict | None, list[str]]:
    """파일 바이트를 읽어 dict로 변환한다. 실패하면 오류 메시지 목록을 돌려준다."""
    if not isinstance(raw, (bytes, bytearray)):
        return None, ["파일 내용을 읽을 수 없습니다."]
    if len(raw) > MAX_FILE_BYTES:
        mb = MAX_FILE_BYTES / (1024 * 1024)
        return None, [f"파일 크기가 너무 큽니다. 최대 {mb:.0f}MB까지 불러올 수 있습니다."]
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None, ["파일이 UTF-8 형식이 아닙니다. 손상된 파일이거나 매크로 파일이 아닙니다."]
    if len(text) > MAX_OWNED_BYTES:
        return None, ["파일 내용이 너무 깁니다."]
    try:
        data = parse_json_strict(text)
    except RecursionError:
        return None, ["JSON 구조가 너무 복잡합니다(중첩 과다)."]
    except (json.JSONDecodeError, ValueError) as exc:
        return None, [f"JSON 형식이 올바르지 않습니다: {str(exc)[:120]}"]
    if not isinstance(data, dict):
        return None, ["매크로 파일의 최상위 구조가 객체가 아닙니다."]
    return data, []


# ----------------------------------------------------------------- 동작 검증
def _validate_action(action: Any, idx: int, screen: tuple[int, int] | None, errors: list[str]) -> None:
    path = f"actions[{idx}]"
    if not isinstance(action, dict):
        errors.append(f"{path}: 동작은 객체여야 합니다.")
        return

    unknown = [k for k in action.keys() if k not in ACTION_KEYS]
    if unknown:
        errors.append(f"{path}: 허용되지 않은 항목이 있습니다 ({', '.join(map(str, unknown[:5]))}).")

    if not _is_valid_id(action.get("id")):
        errors.append(f"{path}.id: 동작 ID 형식이 올바르지 않습니다.")

    atype = action.get("type")
    if not isinstance(atype, str) or atype not in ACTION_TYPES:
        errors.append(f"{path}.type: 지원하지 않는 동작 유형입니다 ({atype!r}).")
        return  # 유형을 모르면 아래 검사를 할 수 없다

    for key_name in ("time_ms", "delay_ms"):
        v = action.get(key_name, 0 if key_name == "delay_ms" else None)
        if key_name == "delay_ms" and v is None:
            v = 0
        if not _is_int(v) or v < 0:
            errors.append(f"{path}.{key_name}: 0 이상의 정수여야 합니다.")
        elif key_name == "delay_ms" and v > MAX_DELAY_MS:
            errors.append(f"{path}.delay_ms: 대기시간이 너무 큽니다(최대 {MAX_DELAY_MS // 60000}분).")
        elif key_name == "time_ms" and v > MAX_TIME_MS:
            errors.append(f"{path}.time_ms: 시각 값이 너무 큽니다.")

    # 좌표
    needs_coord = atype in ("move", "click", "double_click", "mouse_down", "mouse_up")
    has_x = "x" in action
    has_y = "y" in action
    if needs_coord and not (has_x and has_y):
        errors.append(f"{path}: 이 동작에는 좌표(x, y)가 필요합니다.")
    if has_x or has_y:
        x, y = action.get("x"), action.get("y")
        ok = True
        for name, val in (("x", x), ("y", y)):
            if not _is_int(val):
                errors.append(f"{path}.{name}: 좌표는 정수여야 합니다.")
                ok = False
            elif val < 0 or val > MAX_COORD:
                errors.append(f"{path}.{name}: 좌표가 허용 범위(0~{MAX_COORD})를 벗어났습니다 ({val}).")
                ok = False
        if ok and screen is not None and atype != "move":
            w, h = screen
            if x >= w or y >= h:
                # 해상도 밖 좌표는 불러오지는 않되, 너무 과도하지 않으면 경고 대신 통과(실행 전 검사에서 안내)
                pass

    # 버튼
    if atype in ("click", "double_click", "mouse_down", "mouse_up"):
        btn = action.get("button", "left")
        if not isinstance(btn, str) or btn not in BUTTONS:
            errors.append(f"{path}.button: 마우스 버튼이 올바르지 않습니다 ({btn!r}).")

    # 스크롤
    if atype == "scroll":
        amount = action.get("scroll_amount")
        if not _is_int(amount) or abs(amount) > MAX_SCROLL:
            errors.append(f"{path}.scroll_amount: 스크롤 값이 올바르지 않습니다.")

    # 키
    if atype in ("key_down", "key_up", "key_press"):
        key = action.get("key")
        if not is_valid_key_name(key):
            errors.append(f"{path}.key: 허용되지 않은 키 이름입니다 ({key!r}).")
        _check_modifiers(action.get("modifiers"), f"{path}.modifiers", errors)

    # 텍스트 입력
    if atype == "key_type":
        text = action.get("text")
        if not isinstance(text, str) or not text:
            errors.append(f"{path}.text: 입력할 텍스트가 비어 있습니다.")
        elif not _is_plain_text(text, MAX_TEXT_LENGTH, allow_newline=True):
            errors.append(f"{path}.text: 텍스트가 너무 길거나 허용되지 않는 문자가 있습니다.")

    # 이름표
    if "label" in action:
        label = action.get("label")
        if not isinstance(label, str) or not _is_plain_text(label, MAX_LABEL_LENGTH):
            errors.append(f"{path}.label: 이름이 올바르지 않습니다.")

    # 좌표 외 알 수 없는 항목 조합 경고(예: key_type에 key)는 스키마상 허용하되 타입만 검사
    for optional_key in ("key", "text", "label"):
        if optional_key in action and action[optional_key] is not None and not isinstance(action[optional_key], str):
            if not any(optional_key in e for e in errors):
                errors.append(f"{path}.{optional_key}: 문자열이어야 합니다.")
    if "modifiers" in action and atype not in ("key_down", "key_up", "key_press"):
        _check_modifiers(action.get("modifiers"), f"{path}.modifiers", errors)


# ----------------------------------------------------------------- 재생 옵션
def _validate_playback(playback: Any, action_count: int, errors: list[str]) -> None:
    if not isinstance(playback, dict):
        errors.append("playback: 재생 설정은 객체여야 합니다.")
        return
    unknown = [k for k in playback.keys() if k not in PLAYBACK_KEYS]
    if unknown:
        errors.append(f"playback: 허용되지 않은 항목이 있습니다 ({', '.join(map(str, unknown[:5]))}).")

    mode = playback.get("repeat_mode", RepeatMode.ONCE.value)
    if not isinstance(mode, str) or mode not in RepeatMode.values():
        errors.append(f"playback.repeat_mode: 반복 방식이 올바르지 않습니다 ({mode!r}).")
        mode = None

    count = playback.get("repeat_count", 1)
    if not _is_int(count) or not (1 <= count <= MAX_REPEAT_COUNT):
        errors.append(f"playback.repeat_count: 반복 횟수는 1~{MAX_REPEAT_COUNT:,} 사이여야 합니다.")

    interval = playback.get("repeat_interval_ms", 0)
    if not _is_int(interval) or not (0 <= interval <= MAX_REPEAT_INTERVAL_MS):
        errors.append("playback.repeat_interval_ms: 반복 간격이 허용 범위를 벗어났습니다.")

    speed = playback.get("speed", 1.0)
    if not _is_number(speed) or not (MIN_SPEED <= float(speed) <= MAX_SPEED):
        errors.append(f"playback.speed: 실행 속도는 {MIN_SPEED}~{MAX_SPEED} 배 사이여야 합니다.")

    start_index = playback.get("start_index", 0)
    if not _is_int(start_index) or start_index < 0 or start_index > action_count:
        errors.append("playback.start_index: 시작 동작 위치가 올바르지 않습니다.")

    duration = playback.get("duration_ms", 0)
    if not _is_int(duration) or not (0 <= duration <= MAX_DURATION_MS):
        errors.append("playback.duration_ms: 실행 시간 값이 허용 범위를 벗어났습니다.")
    elif mode == RepeatMode.DURATION.value and duration < 100:
        errors.append("playback.duration_ms: 시간 반복은 0.1초 이상이어야 합니다.")


# --------------------------------------------------------------- 녹화 옵션 메타
def _validate_recording_options(opts: Any, errors: list[str]) -> None:
    if opts is None:
        return
    if not isinstance(opts, dict):
        errors.append("recording_options: 녹화 설정은 객체여야 합니다.")
        return
    unknown = [k for k in opts.keys() if k not in RECORDING_OPTION_KEYS]
    if unknown:
        errors.append(f"recording_options: 허용되지 않은 항목이 있습니다 ({', '.join(map(str, unknown[:5]))}).")
    for key, value in opts.items():
        kind = _REC_OPT_TYPES.get(key)
        if kind is None:
            continue
        if kind == "bool":
            if not isinstance(value, bool):
                errors.append(f"recording_options.{key}: 참/거짓 값이어야 합니다.")
        elif kind == "int":
            if not _is_int(value):
                errors.append(f"recording_options.{key}: 정수여야 합니다.")
            else:
                lo, hi = _REC_OPT_RANGES.get(key, (0, 10_000_000))
                if not (lo <= value <= hi):
                    errors.append(f"recording_options.{key}: 허용 범위({lo}~{hi})를 벗어났습니다.")
        elif kind == "list_str":
            if not isinstance(value, list) or len(value) > MAX_RECORDING_OPTION_LIST:
                errors.append(f"recording_options.{key}: 문자열 목록이어야 합니다.")
            else:
                for i, item in enumerate(value):
                    if not isinstance(item, str) or not _is_plain_text(item, 30):
                        errors.append(f"recording_options.{key}[{i}]: 올바르지 않은 값입니다.")
                        break


# ------------------------------------------------------------------ 최상위 검증
def validate_macro_dict(data: Any) -> list[str]:
    """매크로 dict를 검증하고 한국어 오류 메시지 목록을 돌려준다(비어 있으면 정상)."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["매크로 데이터는 객체여야 합니다."]

    if data.get("format") != FORMAT_ID:
        errors.append("이 파일은 원클릭 매크로 메이커(.ocmacro) 파일이 아닙니다.")

    schema = data.get("schema_version")
    if not _is_int(schema) or schema < 1:
        errors.append("schema_version: 파일 버전 정보가 올바르지 않습니다.")
    elif schema > SCHEMA_VERSION:
        errors.append("더 최신 버전의 프로그램에서 만든 파일입니다. 프로그램을 업데이트해 주세요.")

    unknown = [k for k in data.keys() if k not in TOP_LEVEL_KEYS]
    if unknown:
        errors.append(f"허용되지 않은 항목이 있습니다 ({', '.join(map(str, unknown[:5]))}).")

    name = data.get("name")
    if not isinstance(name, str) or not name.strip() or not _is_plain_text(name, MAX_NAME_LENGTH):
        errors.append(f"name: 매크로 이름은 1~{MAX_NAME_LENGTH}자의 출력 가능한 문자여야 합니다.")

    desc = data.get("description", "")
    if not isinstance(desc, str) or not _is_plain_text(desc, MAX_DESCRIPTION_LENGTH, allow_newline=True):
        errors.append("description: 설명이 올바르지 않습니다.")

    for ts_key in ("created_at", "modified_at"):
        ts = data.get(ts_key, "")
        if not isinstance(ts, str) or len(ts) > 40 or not _is_plain_text(ts, 40):
            errors.append(f"{ts_key}: 날짜 형식이 올바르지 않습니다.")

    fv = data.get("file_version", "")
    if not isinstance(fv, str) or not _is_plain_text(fv, 20):
        errors.append("file_version: 값이 올바르지 않습니다.")

    screen: tuple[int, int] | None = None
    sw, sh = data.get("screen_width"), data.get("screen_height")
    if not _is_int(sw) or not (100 <= sw <= MAX_COORD):
        errors.append("screen_width: 녹화 해상도가 올바르지 않습니다.")
    if not _is_int(sh) or not (100 <= sh <= MAX_COORD):
        errors.append("screen_height: 녹화 해상도가 올바르지 않습니다.")
    if _is_int(sw) and _is_int(sh):
        screen = (sw, sh)

    actions = data.get("actions")
    if not isinstance(actions, list):
        errors.append("actions: 동작 목록이 배열이 아닙니다.")
        actions = []
    elif len(actions) > MAX_ACTIONS:
        errors.append(f"actions: 동작이 너무 많습니다(최대 {MAX_ACTIONS:,}개).")
        actions = actions[:MAX_ACTIONS + 1]

    if "action_count" in data:
        ac = data.get("action_count")
        if not _is_int(ac) or ac != len(data.get("actions") or []):
            errors.append("action_count: 동작 개수 정보가 실제 동작 수와 다릅니다.")

    seen_ids: set[str] = set()
    for i, act in enumerate(actions):
        _validate_action(act, i, screen, errors)
        if isinstance(act, dict) and isinstance(act.get("id"), str):
            if act["id"] in seen_ids:
                errors.append(f"actions[{i}].id: 동작 ID가 중복되었습니다 ({act['id']}).")
            seen_ids.add(act["id"])

    _validate_playback(data.get("playback", {}), len(actions), errors)
    _validate_recording_options(data.get("recording_options"), errors)

    return errors


def validate_macro(macro: Any) -> list[str]:
    """Macro 객체를 검증한다."""
    try:
        data = macro.to_dict()
    except Exception as exc:  # pragma: no cover - 방어적
        return [f"매크로 데이터를 변환할 수 없습니다: {exc}"]
    return validate_macro_dict(data)


def validate_or_raise(data: Any) -> None:
    errors = validate_macro_dict(data)
    if errors:
        raise ValidationError(errors)


def validate_bytes_or_raise(raw: bytes) -> dict:
    """파일 바이트 전체를 검증해 dict를 돌려준다. 실패 시 ValidationError."""
    data, parse_errors = decode_and_parse(raw)
    if parse_errors or data is None:
        raise ValidationError(parse_errors or ["파일을 읽을 수 없습니다."])
    errors = validate_macro_dict(data)
    if errors:
        raise ValidationError(errors)
    return data
