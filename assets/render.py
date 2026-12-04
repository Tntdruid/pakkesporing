"""Render the SVG sources in this folder to the PNG brand images.

    pip install resvg_py pillow
    python assets/render.py
"""

from __future__ import annotations

import io
from pathlib import Path

import resvg_py
from PIL import Image

ASSETS = Path(__file__).resolve().parent
BRAND = ASSETS.parent / "custom_components" / "pakkesporing" / "brand"


def render(svg: str, height: int) -> Image.Image:
    png = bytes(resvg_py.svg_to_bytes(svg_path=str(ASSETS / svg), height=height))
    image = Image.open(io.BytesIO(png)).convert("RGBA")
    return image.crop(image.getbbox())  # trim transparent edges


def main() -> None:
    BRAND.mkdir(parents=True, exist_ok=True)
    jobs = [
        ("icon.svg", "icon.png", 256),
        ("icon.svg", "icon@2x.png", 512),
        ("logo.svg", "logo.png", 128),
        ("logo.svg", "logo@2x.png", 256),
        ("dark_logo.svg", "dark_logo.png", 128),
        ("dark_logo.svg", "dark_logo@2x.png", 256),
    ]
    for svg, png, height in jobs:
        image = render(svg, height)
        image.save(BRAND / png, optimize=True)
        print(f"{png}: {image.size[0]}x{image.size[1]}")


if __name__ == "__main__":
    main()
