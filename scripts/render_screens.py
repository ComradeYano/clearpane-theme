"""Render the approved screen designs to PNG.

For each design/screens/<Name>.html this writes, at 1280x720 and 1:1 pixels:
  build/preview/<Name>.png  the whole screen, as approved (compare with design/reference/)
  build/bake/<Name>.png     only the baked parts (wallpaper + glass): the screen's background image

Needs Python 3.11+ and Playwright with Chromium:
  pip install playwright && python -m playwright install chromium

Usage: python scripts/render_screens.py [--screens design/screens] [--out build] [Name ...]
"""
import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--screens", default="design/screens")
    ap.add_argument("--out", default="build")
    ap.add_argument("names", nargs="*", help="screen names (default: all)")
    args = ap.parse_args()

    screens = sorted(Path(args.screens).glob("*.html"))
    if args.names:
        screens = [s for s in screens if s.stem in args.names]
    if not screens:
        raise SystemExit(f"no screens found in {args.screens}")
    out = Path(args.out)
    (out / "preview").mkdir(parents=True, exist_ok=True)
    (out / "bake").mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        for screen in screens:
            page.goto(screen.resolve().as_uri())
            page.evaluate("document.fonts.ready.then(() => true)")
            page.wait_for_timeout(250)
            page.screenshot(path=str(out / "preview" / f"{screen.stem}.png"))
            page.evaluate("document.documentElement.classList.add('bake')")
            page.wait_for_timeout(100)
            page.screenshot(path=str(out / "bake" / f"{screen.stem}.png"))
            print(f"{screen.stem}: preview + bake")
        browser.close()


if __name__ == "__main__":
    main()
