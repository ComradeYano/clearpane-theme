"""Lay out screens side by side for review.

Usage: python -I scripts/contact_sheet.py <out.png> <dirA> [<dirB> ...]
Each dir is a column (e.g. design/reference build/preview build/bake); one row per screen.
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SCREENS = ["Home", "LockScreen", "AllSoftware", "SystemSettings", "News", "UserPage", "PlayerSelect"]
W, H, PAD, HEAD = 640, 360, 12, 30


def main(out: str, dirs: list[str]) -> None:
    cols = [Path(d) for d in dirs]
    sheet = Image.new("RGB", (PAD + len(cols) * (W + PAD), HEAD + len(SCREENS) * (H + PAD + 22)), (18, 18, 20))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("segoeui.ttf", 18)
    except OSError:
        font = ImageFont.load_default()
    for c, col in enumerate(cols):
        draw.text((PAD + c * (W + PAD), 6), str(col).replace("\\", "/"), fill="white", font=font)
    for r, name in enumerate(SCREENS):
        y = HEAD + r * (H + PAD + 22)
        draw.text((PAD, y), name, fill="white", font=font)
        for c, col in enumerate(cols):
            p = col / f"{name}.png"
            if p.exists():
                sheet.paste(Image.open(p).convert("RGB").resize((W, H), Image.LANCZOS), (PAD + c * (W + PAD), y + 22))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    print(out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
