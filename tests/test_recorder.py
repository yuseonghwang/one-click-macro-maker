"""녹화기 테스트(마우스·키보드 → 동작 목록 정리)."""
from __future__ import annotations

import pytest

from core.keyboard_recorder import compose_hangul
from core.recorder import Recorder
from models.action import ActionType
from models.config import RecordingOptions


def make_recorder(**opt_kwargs) -> Recorder:
    opts = RecordingOptions(**opt_kwargs) if opt_kwargs else RecordingOptions()
    return Recorder(opts, screen_size=(1920, 1080), start_time=0.0, clock=lambda: 0.0)


def types(actions) -> list[str]:
    return [a.type for a in actions]


# ------------------------------------------------------------------ 마우스 이동
def test_move_filter_uses_interval_and_distance():
    r = make_recorder(move_interval_ms=50, min_move_distance_px=5)
    r.on_mouse_move(100, 100, 0.00)   # 기록
    r.on_mouse_move(103, 100, 0.06)   # 거리 3px < 5px → 무시
    r.on_mouse_move(110, 100, 0.10)   # 거리 10px, 간격 100ms → 기록
    r.on_mouse_move(115, 100, 0.12)   # 간격 20ms < 50ms → 무시
    r.on_mouse_move(130, 100, 0.20)   # 기록
    res = r.finalize()
    assert types(res.actions) == ["move", "move", "move"]
    assert [(a.x, a.y) for a in res.actions] == [(100, 100), (110, 100), (130, 100)]


def test_clicks_only_ignores_moves():
    r = make_recorder(clicks_only=True)
    r.on_mouse_move(100, 100, 0.0)
    r.on_mouse_move(200, 200, 0.5)
    r.on_mouse_click(200, 200, "left", True, 0.6)
    r.on_mouse_click(200, 200, "left", False, 0.65)
    res = r.finalize()
    assert types(res.actions) == ["click"]


def test_record_mouse_move_disabled():
    r = make_recorder(record_mouse_move=False)
    r.on_mouse_move(10, 10, 0.0)
    r.on_mouse_click(10, 10, "left", True, 0.1)
    r.on_mouse_click(10, 10, "left", False, 0.12)
    assert types(r.finalize().actions) == ["click"]


# ------------------------------------------------------------------ 클릭·더블클릭
def test_quick_press_release_becomes_click():
    r = make_recorder()
    r.on_mouse_click(300, 400, "left", True, 0.10)
    r.on_mouse_click(300, 400, "left", False, 0.18)
    acts = r.finalize().actions
    assert types(acts) == ["click"]
    a = acts[0]
    assert (a.x, a.y, a.button) == (300, 400, "left")
    assert a.time_ms == 100


def test_long_press_becomes_down_and_up():
    r = make_recorder()
    r.on_mouse_click(300, 400, "right", True, 0.10)
    r.on_mouse_click(300, 400, "right", False, 0.90)  # 800ms 누름
    acts = r.finalize().actions
    assert types(acts) == ["mouse_down", "mouse_up"]
    assert acts[0].time_ms == 100
    assert acts[1].time_ms == 900
    assert acts[1].delay_ms == 800
    assert acts[0].button == "right"


def test_drag_press_move_release_is_not_click():
    r = make_recorder(min_move_distance_px=0, move_interval_ms=0)
    r.on_mouse_click(100, 100, "left", True, 0.10)
    r.on_mouse_move(160, 100, 0.20)
    r.on_mouse_click(160, 100, "left", False, 0.30)  # 누른 채로 이동 → 놓기
    acts = r.finalize().actions
    assert types(acts) == ["mouse_down", "move", "mouse_up"]
    assert acts[1].x == 160


def test_double_click_detection():
    r = make_recorder()
    for t0 in (0.10, 0.35):
        r.on_mouse_click(500, 500, "left", True, t0)
        r.on_mouse_click(500, 500, "left", False, t0 + 0.05)
    acts = r.finalize().actions
    assert types(acts) == ["double_click"]
    assert acts[0].time_ms == 100


def test_two_slow_clicks_stay_clicks():
    r = make_recorder()
    for t0 in (0.10, 0.90):  # 간격 800ms > 500ms
        r.on_mouse_click(500, 500, "left", True, t0)
        r.on_mouse_click(500, 500, "left", False, t0 + 0.05)
    assert types(r.finalize().actions) == ["click", "click"]


