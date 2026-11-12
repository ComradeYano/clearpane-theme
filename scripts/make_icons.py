"""Render the Home applet glyphs from design/screens/Home.html into icons/<name>.png.

Each icon is 64x56 (the size NxThemeTool requires), white on transparent, with the glyph at
the design's 32 px, centred. Controllers is drawn at 37 px in Home.html (user, 2026-11-09: its wide,
short shape read smaller than the others at 32; 37 gives about the same area as Album), and a glyph
whose svg isn't 32 px keeps its own size here. Names are NxThemeTool's icon names for the home part.

Usage: python -I scripts/make_icons.py
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import dxt1  # noqa: E402
# aria-label in Home.html -> NxThemeTool icon name
NAMES = {
    "Online service": "nso",
    "News": "news",
    "Shop": "shop",
    "Album": "album",
    "GameShare": "share",
    "Game cards": "card",
    "Controllers": "controller",
    "System settings": "settings",
    "Sleep mode": "power",
}
W, H, GLYPH = 64, 56, 32


def main() -> None:
    out = ROOT / "icons"
    out.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        page.goto((ROOT / "design/screens/Home.html").as_uri())
        svgs = page.eval_on_selector_all(
            "nav[aria-label='System applets'] button.slot",
            "els => els.map(e => [e.getAttribute('aria-label'), e.querySelector('svg').outerHTML])",
        )
        found = {label: svg for label, svg in svgs}
        missing = set(NAMES) - set(found)
        if missing:
            raise SystemExit(f"glyphs missing from Home.html: {sorted(missing)}")
        icon = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        for label, name in NAMES.items():
            svg = found[label].replace('width="32"', f'width="{GLYPH}"').replace('height="32"', f'height="{GLYPH}"')
            icon.set_content(
                "<html><head><style>svg{display:block;fill:currentColor}</style></head>"
                "<body style='margin:0;background:transparent'>"
                f"<div style='width:{W}px;height:{H}px;display:flex;align-items:center;justify-content:center;color:#FFFFFF'>"
                f"{svg}</div></body></html>"
            )
            png = out / f"{name}.png"
            icon.screenshot(path=str(png), omit_background=True)
            # DXT5 DDS for the theme (NxThemeTool applies only DDS icons). Our encoder, not
            # Pillow's: Pillow's alpha is off by up to 50 levels on the glyph edges.
            im = Image.open(png).convert("RGBA")
            (out / f"{name}.dds").write_bytes(dxt1.encode_dxt5(np.asarray(im)))
            back = np.asarray(Image.open(out / f"{name}.dds").convert("RGBA"), dtype=np.int16)
            aerr = np.abs(back[..., 3] - np.asarray(im, dtype=np.int16)[..., 3]).max()
            print(f"{label:16} -> icons/{name}.png + .dds  (max alpha error {aerr})")
        browser.close()


if __name__ == "__main__":
    main()
