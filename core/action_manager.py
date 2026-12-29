"""동작 목록 편집 도구(추가·삭제·복사·붙여넣기·순서 변경·값 수정).

모든 함수는 동작 목록(list[Action])을 제자리에서 바꾸거나 새 값을 돌려준다.
편집 후에는 time_ms를 누적 대기시간으로 다시 계산한다.
"""
from __future__ import annotations

import copy
from typing import Any, Iterable

from models.action import Action, ActionType, KEY_ACTION_TYPES, new_id

#: 동작을 수정할 때 바꿀 수 있는 필드
EDITABLE_FIELDS = (
    "type",
    "x",
    "y",
    "button",
    "key",
    "text",
    "scroll_amount",
    "modifiers",
    "delay_ms",
    "label",
)


def _check_index(actions: list[Action], index: int) -> int:
    if index < 0:
        index += len(actions)
    if not (0 <= index < len(actions)):
        raise IndexError(f"동작 위치가 범위를 벗어났습니다: {index}")
    return index


def _normalize_indices(actions: list[Action], indices: Iterable[int]) -> list[int]:
    out = sorted({_check_index(actions, int(i)) for i in indices})
    return out


# ---------------------------------------------------------------- 추가/삭제
def add_action(actions: list[Action], action: Action, index: int | None = None) -> int:
    """동작을 index 위치에 끼워 넣는다(index가 None이면 맨 끝). 새 위치를 돌려준다."""
    if index is None:
        index = len(actions)
    index = max(0, min(len(actions), int(index)))
    if not action.id or any(a.id == action.id for a in actions):
        action.id = new_id()
    actions.insert(index, action)
    recompute_timeline(actions)
    return index


def make_wait_action(delay_ms: int, label: str = "") -> Action:
    return Action(type=ActionType.WAIT.value, delay_ms=max(0, int(delay_ms)), label=label)


def delete_indices(actions: list[Action], indices: Iterable[int]) -> int:
    """선택한 동작들을 한꺼번에 삭제한다. 삭제한 개수를 돌려준다."""
    idxs = _normalize_indices(actions, indices)
    for i in reversed(idxs):
        del actions[i]
    if idxs:
        recompute_timeline(actions)
    return len(idxs)


def duplicate_indices(actions: list[Action], indices: Iterable[int]) -> list[int]:
    """선택한 동작들을 바로 뒤에 복제한다. 새 동작들의 위치를 돌려준다."""
    idxs = _normalize_indices(actions, indices)
    new_positions: list[int] = []
    offset = 0
    for i in idxs:
        pos = i + 1 + offset
        actions.insert(pos, actions[i + offset].clone(fresh_id=True))
        new_positions.append(pos)
        offset += 1
    if idxs:
        recompute_timeline(actions)
    return new_positions


# ---------------------------------------------------------------- 복사/붙여넣기
def copy_indices(actions: list[Action], indices: Iterable[int]) -> list[dict[str, Any]]:
    """선택한 동작을 클립보드용 dict 목록으로 복사한다."""
    idxs = _normalize_indices(actions, indices)
    return [copy.deepcopy(actions[i].to_dict()) for i in idxs]


def paste_actions(actions: list[Action], clipboard: list[dict[str, Any]], index: int | None = None) -> list[int]:
    """클립보드의 동작을 index 위치(없으면 맨 끝)에 붙여넣는다. 새 ID를 부여한다."""
    if index is None:
        index = len(actions)
    index = max(0, min(len(actions), int(index)))
    pasted: list[int] = []
    existing = {a.id for a in actions}
    for item in clipboard or []:
        if not isinstance(item, dict) or "type" not in item:
            continue
        try:
            act = Action.from_dict(item)
        except Exception:
            continue
        act.id = new_id()
        while act.id in existing:
            act.id = new_id()
        existing.add(act.id)
        pos = index + len(pasted)
        actions.insert(pos, act)
        pasted.append(pos)
    if pasted:
        recompute_timeline(actions)
    return pasted


# ---------------------------------------------------------------- 순서 변경
def move_up(actions: list[Action], indices: Iterable[int]) -> list[int]:
    """선택한 동작들을 한 칸 위로 옮긴다. 바뀐 선택 위치를 돌려준다."""
    sel = set(_normalize_indices(actions, indices))
    result: list[int] = []
    for i in sorted(sel):
        if i > 0 and (i - 1) not in sel:
            actions[i - 1], actions[i] = actions[i], actions[i - 1]
            sel.discard(i)
            sel.add(i - 1)
            result.append(i - 1)
        else:
            result.append(i)
    recompute_timeline(actions)
    return sorted(result)


