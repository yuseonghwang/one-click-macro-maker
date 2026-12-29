"""실행 안전장치 테스트."""
from __future__ import annotations

from core.safety_manager import MAX_INFINITE_ITERATIONS, SafetyIssue, SafetyManager
from models.action import Action, ActionType
from models.macro import Macro, PlaybackOptions, RepeatMode


def test_empty_actions_is_blocking_error():
    issues = SafetyManager().check_actions([])
    assert len(issues) == 1
    assert issues[0].level == "error" and issues[0].code == "empty"
    assert SafetyManager.has_blocking(issues)


def test_off_screen_coordinate_is_warning():
    acts = [Action(type=ActionType.CLICK.value, x=2500, y=500)]
    issues = SafetyManager().check_actions(acts, screen_size=(1920, 1080))
    assert any(i.code == "off_screen" and i.level == "warning" for i in issues)
    assert not SafetyManager.has_blocking(issues)


def test_negative_or_huge_coordinate_is_error():
    acts = [Action(type=ActionType.CLICK.value, x=-1, y=10), Action(type=ActionType.MOVE.value, x=99999, y=1)]
    issues = SafetyManager().check_actions(acts, screen_size=(1920, 1080))
    bad = [i for i in issues if i.code == "bad_coord"]
    assert len(bad) == 2 and all(i.level == "error" for i in bad)


def test_missing_coord_key_and_text_errors():
    acts = [
        Action(type=ActionType.CLICK.value, x=None, y=None),
        Action(type=ActionType.KEY_PRESS.value, key=None),
        Action(type=ActionType.KEY_TYPE.value, text=""),
    ]
    codes = {i.code for i in SafetyManager().check_actions(acts, screen_size=(1920, 1080))}
    assert codes == {"missing_coord", "missing_key", "empty_text"}


def test_unknown_action_type_error():
    acts = [Action(type="bogus")]
    issues = SafetyManager().check_actions(acts, screen_size=(1920, 1080))
    assert any(i.code == "unknown_type" and i.level == "error" for i in issues)


def test_long_delay_is_info():
    acts = [Action(type=ActionType.WAIT.value, delay_ms=90_000)]
    issues = SafetyManager().check_actions(acts, screen_size=(1920, 1080))
    assert any(i.code == "long_delay" and i.level == "info" for i in issues)


def test_many_actions_warning():
    acts = [Action(type=ActionType.WAIT.value, delay_ms=1) for _ in range(5001)]
    issues = SafetyManager().check_actions(acts, screen_size=(1920, 1080))
    assert any(i.code == "many_actions" and i.level == "warning" for i in issues)


def test_infinite_repeat_warns_with_safety_limit():
    issues = SafetyManager().check_options(PlaybackOptions(repeat_mode=RepeatMode.INFINITE.value), 3)
    inf = [i for i in issues if i.code == "infinite"]
    assert len(inf) == 1 and inf[0].level == "warning"
    assert f"{MAX_INFINITE_ITERATIONS:,}" in inf[0].message


def test_many_repeat_count_warning():
    issues = SafetyManager().check_options(PlaybackOptions(repeat_mode="count", repeat_count=500), 3)
    assert any(i.code == "many_repeat" and i.level == "warning" for i in issues)
    ok = SafetyManager().check_options(PlaybackOptions(repeat_mode="count", repeat_count=10), 3)
    assert not any(i.code == "many_repeat" for i in ok)


def test_duration_mode_validation_and_warning():
    sm = SafetyManager()
    short = sm.check_options(PlaybackOptions(repeat_mode="duration", duration_ms=50), 3)
    assert any(i.code == "bad_duration" and i.level == "error" for i in short)
    long = sm.check_options(PlaybackOptions(repeat_mode="duration", duration_ms=3 * 3600 * 1000), 3)
    assert any(i.code == "long_duration" and i.level == "warning" for i in long)
    good = sm.check_options(PlaybackOptions(repeat_mode="duration", duration_ms=10_000), 3)
    assert good == []


def test_speed_and_interval_infos():
    sm = SafetyManager()
    fast = sm.check_options(PlaybackOptions(speed=4.0), 3)
    assert any(i.code == "fast_speed" and i.level == "info" for i in fast)
    slow = sm.check_options(PlaybackOptions(speed=0.25), 3)
    assert any(i.code == "slow_speed" for i in slow)
    long_interval = sm.check_options(PlaybackOptions(repeat_interval_ms=30 * 60 * 1000), 3)
    assert any(i.code == "long_interval" for i in long_interval)


def test_start_index_bounds_in_options():
    sm = SafetyManager()
    bad = sm.check_options(PlaybackOptions(start_index=5), action_count=3)
    assert any(i.code == "bad_start_index" and i.level == "error" for i in bad)
    some = sm.check_options(PlaybackOptions(start_index=1), action_count=3)
    assert any(i.code == "start_index" and i.level == "info" for i in some)


def test_bad_repeat_mode_is_error():
    issues = SafetyManager().check_options(PlaybackOptions(repeat_mode="weird"), 3)
    assert any(i.code == "bad_mode" and i.level == "error" for i in issues)


def test_check_macro_reports_resolution_difference_first(sample_macro):
    sm = SafetyManager()
    issues = sm.check_macro(sample_macro, current_resolution=(2560, 1440))
    assert issues[0].code == "resolution" and issues[0].level == "warning"
    assert "1920×1080" in issues[0].message and "2560×1440" in issues[0].message
    # 해상도가 같으면 경고 없음
    same = sm.check_macro(sample_macro, current_resolution=(1920, 1080))
    assert not any(i.code == "resolution" for i in same)


def test_check_macro_uses_current_resolution_for_off_screen(sample_macro):
    # 1920x1080용 좌표(120,220)는 1280x720 화면에서도 안이므로 경고 없음
    sm = SafetyManager()
    issues = sm.check_macro(sample_macro, current_resolution=(1280, 720), options=PlaybackOptions())
    assert not any(i.code == "off_screen" for i in issues)


def test_helpers_classify_issues():
    issues = [
        SafetyIssue("error", "a", "e"),
        SafetyIssue("warning", "b", "w"),
        SafetyIssue("info", "c", "i"),
    ]
    assert len(SafetyManager.errors(issues)) == 1
    assert len(SafetyManager.warnings(issues)) == 1
    assert len(SafetyManager.infos(issues)) == 1
    assert SafetyManager.has_blocking(issues) is True
    assert SafetyManager.needs_confirmation(issues) is True
    assert SafetyManager.has_blocking([SafetyIssue("info", "x", "i")]) is False
    assert SafetyManager.needs_confirmation([SafetyIssue("info", "x", "i")]) is False


def test_check_macro_with_macro_object(sample_macro):
    macro = Macro(name="m", actions=sample_macro.actions, playback=PlaybackOptions())
    issues = SafetyManager().check_macro(macro, current_resolution=macro.resolution)
    assert issues == []
