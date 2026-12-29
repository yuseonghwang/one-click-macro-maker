"""매크로 파일 검증기 테스트."""
from __future__ import annotations

import copy
import json

import pytest

from models.macro import Macro
from storage import validator as V
from storage.validator import (
    MAX_COORD,
    MAX_FILE_BYTES,
    ValidationError,
    decode_and_parse,
    is_valid_key_name,
    parse_json_strict,
    validate_bytes_or_raise,
    validate_macro_dict,
)


def valid_dict(macro: Macro) -> dict:
    return json.loads(json.dumps(macro.to_dict(), ensure_ascii=False))


def test_sample_macro_is_valid(sample_macro):
    assert validate_macro_dict(valid_dict(sample_macro)) == []


def test_wrong_format_is_rejected(sample_macro):
    d = valid_dict(sample_macro)
    d["format"] = "other"
    errors = validate_macro_dict(d)
    assert any(".ocmacro" in e for e in errors)


def test_future_schema_is_rejected(sample_macro):
    d = valid_dict(sample_macro)
    d["schema_version"] = 99
    errors = validate_macro_dict(d)
    assert any("최신 버전" in e for e in errors)


def test_unknown_top_level_key_is_rejected(sample_macro):
    d = valid_dict(sample_macro)
    d["__code__"] = "import os; os.system('calc')"
    errors = validate_macro_dict(d)
    assert any("허용되지 않은 항목" in e for e in errors)


def test_unknown_action_key_is_rejected(sample_macro):
    d = valid_dict(sample_macro)
    d["actions"][0]["onclick"] = "evil()"
    errors = validate_macro_dict(d)
    assert any("actions[0]" in e and "허용되지 않은 항목" in e for e in errors)


def test_unknown_action_type_is_rejected(sample_macro):
    d = valid_dict(sample_macro)
    d["actions"][0]["type"] = "shell"
    errors = validate_macro_dict(d)
    assert any("지원하지 않는 동작 유형" in e for e in errors)


@pytest.mark.parametrize("bad", [-1, MAX_COORD + 1, "10", 1.5, True, None])
def test_bad_coordinates_are_rejected(sample_macro, bad):
    d = valid_dict(sample_macro)
    d["actions"][0]["x"] = bad
    errors = validate_macro_dict(d)
    assert any("actions[0].x" in e for e in errors)


def test_missing_coordinate_for_click_is_rejected(sample_macro):
    d = valid_dict(sample_macro)
    del d["actions"][1]["x"]
    errors = validate_macro_dict(d)
    assert any("좌표" in e for e in errors)


def test_bad_button_is_rejected(sample_macro):
    d = valid_dict(sample_macro)
    d["actions"][1]["button"] = "extra"
    errors = validate_macro_dict(d)
    assert any("마우스 버튼" in e for e in errors)


@pytest.mark.parametrize("bad_key", ["", "ctrl+c", "notakey", "x" * 30])
def test_bad_key_names_are_rejected(sample_macro, bad_key):
    d = valid_dict(sample_macro)
    d["actions"][4]["key"] = bad_key
    errors = validate_macro_dict(d)
    assert any("actions[4].key" in e for e in errors)


@pytest.mark.parametrize("good_key", ["a", "Z", "1", "!", "ㅎ", "enter", "f5", "pageup", "esc"])
def test_good_key_names_are_accepted(good_key):
    assert is_valid_key_name(good_key) is True


@pytest.mark.parametrize("bad_key", ["", "ab", "notakey", "x" * 30, 5, None])
def test_is_valid_key_name_rejects(bad_key):
    assert is_valid_key_name(bad_key) is False


def test_bad_modifiers_are_rejected(sample_macro):
    d = valid_dict(sample_macro)
    d["actions"][5]["modifiers"] = ["ctrl", "ctrl"]
    assert any("중복" in e for e in validate_macro_dict(d))
    d = valid_dict(sample_macro)
    d["actions"][5]["modifiers"] = ["hyper"]
    assert any("조합키" in e for e in validate_macro_dict(d))
    d = valid_dict(sample_macro)
    d["actions"][5]["modifiers"] = "ctrl"
    assert any("배열" in e for e in validate_macro_dict(d))


