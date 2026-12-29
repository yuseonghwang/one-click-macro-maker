"""pytest 공용 설정."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

from models.action import Action, ActionType  # noqa: E402
from models.macro import Macro, PlaybackOptions, RepeatMode  # noqa: E402


def _act(atype: ActionType, delay_ms: int = 0, **kw) -> Action:
    return Action(type=atype.value, delay_ms=delay_ms, **kw)


@pytest.fixture
def sample_actions() -> list[Action]:
    """다양한 유형이 섞인 짧은 동작 목록(대기 합계 700ms)."""
    acts = [
        _act(ActionType.MOVE, 100, x=100, y=200),
        _act(ActionType.CLICK, 100, x=100, y=200, button="left"),
        _act(ActionType.DOUBLE_CLICK, 100, x=120, y=220, button="left"),
        _act(ActionType.SCROLL, 100, x=120, y=220, scroll_amount=-3),
        _act(ActionType.KEY_PRESS, 100, key="enter"),
        _act(ActionType.KEY_PRESS, 100, key="s", modifiers=["ctrl"]),
        _act(ActionType.KEY_TYPE, 50, text="안녕"),
        _act(ActionType.WAIT, 50),
    ]
    return acts


@pytest.fixture
def sample_macro(sample_actions) -> Macro:
    return Macro(
        name="테스트 매크로",
        description="테스트용",
        screen_width=1920,
        screen_height=1080,
        actions=[a.clone(fresh_id=False) for a in sample_actions],
        playback=PlaybackOptions(
            repeat_mode=RepeatMode.COUNT.value,
            repeat_count=2,
            repeat_interval_ms=100,
            speed=1.0,
        ),
    )


@pytest.fixture(scope="session")
def qapp():
    """Qt 위젯 테스트용 QApplication. Qt를 불러올 수 없으면 건너뛴다."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    try:
        from PySide6.QtWidgets import QApplication
    except Exception as exc:  # pragma: no cover - 환경 의존
        pytest.skip(f"PySide6 Qt를 불러올 수 없어 GUI 테스트를 건너뜁니다: {exc}")
    return QApplication.instance() or QApplication([])


@pytest.fixture
def tmp_data_dir(tmp_path, monkeypatch):
    """앱 데이터 폴더를 임시 폴더로 돌린다."""
    d = tmp_path / "ocm_data"
    monkeypatch.setenv("OCM_DATA_DIR", str(d))
    return d
