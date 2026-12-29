"""해상도 보정 테스트."""
from __future__ import annotations

import pytest

from core.resolution import (
    Resolution,
    needs_scaling,
    scale_actions,
    scale_point,
    scaling_preview,
)
from models.action import Action, ActionType


def test_resolution_validation():
    r = Resolution(1920, 1080)
    assert r.as_tuple() == (1920, 1080)
    assert str(r) == "1920×1080"
    with pytest.raises(ValueError):
        Resolution(0, 100)


def test_needs_scaling():
    assert needs_scaling((1920, 1080), (1920, 1080)) is False
    assert needs_scaling((1920, 1080), (1921, 1080)) is False   # 2px 이하 허용
    assert needs_scaling((1920, 1080), (2560, 1440)) is True
    assert needs_scaling((1920, 1080), (1366, 768)) is True
    assert needs_scaling(Resolution(1920, 1080), Resolution.from_tuple((3840, 2160))) is True


def test_scale_point_scales_proportionally():
    assert scale_point(960, 540, (1920, 1080), (3840, 2160)) == (1920, 1080)
    assert scale_point(960, 540, (1920, 1080), (1280, 720)) == (640, 360)
    assert scale_point(0, 0, (1920, 1080), (2560, 1440)) == (0, 0)


def test_scale_point_clamps_into_screen():
    assert scale_point(2000, 1200, (1920, 1080), (1280, 720)) == (1279, 719)
    assert scale_point(-5, -5, (1920, 1080), (1280, 720)) == (0, 0)


def test_scale_actions_only_changes_coordinates():
    acts = [
        Action(type=ActionType.MOVE.value, x=960, y=540, delay_ms=10),
        Action(type=ActionType.CLICK.value, x=960, y=540, delay_ms=20),
        Action(type=ActionType.KEY_PRESS.value, key="enter", delay_ms=30),
        Action(type=ActionType.KEY_TYPE.value, text="abc", delay_ms=40),
    ]
    out = scale_actions(acts, (1920, 1080), (1280, 720))
    assert (out[0].x, out[0].y) == (640, 360)
    assert (out[1].x, out[1].y) == (640, 360)
    assert out[2].key == "enter" and out[2].x is None
    assert out[3].text == "abc"
    # 원본은 그대로
    assert (acts[0].x, acts[0].y) == (960, 540)


def test_scale_actions_returns_copy_when_same_resolution():
    acts = [Action(type=ActionType.CLICK.value, x=10, y=20)]
    out = scale_actions(acts, (1920, 1080), (1920, 1080))
    assert out is not acts
    assert out[0] is not acts[0]
    assert (out[0].x, out[0].y) == (10, 20)


def test_scaling_preview_rows():
    acts = [
        Action(type=ActionType.MOVE.value, x=960, y=540),
        Action(type=ActionType.CLICK.value, x=960, y=540),
        Action(type=ActionType.KEY_PRESS.value, key="a"),
    ]
    rows = scaling_preview(acts, (1920, 1080), (2560, 1440))
    assert len(rows) == 2
    assert rows[0]["index"] == 0 and rows[0]["before"] == (960, 540)
    assert rows[0]["after"] == (1280, 720)
    assert rows[0]["changed"] is True
    assert rows[1]["type_label"] == "마우스 클릭"


def test_scaling_preview_limit():
    acts = [Action(type=ActionType.MOVE.value, x=i, y=i) for i in range(10)]
    rows = scaling_preview(acts, (1920, 1080), (1280, 720), limit=3)
    assert len(rows) == 3