def test_bad_scroll_amount_is_rejected(sample_macro):
    d = valid_dict(sample_macro)
    d["actions"][3]["scroll_amount"] = 999_999
    assert any("scroll_amount" in e for e in validate_macro_dict(d))


def test_key_type_text_validation(sample_macro):
    d = valid_dict(sample_macro)
    d["actions"][6]["text"] = ""
    assert any("텍스트" in e for e in validate_macro_dict(d))
    d = valid_dict(sample_macro)
    d["actions"][6]["text"] = "a" * (V.MAX_TEXT_LENGTH + 1)
    assert any("텍스트" in e for e in validate_macro_dict(d))
    d = valid_dict(sample_macro)
    d["actions"][6]["text"] = "bad\x00char"
    assert any("텍스트" in e for e in validate_macro_dict(d))


def test_bad_delay_and_time(sample_macro):
    d = valid_dict(sample_macro)
    d["actions"][0]["delay_ms"] = -5
    assert any("delay_ms" in e for e in validate_macro_dict(d))
    d = valid_dict(sample_macro)
    d["actions"][0]["delay_ms"] = V.MAX_DELAY_MS + 1
    assert any("대기시간" in e for e in validate_macro_dict(d))
    d = valid_dict(sample_macro)
    d["actions"][0]["time_ms"] = True
    assert any("time_ms" in e for e in validate_macro_dict(d))


@pytest.mark.parametrize("bad_count", [0, -1, V.MAX_REPEAT_COUNT + 1, "3", 2.5, True])
def test_bad_repeat_count_is_rejected(sample_macro, bad_count):
    d = valid_dict(sample_macro)
    d["playback"]["repeat_count"] = bad_count
    errors = validate_macro_dict(d)
    assert any("repeat_count" in e for e in errors)


def test_bad_repeat_mode_is_rejected(sample_macro):
    d = valid_dict(sample_macro)
    d["playback"]["repeat_mode"] = "forever"
    assert any("repeat_mode" in e for e in validate_macro_dict(d))


@pytest.mark.parametrize("bad_speed", [0.1, 10.0, "fast", True, float("inf")])
def test_bad_speed_is_rejected(sample_macro, bad_speed):
    d = valid_dict(sample_macro)
    d["playback"]["speed"] = bad_speed
    if bad_speed == float("inf"):
        # json.dumps 후 Infinity 는 엄격 파서에서 거부된다
        raw = json.dumps(d, ensure_ascii=False).encode("utf-8")
        data, errs = decode_and_parse(raw)
        assert errs
    else:
        assert any("speed" in e for e in validate_macro_dict(d))


def test_nan_and_infinity_json_are_rejected_by_strict_parser():
    with pytest.raises(ValueError):
        parse_json_strict('{"speed": NaN}')
    data, errs = decode_and_parse(b'{"speed": Infinity}')
    assert errs and data is None


def test_duration_mode_requires_duration(sample_macro):
    d = valid_dict(sample_macro)
    d["playback"]["repeat_mode"] = "duration"
    d["playback"]["duration_ms"] = 0
    assert any("duration_ms" in e for e in validate_macro_dict(d))
    d["playback"]["duration_ms"] = 5000
    assert validate_macro_dict(d) == []


def test_start_index_bounds(sample_macro):
    d = valid_dict(sample_macro)
    d["playback"]["start_index"] = len(d["actions"]) + 1
    assert any("start_index" in e for e in validate_macro_dict(d))
    d = valid_dict(sample_macro)
    d["playback"]["start_index"] = len(d["actions"])  # 허용(실행 전 검사에서 걸림)
    assert validate_macro_dict(d) == []


def test_too_many_actions_is_rejected(sample_macro, monkeypatch):
    monkeypatch.setattr(V, "MAX_ACTIONS", 3)
    d = valid_dict(sample_macro)
    assert len(d["actions"]) > 3
    assert any("동작이 너무 많습니다" in e for e in validate_macro_dict(d))