def test_double_click_broken_by_other_action_between():
    r = make_recorder()
    r.on_mouse_click(500, 500, "left", True, 0.10)
    r.on_mouse_click(500, 500, "left", False, 0.15)
    r.on_mouse_scroll(500, 500, 0, -1, 0.20)  # 사이에 다른 동작
    r.on_mouse_click(500, 500, "left", True, 0.30)
    r.on_mouse_click(500, 500, "left", False, 0.35)
    acts = r.finalize().actions
    assert types(acts) == ["click", "scroll", "click"]


def test_release_without_press_records_mouse_up():
    r = make_recorder()
    r.on_mouse_click(10, 20, "middle", False, 0.5)
    acts = r.finalize().actions
    assert types(acts) == ["mouse_up"]
    assert acts[0].button == "middle"


def test_press_without_release_records_mouse_down_at_finalize():
    r = make_recorder()
    r.on_mouse_click(50, 60, "left", True, 0.20)
    acts = r.finalize().actions
    assert types(acts) == ["mouse_down"]
    assert acts[0].time_ms == 200


# ------------------------------------------------------------------ 휠
def test_scroll_records_amount_and_ignores_zero():
    r = make_recorder()
    r.on_mouse_scroll(400, 300, 0, -2, 0.1)
    r.on_mouse_scroll(400, 300, 0, 0, 0.2)
    r.on_mouse_scroll(400, 300, 0, 3, 0.3)
    acts = r.finalize().actions
    assert types(acts) == ["scroll", "scroll"]
    assert [a.scroll_amount for a in acts] == [-2, 3]
    assert (acts[0].x, acts[0].y) == (400, 300)


# ------------------------------------------------------------------ 지연시간
def test_delay_and_time_are_computed_from_event_times():
    r = make_recorder()
    r.on_mouse_click(100, 100, "left", True, 0.50)
    r.on_mouse_click(100, 100, "left", False, 0.55)
    r.on_mouse_click(200, 200, "left", True, 1.20)
    r.on_mouse_click(200, 200, "left", False, 1.25)
    acts = r.finalize().actions
    assert types(acts) == ["click", "click"]
    assert acts[0].time_ms == 500 and acts[0].delay_ms == 0
    assert acts[1].time_ms == 1200 and acts[1].delay_ms == 700


def test_duplicate_consecutive_moves_are_removed():
    r = make_recorder(move_interval_ms=0, min_move_distance_px=0)
    r.on_mouse_move(10, 10, 0.0)
    r.on_mouse_move(10, 10, 0.1)
    r.on_mouse_move(20, 10, 0.2)
    acts = r.finalize().actions
    assert [(a.x, a.y) for a in acts] == [(10, 10), (20, 10)]


def test_max_recorded_delay_is_clamped():
    r = make_recorder(max_recorded_delay_ms=1000)
    r.on_mouse_click(1, 1, "left", True, 0.1)
    r.on_mouse_click(1, 1, "left", False, 0.12)
    r.on_mouse_click(2, 2, "left", True, 5.0)
    r.on_mouse_click(2, 2, "left", False, 5.05)
    acts = r.finalize().actions
    assert acts[1].delay_ms == 1000


def test_finalize_is_idempotent_and_ignores_late_events():
    r = make_recorder()
    r.on_mouse_click(10, 10, "left", True, 0.1)
    r.on_mouse_click(10, 10, "left", False, 0.15)
    first = r.finalize()
    assert r.is_recording is False
    r.on_mouse_click(20, 20, "left", True, 1.0)
    r.on_mouse_click(20, 20, "left", False, 1.05)
    second = r.finalize()
    assert first is second
    assert len(second.actions) == 1


def test_empty_recording_has_no_actions():
    res = make_recorder().finalize()
    assert res.actions == []
    assert res.duration_ms == 0


