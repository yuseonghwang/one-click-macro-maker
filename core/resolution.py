"""화면 해상도 차이 대응(좌표 비율 보정)."""
from __future__ import annotations

from dataclasses import dataclass

from models.action import Action, COORD_ACTION_TYPES

#: 이 픽셀 이하 차이는 같은 해상도로 본다
DEFAULT_TOLERANCE_PX = 2


@dataclass(frozen=True)
class Resolution:
    width: int
    height: int

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError("해상도는 1 이상이어야 합니다.")

    @classmethod
    def from_tuple(cls, size: tuple[int, int]) -> "Resolution":
        return cls(int(size[0]), int(size[1]))

    def as_tuple(self) -> tuple[int, int]:
        return (self.width, self.height)

    def __str__(self) -> str:
        return f"{self.width}×{self.height}"


def _to_res(value) -> Resolution:
    if isinstance(value, Resolution):
        return value
    return Resolution.from_tuple(value)


def needs_scaling(recorded, current, tolerance_px: int = DEFAULT_TOLERANCE_PX) -> bool:
    """녹화 해상도와 현재 해상도가 달라 비율 보정이 필요한지."""
    src, dst = _to_res(recorded), _to_res(current)
    return (
        abs(src.width - dst.width) > tolerance_px
        or abs(src.height - dst.height) > tolerance_px
    )


def scale_point(x: int, y: int, recorded, current) -> tuple[int, int]:
    """녹화 당시 좌표를 현재 해상도 비율에 맞게 바꾸고 화면 안으로 제한한다."""
    src, dst = _to_res(recorded), _to_res(current)
    sx = int(round(float(x) * dst.width / src.width))
    sy = int(round(float(y) * dst.height / src.height))
    sx = max(0, min(dst.width - 1, sx))
    sy = max(0, min(dst.height - 1, sy))
    return sx, sy


def scale_actions(actions: list[Action], recorded, current) -> list[Action]:
    """좌표를 쓰는 동작들의 좌표를 비율에 맞게 보정한 새 목록을 돌려준다(원본은 그대로)."""
    src, dst = _to_res(recorded), _to_res(current)
    if not needs_scaling(src, dst, tolerance_px=0):
        return [a.clone(fresh_id=False) for a in actions]
    out: list[Action] = []
    for a in actions:
        copy = a.clone(fresh_id=False)
        if a.type in {t.value for t in COORD_ACTION_TYPES} and a.x is not None and a.y is not None:
            copy.x, copy.y = scale_point(a.x, a.y, src, dst)
        out.append(copy)
    return out


def scaling_preview(actions: list[Action], recorded, current, limit: int = 100) -> list[dict]:
    """보정 전후 좌표를 비교하는 미리보기 표(동작별)."""
    src, dst = _to_res(recorded), _to_res(current)
    coord_types = {t.value for t in COORD_ACTION_TYPES}
    rows: list[dict] = []
    for i, a in enumerate(actions):
        if a.type not in coord_types or a.x is None or a.y is None:
            continue
        nx, ny = scale_point(a.x, a.y, src, dst)
        rows.append(
            {
                "index": i,
                "type": a.type,
                "type_label": a.type_label,
                "detail": a.detail_text(),
                "before": (a.x, a.y),
                "after": (nx, ny),
                "changed": (nx, ny) != (a.x, a.y),
            }
        )
        if len(rows) >= limit:
            break
    return rows