def test_duplicate_action_ids_are_rejected(sample_macro):
    d = valid_dict(sample_macro)
    d["actions"][1]["id"] = d["actions"][0]["id"]
    assert any("중복" in e for e in validate_macro_dict(d))


def test_bad_action_id_is_rejected(sample_macro):
    d = valid_dict(sample_macro)
    d["actions"][0]["id"] = "id with space!"
    assert any(".id" in e for e in validate_macro_dict(d))


def test_action_count_mismatch_is_rejected(sample_macro):
    d = valid_dict(sample_macro)
    d["action_count"] = 99
    assert any("action_count" in e for e in validate_macro_dict(d))


def test_recording_options_validation(sample_macro):
    d = valid_dict(sample_macro)
    d["recording_options"] = {"move_interval_ms": 50, "record_mouse_move": True}
    assert validate_macro_dict(d) == []
    d = valid_dict(sample_macro)
    d["recording_options"] = {"evil_key": 1}
    assert any("recording_options" in e for e in validate_macro_dict(d))
    d = valid_dict(sample_macro)
    d["recording_options"] = {"move_interval_ms": "fast"}
    assert any("recording_options.move_interval_ms" in e for e in validate_macro_dict(d))


def test_name_and_description_limits(sample_macro):
    d = valid_dict(sample_macro)
    d["name"] = ""
    assert any("name" in e for e in validate_macro_dict(d))
    d = valid_dict(sample_macro)
    d["name"] = "x" * 200
    assert any("name" in e for e in validate_macro_dict(d))
    d = valid_dict(sample_macro)
    d["description"] = "bad\x01text"
    assert any("description" in e for e in validate_macro_dict(d))


def test_screen_resolution_bounds(sample_macro):
    d = valid_dict(sample_macro)
    d["screen_width"] = 10
    assert any("screen_width" in e for e in validate_macro_dict(d))
    d = valid_dict(sample_macro)
    d["screen_height"] = "1080"
    assert any("screen_height" in e for e in validate_macro_dict(d))


def test_decode_rejects_non_utf8_and_non_object_and_broken_json():
    data, errs = decode_and_parse(b"\xff\xfe\x00bad")
    assert data is None and errs
    data, errs = decode_and_parse(b"[1, 2, 3]")
    assert data is None and errs and "객체" in errs[0]
    data, errs = decode_and_parse(b"{not json")
    assert data is None and errs and "JSON" in errs[0]


def test_decode_rejects_oversized_bytes():
    raw = b" " * (MAX_FILE_BYTES + 1)
    data, errs = decode_and_parse(raw)
    assert data is None
    assert any("크기" in e for e in errs)


def test_utf8_bom_is_accepted(sample_macro):
    raw = b"\xef\xbb\xbf" + json.dumps(valid_dict(sample_macro), ensure_ascii=False).encode("utf-8")
    data, errs = decode_and_parse(raw)
    assert errs == [] and data is not None
    assert validate_macro_dict(data) == []


def test_validate_bytes_or_raise_raises_validation_error(sample_macro):
    d = valid_dict(sample_macro)
    d["actions"][0]["type"] = "rm -rf"
    raw = json.dumps(d).encode("utf-8")
    with pytest.raises(ValidationError) as ei:
        validate_bytes_or_raise(raw)
    assert any("지원하지 않는 동작 유형" in e for e in ei.value.errors)
    ok = validate_bytes_or_raise(json.dumps(valid_dict(sample_macro)).encode("utf-8"))
    assert ok["name"] == sample_macro.name


def test_deeply_nested_json_is_handled():
    nested = "[" * 2000 + "]" * 2000
    data, errs = decode_and_parse(nested.encode("utf-8"))
    assert data is None and errs


def test_validate_macro_object(sample_macro):
    assert V.validate_macro(sample_macro) == []
    broken = copy.deepcopy(sample_macro)
    broken.actions[0].x = -10
    assert any("actions[0].x" in e for e in V.validate_macro(broken))