# ------------------------------------------------------------------ 키보드
def test_keyboard_ctrl_c_recorded_as_down_up_sequence():
    r = make_recorder()
    r.on_key("ctrl", True, t=0.10)
    r.on_key("c", True, char="c", t=0.12)
    r.on_key("c", False, char="c", t=0.18)
    r.on_key("ctrl", False, t=0.25)
    acts = r.finalize().actions
    assert types(acts) == ["key_down", "key_down", "key_up", "key_up"]
    assert [a.key for a in acts] == ["ctrl", "c", "c", "ctrl"]
    assert acts[1].modifiers == ["ctrl"]
    assert acts[2].time_ms == 180
    assert acts[3].time_ms == 250


def test_key_press_mode_when_key_release_disabled():
    r = make_recorder(record_key_release=False)
    r.on_key("ctrl", True, t=0.10)
    r.on_key("v", True, char="v", t=0.12)
    r.on_key("v", False, char="v", t=0.15)
    r.on_key("ctrl", False, t=0.2)
    acts = r.finalize().actions
    assert types(acts) == ["key_press"]
    assert acts[0].key == "v"
    assert acts[0].modifiers == ["ctrl"]


def test_special_key_tap_is_recorded_once_per_auto_repeat():
    r = make_recorder()
    r.on_key("enter", True, t=0.1)
    r.on_key("enter", True, t=0.15)   # 키를 누르고 있어 반복된 press → 무시
    r.on_key("enter", False, t=0.3)
    acts = r.finalize().actions
    assert types(acts) == ["key_down", "key_up"]
    assert acts[0].key == "enter" and acts[1].key == "enter"


def test_typed_text_is_merged_into_one_action():
    r = make_recorder()
    for i, ch in enumerate("hello"):
        t = 0.1 + i * 0.05
        r.on_key(ch, True, char=ch, t=t)
        r.on_key(ch, False, char=ch, t=t + 0.02)
    acts = r.finalize().actions
    assert types(acts) == ["key_type"]
    assert acts[0].text == "hello"
    assert acts[0].time_ms == 100


def test_typed_text_without_merge_produces_key_press():
    r = make_recorder(merge_typed_text=False, record_key_release=False)
    for ch in "ab":
        r.on_key(ch, True, char=ch, t=0.1)
        r.on_key(ch, False, char=ch, t=0.12)
    acts = r.finalize().actions
    assert types(acts) == ["key_press", "key_press"]
    assert [a.key for a in acts] == ["a", "b"]


def test_uppercase_char_preserves_case_without_shift_modifier():
    r = make_recorder()
    r.on_key("shift", True, t=0.0)
    r.on_key("A", True, char="A", t=0.05)
    r.on_key("A", False, char="A", t=0.08)
    r.on_key("shift", False, t=0.1)
    acts = r.finalize().actions
    assert types(acts) == ["key_type"]
    assert acts[0].text == "A"


def test_typed_text_split_by_long_pause():
    r = make_recorder()
    r.on_key("a", True, char="a", t=0.1)
    r.on_key("a", False, char="a", t=0.12)
    r.on_key("b", True, char="b", t=2.0)   # 1.88초 쉼 > 1.5초
    r.on_key("b", False, char="b", t=2.02)
    acts = r.finalize().actions
    assert types(acts) == ["key_type", "key_type"]
    assert [a.text for a in acts] == ["a", "b"]


def test_typed_text_split_by_mouse_click_is_ordered():
    r = make_recorder()
    r.on_key("a", True, char="a", t=0.10)
    r.on_key("a", False, char="a", t=0.12)
    r.on_key("b", True, char="b", t=0.14)
    r.on_key("b", False, char="b", t=0.16)
    r.on_mouse_click(50, 50, "left", True, 0.20)
    r.on_mouse_click(50, 50, "left", False, 0.22)
    r.on_key("c", True, char="c", t=0.30)
    r.on_key("c", False, char="c", t=0.32)
    acts = r.finalize().actions
    assert types(acts) == ["key_type", "click", "key_type"]
    assert [a.text for a in acts if a.type == "key_type"] == ["ab", "c"]


def test_typed_hangul_jamo_is_composed():
    r = make_recorder()
    t = 0.0
    for jamo in "ㅇㅏㄴㄴㅕㅇ":
        r.on_key(jamo, True, char=jamo, t=t)
        r.on_key(jamo, False, char=jamo, t=t + 0.02)
        t += 0.05
    acts = r.finalize().actions
    assert types(acts) == ["key_type"]
    assert acts[0].text == "안녕"


