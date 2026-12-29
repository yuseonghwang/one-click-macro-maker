#!/usr/bin/env python3
"""프로그램 아이콘(assets/icon.png, assets/icon.ico)을 Pillow로 만든다."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent


def draw_icon(size: int = 256) -> Image.Image:
    s = size
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # 둥근 사각형 배경
    r = int(s * 0.22)
    d.rounded_rectangle([s * 0.04, s * 0.04, s * 0.96, s * 0.96], radius=r, fill=(37, 99, 235, 255))
    # 안쪽 하이라이트 원
    d.ellipse([s * 0.10, s * 0.10, s * 0.90, s * 0.90], outline=(255, 255, 255, 36), width=max(2, s // 64))
    # 마우스 포인터
    pts = [
        (0.30, 0.20), (0.30, 0.76), (0.44, 0.62), (0.55, 0.86),
        (0.64, 0.82), (0.53, 0.58), (0.70, 0.55),
    ]
    d.polygon([(x * s, y * s) for x, y in pts], fill=(255, 255, 255, 255))
    # 클릭 파장(노란 호)
    d.arc([s * 0.30, s * 0.18, s * 0.80, s * 0.68], start=-10, end=70,
          fill=(255, 209, 102, 255), width=max(3, s // 16))
    return img


def main() -> int:
    assets = ROOT / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    big = draw_icon(256)
    big.save(assets / "icon.png")
    sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)]
    big.save(assets / "icon.ico", format="ICO", sizes=sizes)
    print("saved", assets / "icon.png", assets / "icon.ico")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