def move_down(actions: list[Action], indices: Iterable[int]) -> list[int]:
    """선택한 동작들을 한 칸 아래로 옮긴다. 바뀐 선택 위치를 돌려준다."""
    sel = set(_normalize_indices(actions, indices))
    result: list[int] = []
    n = len(actions)
    for i in sorted(sel, reverse=True):
        if i < n - 1 and (i + 1) not in sel:
            actions[i + 1], actions[i] = actions[i], actions[i + 1]
            sel.discard(i)
            sel.add(i + 1)
            result.append(i + 1)
        else:
            result.append(i)
    recompute_timeline(actions)
    return sorted(result)


def move_to(actions: list[Action], indices: Iterable[int], target_index: int) -> list[int]:
    """선택한 동작들을 target_index 위치(그 위치에 있던 동작 앞)로 옮긴다."""
    idxs = _normalize_indices(actions, indices)
    if not idxs:
        return []
    target_index = max(0, min(len(actions), int(target_index)))
    picked = [actions[i] for i in idxs]
    # target_index가 선택 범위 안이면 변화 없음
    if idxs[0] <= target_index <= idxs[-1] + 1:
        return idxs
    remaining = [a for i, a in enumerate(actions) if i not in set(idxs)]
    removed_before = sum(1 for i in idxs if i < target_index)
    insert_at = target_index - removed_before
    actions[:] = remaining[:insert_at] + picked + remaining[insert_at:]
    recompute_timeline(actions)
    return list(range(insert_at, insert_at + len(picked)))


# ---------------------------------------------------------------- 값 수정
def update_action(actions: list[Action], index: int, **changes: Any) -> Action:
    """한 동작의 필드를 바꾼다(허용된 필드만)."""
    i = _check_index(actions, index)
    act = actions[i]
    for key, value in changes.items():
        if key not in EDITABLE_FIELDS:
            raise KeyError(f"수정할 수 없는 항목입니다: {key}")
        if key == "delay_ms":
            value = max(0, int(value))
        if key == "modifiers":
            value = list(value or [])
        setattr(act, key, value)
    if "delay_ms" in changes:
        recompute_timeline(actions)
    return act


def rename_action(actions: list[Action], index: int, label: str) -> Action:
    return update_action(actions, index, label=str(label or "")[:100])


def set_coordinates(actions: list[Action], indices: Iterable[int], *, x: int | None = None, y: int | None = None) -> int:
    """선택한 동작들의 X 또는 Y 좌표를 일괄 변경한다."""
    idxs = _normalize_indices(actions, indices)
    for i in idxs:
        if x is not None:
            actions[i].x = int(x)
        if y is not None:
            actions[i].y = int(y)
    return len(idxs)


def set_delay(actions: list[Action], indices: Iterable[int], delay_ms: int) -> int:
    """선택한 동작들의 대기시간을 일괄 변경한다."""
    idxs = _normalize_indices(actions, indices)
    for i in idxs:
        actions[i].delay_ms = max(0, int(delay_ms))
    recompute_timeline(actions)
    return len(idxs)


def set_key(actions: list[Action], index: int, key: str, modifiers: list[str] | None = None,
            *, char: str | None = None, text: str | None = None) -> Action:
    """키/텍스트 동작의 입력 내용을 바꾼다."""
    i = _check_index(actions, index)
    act = actions[i]
    if act.type == ActionType.KEY_TYPE.value:
        act.text = text if text is not None else (char or key)
    elif act.type in {t.value for t in KEY_ACTION_TYPES}:
        act.key = key
        act.modifiers = list(modifiers or [])
    else:
        raise ValueError("키를 바꿀 수 없는 동작 유형입니다.")
    return act


# ---------------------------------------------------------------- 시간 재계산
def recompute_timeline(actions: list[Action]) -> None:
    """delay_ms를 누적해 각 동작의 time_ms를 다시 계산한다."""
    t = 0
    for i, a in enumerate(actions):
        a.time_ms = t
        t += max(0, int(a.delay_ms))


def total_duration_ms(actions: list[Action]) -> int:
    """동작 전체를 한 번 실행하는 데 걸리는 시간(ms)."""
    return sum(max(0, int(a.delay_ms)) for a in actions)


def ensure_unique_ids(actions: list[Action]) -> None:
    seen: set[str] = set()
    for a in actions:
        if not a.id or a.id in seen:
            a.id = new_id()
            while a.id in seen:
                a.id = new_id()
        seen.add(a.id)


def split_indices_for_range(actions: list[Action], start: int, end: int) -> list[int]:
    """start~end(포함) 범위의 인덱스 목록."""
    start = max(0, min(len(actions) - 1, int(start)))
    end = max(start, min(len(actions) - 1, int(end)))
    return list(range(start, end + 1)) if actions else []
