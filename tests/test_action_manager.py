"""동작 편집 도구 테스트."""
from __future__ import annotations

import pytest

from core import action_manager as am
from models.action import Action, ActionType


def make_list() -> list[Action]:
    return [
        Action(type=ActionType.CLICK.value, x=1, y=1, delay_ms=100),
        Action(type=ActionType.MOVE.value, x=2, y=2, delay_ms=200),
        Action(type=ActionType.KEY_PRESS.value, key="enter", delay_ms=300),
        Action(type=ActionType.KEY_TYPE.value, text="abc", delay_ms=400),
    ]


def test_add_action_at_index_and_end():
    acts = make_list()
    new = Action(type=ActionType.SCROLL.value, x=5, y=5, scroll_amount=-1, delay_ms=50)
    pos = am.add_action(acts, new, 1)
    assert pos == 1
    assert [a.type for a in acts][:3] == ["click", "scroll", "move"]
    assert acts[2].time_ms == 150      # 100 + 50
    pos2 = am.add_action(acts, Action(type=ActionType.WAIT.value, delay_ms=10))
    assert pos2 == len(acts) - 1


def test_add_action_dedupes_id():
    acts = make_list()
    dup = acts[0].clone(fresh_id=False)
    am.add_action(acts, dup)
    assert len({a.id for a in acts}) == len(acts)


def test_make_wait_action():
    a = am.make_wait_action(500)
    assert a.type == "wait" and a.delay_ms == 500


def test_delete_indices_bulk_and_timeline_recomputed():
    acts = make_list()
    removed = am.delete_indices(acts, [0, 2])
    assert removed == 2
    assert [a.type for a in acts] == ["move", "key_type"]
    assert acts[0].time_ms == 0
    assert acts[1].time_ms == 200


def test_delete_indices_out_of_range_raises():
    with pytest.raises(IndexError):
        am.delete_indices(make_list(), [10])


def test_duplicate_indices_inserts_after_with_new_ids():
    acts = make_list()
    new_pos = am.duplicate_indices(acts, [1])
    assert new_pos == [2]
    assert len(acts) == 5
    assert acts[2].type == "move"
    assert acts[2].id != acts[1].id
    assert acts[2].x == 2
    assert acts[2].delay_ms == 200


def test_copy_and_paste_with_fresh_ids_and_index():
    acts = make_list()
    clip = am.copy_indices(acts, [0, 3])
    assert len(clip) == 2
    pasted = am.paste_actions(acts, clip, 1)
    assert pasted == [1, 2]
    assert len(acts) == 6
    ids = [a.id for a in acts]
    assert len(set(ids)) == 6
    assert acts[1].type == "click" and acts[2].type == "key_type"
    # 원본 클립보드는 붙여넣어도 바뀌지 않는다
    assert clip[0]["type"] == "click"


def test_paste_skips_invalid_items():
    acts = make_list()
    pasted = am.paste_actions(acts, [{"no_type": 1}, {"type": "wait", "delay_ms": 5}, "junk"], None)
    assert pasted == [4]


def test_move_up_and_down_single():
    acts = make_list()
    sel = am.move_up(acts, [2])
    assert sel == [1]
    assert [a.type for a in acts] == ["click", "key_press", "move", "key_type"]
    sel = am.move_down(acts, [1])
    assert sel == [2]
    assert [a.type for a in acts] == ["click", "move", "key_press", "key_type"]
    # 맨 위에서 위로 / 맨 아래에서 아래로는 그대로
    assert am.move_up(acts, [0]) == [0]
    assert am.move_down(acts, [3]) == [3]


def test_move_up_multi_selection_keeps_order():
    acts = make_list()
    sel = am.move_up(acts, [2, 3])
    assert sel == [1, 2]
    assert [a.type for a in acts] == ["click", "key_press", "key_type", "move"]


def test_move_down_multi_selection_keeps_order():
    acts = make_list()
    sel = am.move_down(acts, [0, 1])
    assert sel == [1, 2]
    assert [a.type for a in acts] == ["key_press", "click", "move", "key_type"]


def test_move_to_reorders():
    acts = make_list()
    sel = am.move_to(acts, [0], 3)   # 0번을 3번 앞으로
    assert sel == [2]
    assert [a.type for a in acts] == ["move", "key_press", "click", "key_type"]
    # 선택 범위 안의 위치는 변화 없음
    assert am.move_to(acts, [1], 2) == [1]


def test_update_action_fields_and_unknown_field():
    acts = make_list()
    a = am.update_action(acts, 0, x=50, y=60, delay_ms=250, label="버튼")
    assert (a.x, a.y, a.delay_ms, a.label) == (50, 60, 250, "버튼")
    assert acts[1].time_ms == 250
    with pytest.raises(KeyError):
        am.update_action(acts, 0, id="hack")


def test_rename_action_and_limit():
    acts = make_list()
    a = am.rename_action(acts, 1, "이름")
    assert a.label == "이름"
    long_label = am.rename_action(acts, 1, "가" * 300)
    assert len(long_label.label) <= 100


def test_set_coordinates_and_delay_bulk():
    acts = make_list()
    n = am.set_coordinates(acts, [0, 1], x=33)
    assert n == 2
    assert (acts[0].x, acts[1].x) == (33, 33)
    am.set_delay(acts, [0, 1, 2, 3], 100)
    assert [a.time_ms for a in acts] == [0, 100, 200, 300]


def test_set_key_for_key_and_text_actions():
    acts = make_list()
    a = am.set_key(acts, 2, "s", ["ctrl"])
    assert a.key == "s" and a.modifiers == ["ctrl"]
    am.set_key(acts, 3, "", text="새 텍스트")
    assert acts[3].text == "새 텍스트"
    with pytest.raises(ValueError):
        am.set_key(acts, 0, "a")


def test_recompute_timeline_and_total_duration():
    acts = make_list()
    am.recompute_timeline(acts)
    assert [a.time_ms for a in acts] == [0, 100, 300, 600]
    assert am.total_duration_ms(acts) == 1000


def test_ensure_unique_ids():
    acts = make_list()
    acts[1].id = acts[0].id
    acts[2].id = ""
    am.ensure_unique_ids(acts)
    assert len({a.id for a in acts}) == 4
    assert all(a.id for a in acts)


def test_split_indices_for_range():
    acts = make_list()
    assert am.split_indices_for_range(acts, 1, 2) == [1, 2]
    assert am.split_indices_for_range(acts, -5, 99) == [0, 1, 2, 3]
    assert am.split_indices_for_range([], 0, 3) == []
