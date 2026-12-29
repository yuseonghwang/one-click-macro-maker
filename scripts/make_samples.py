#!/usr/bin/env python3
"""기본 예제 매크로(.ocmacro)를 data/macros 폴더에 만든다."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.templates import build_template  # noqa: E402
from storage.macro_file import MacroFileStore  # noqa: E402


def main() -> int:
    out_dir = ROOT / "data" / "macros"
    out_dir.mkdir(parents=True, exist_ok=True)
    samples = [
        ("repeat_click", "예제_반복클릭.ocmacro"),
        ("typing_assist", "예제_문서작성보조.ocmacro"),
        ("tab_form", "예제_순서입력.ocmacro"),
    ]
    for key, filename in samples:
        macro = build_template(key, (1920, 1080))
        path = MacroFileStore.save(macro, out_dir / filename)
        print("saved", path.name, len(macro.actions))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