def test_excluded_keys_are_not_recorded():
    r = Recorder(
        RecordingOptions(), screen_size=(1920, 1080), start_time=0.0, clock=lambda: 0.0,
        excluded_keys=["f7", "capslock"],
    )
    r.on_key("f7", True, t=0.1)
    r.on_key("f7", False, t=0.2)
    r.on_key("capslock", True, t=0.3)
    r.on_key("capslock", False, t=0.4)
    r.on_key("enter", True, t=0.5)
    r.on_key("enter", False, t=0.6)
    acts = r.finalize().actions
    assert [a.key for a in acts] == ["enter", "enter"]


def test_keyboard_recording_can_be_disabled():
    r = make_recorder(record_keyboard=False)
    r.on_key("enter", True, t=0.1)
    r.on_key("enter", False, t=0.2)
    assert r.finalize().actions == []


# ------------------------------------------------------------------ 민감정보 보호
def test_privacy_pause_ignores_events_and_removes_paused_time():
    r = make_recorder()
    r.on_mouse_click(10, 10, "left", True, 0.10)
    r.on_mouse_click(10, 10, "left", False, 0.15)
    assert r.set_privacy_pause(True, t=0.5) is True
    assert r.privacy_paused is True
    r.on_key("p", True, char="p", t=0.7)      # 일시 중지 중 → 무시
    r.on_mouse_click(99, 99, "left", True, 0.8)
    r.on_mouse_click(99, 99, "left", False, 0.85)
    assert r.set_privacy_pause(False, t=1.5) is False
    r.on_mouse_click(20, 20, "left", True, 1.60)   # 실제 경과 1.5초 → 조정 후 0.6초
    r.on_mouse_click(20, 20, "left", False, 1.65)
    acts = r.finalize().actions
    assert types(acts) == ["click", "click"]
    assert acts[1].time_ms == 600
    assert acts[1].delay_ms == 600 - 100


def test_privacy_toggle_returns_new_state():
    r = make_recorder()
    assert r.toggle_privacy_pause(t=0.1) is True
    assert r.toggle_privacy_pause(t=0.2) is False
    assert r.privacy_paused is False


# ------------------------------------------------------------------ 결과
def test_recording_result_to_macro_carries_resolution_and_options():
    opts = RecordingOptions(move_interval_ms=80)
    r = Recorder(opts, screen_size=(2560, 1440), start_time=0.0, clock=lambda: 0.0)
    r.on_mouse_click(10, 10, "left", True, 0.1)
    r.on_mouse_click(10, 10, "left", False, 0.15)
    res = r.finalize()
    macro = res.to_macro(name="녹화 테스트")
    assert macro.name == "녹화 테스트"
    assert macro.resolution == (2560, 1440)
    assert macro.recording_options["move_interval_ms"] == 80
    assert len(macro.actions) == 1
    assert res.duration_ms >= 100


def test_elapsed_ms_excludes_privacy_pause():
    now = {"t": 0.0}
    r = Recorder(RecordingOptions(), start_time=0.0, clock=lambda: now["t"])
    now["t"] = 1.0
    r.set_privacy_pause(True)
    now["t"] = 3.0
    r.set_privacy_pause(False)
    now["t"] = 4.0
    assert r.elapsed_ms() == 2000


# ------------------------------------------------------------------ 한글 조합
@pytest.mark.parametrize(
    "jamo, expected",
    [
        ("ㅎㅏㄴㄱㅡㄹ", "한글"),
        ("ㅇㅏㄴㄴㅕㅇ", "안녕"),
        ("ㄱㅏㅂㅅㅇㅣ", "값이"),
        ("ㄷㅏㄹㄱㅇㅣ", "닭이"),
        ("ㅋㅋ", "ㅋㅋ"),
        ("abc", "abc"),
        ("ㅎㅏㄴ a", "한 a"),
        ("ㅇㅣㄹㄱㅣ", "일기"),
        ("ㅅㅏㄹㅁ", "삶"),
        ("", ""),
    ],
)
def test_compose_hangul(jamo, expected):
    assert compose_hangul(jamo) == expected
