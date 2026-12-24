"""Render the approved screen designs to PNG.

For each design/screens/<Name>.html this writes, at 1280x720 and 1:1 pixels:
  build/preview/<Name>.png  the whole screen, as approved (compare with design/reference/)
  build/bake/<Name>.png     only the baked parts (wallpaper + glass): the screen's background image

--style light renders the same pages in the light style (design/proposals/LightStyle.md): the folder's shared
light.css (if there is one) goes first in <head>, the class "light" on <html> and on every .scr; each page's own
light rules sit in its <style> under .scr.light / html.light. Dark renders load nothing extra, so they are exactly
what they were. Light output defaults to build/light/.

Needs Python 3.11+ and Playwright with Chromium:
  pip install playwright && python -m playwright install chromium

Usage: python scripts/render_screens.py [--screens design/screens] [--out build] [--style dark|light] [Name ...]
"""
import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright

# Light: the folder's shared light.css goes first in <head>, so a page's own light rules win ties with it (its dark
# rules can't: every light rule starts with .scr.light or html.light); then the classes; then wait until every
# background image the switch asked for has loaded
SHARED_CSS = """(href) => new Promise(res => {
  const l = document.createElement('link');
  l.rel = 'stylesheet'; l.href = href; l.onload = l.onerror = () => res();
  document.head.prepend(l);
})"""
LIGHT_ON = """() => {
  document.documentElement.classList.add('light');
  document.querySelectorAll('.scr').forEach(e => e.classList.add('light'));
}"""
IMAGES_READY = """async () => {
  const urls = new Set();
  for (const el of document.querySelectorAll('*')) {
    for (const pseudo of [null, '::before', '::after']) {
      const bg = getComputedStyle(el, pseudo).backgroundImage;
      for (const m of bg.matchAll(/url\\("?([^")]+)"?\\)/g)) urls.add(m[1]);
    }
  }
  await Promise.all([...urls].map(u => new Promise(res => {
    const im = new Image(); im.onload = im.onerror = () => res(); im.src = u;
  })));
  await Promise.all([...document.images].map(im => im.complete ? 0 : new Promise(res => { im.onload = im.onerror = res; })));
  return urls.size;
}"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--screens", default="design/screens")
    ap.add_argument("--out", default=None, help="output folder (default build, or build/light for --style light)")
    ap.add_argument("--style", choices=("dark", "light"), default="dark")
    ap.add_argument("names", nargs="*", help="screen names (default: all)")
    args = ap.parse_args()

    screens = sorted(Path(args.screens).glob("*.html"))
    if args.names:
        screens = [s for s in screens if s.stem in args.names]
    if not screens:
        raise SystemExit(f"no screens found in {args.screens}")
    out = Path(args.out or ("build/light" if args.style == "light" else "build"))
    (out / "preview").mkdir(parents=True, exist_ok=True)
    (out / "bake").mkdir(parents=True, exist_ok=True)
    shared_css = Path(args.screens) / "light.css"

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        for screen in screens:
            page.goto(screen.resolve().as_uri())
            if args.style == "light":
                if shared_css.exists():
                    page.evaluate(SHARED_CSS, shared_css.resolve().as_uri())
                page.evaluate(LIGHT_ON)
                page.evaluate(IMAGES_READY)
            page.evaluate("document.fonts.ready.then(() => true)")
            page.wait_for_timeout(250)
            page.screenshot(path=str(out / "preview" / f"{screen.stem}.png"))
            page.evaluate("document.documentElement.classList.add('bake')")
            page.wait_for_timeout(100)
            page.screenshot(path=str(out / "bake" / f"{screen.stem}.png"))
            print(f"{screen.stem}: preview + bake{' (light)' if args.style == 'light' else ''}")
        browser.close()


if __name__ == "__main__":
    main()
