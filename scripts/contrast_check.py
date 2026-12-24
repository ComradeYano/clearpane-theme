"""Text contrast over the real background in the design renders (design/proposals/LightStyle.md, section 4).

For every page it renders the screen as render_screens.py does (same style switch), records each text run's colour
(with its ancestors' opacity) and box, renders the page again with all text made transparent, and computes, over every
background pixel inside each box, the contrast of the text colour composited on that pixel. A run's figure is the
1st percentile over its box. Runs under 4.5:1 are listed (CLAUDE.md: text at 4.5:1 or better over the real
background). Text drawn into images or SVG isn't seen.

Usage: python -I scripts/contrast_check.py [--screens design/screens] [--style dark|light] [--out report.txt] [Name ...]
"""
import argparse
import io
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_screens as rs  # noqa: E402

LIMIT = 4.5
# Stand-ins for content the theme doesn't draw: names printed on game art, avatar letters, thumbnails, the Themes
# page's previews
CONTENT = ".art, .wm, .ava, .face, .th, .tprev"
TEXT_RUNS = """(content) => {
  const out = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const text = n.textContent.replace(/\\s+/g, ' ').trim();
    if (!text) continue;
    const el = n.parentElement;
    if (el.closest(content)) continue;
    const cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || cs.display === 'none') continue;
    let op = 1;
    for (let a = el; a; a = a.parentElement) op *= parseFloat(getComputedStyle(a).opacity);
    if (op === 0) continue;
    const r = document.createRange(); r.selectNodeContents(n);
    const rects = [...r.getClientRects()].filter(b => b.width > 0 && b.height > 0)
      .map(b => [b.left, b.top, b.right, b.bottom]);
    if (rects.length) out.push({text: text.slice(0, 48), color: cs.color, opacity: op, rects});
  }
  return out;
}"""
NO_TEXT = ("*{color:transparent!important;-webkit-text-fill-color:transparent!important;"
           "text-shadow:none!important}")


def lin(c):
    c = np.asarray(c, dtype=np.float64) / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lum(rgb):
    return lin(rgb) @ np.array([0.2126, 0.7152, 0.0722])


def parse_colour(s):
    v = [float(x) for x in s[s.index("(") + 1:s.index(")")].replace("/", ",").split(",")]
    return np.array(v[:3]), (v[3] if len(v) > 3 else 1.0)


def check_page(page, path, style, shared_css):
    page.goto(path.resolve().as_uri())
    if style == "light":
        if shared_css.exists():
            page.evaluate(rs.SHARED_CSS, shared_css.resolve().as_uri())
        page.evaluate(rs.LIGHT_ON)
        page.evaluate(rs.IMAGES_READY)
    page.evaluate("document.fonts.ready.then(() => true)")
    page.wait_for_timeout(250)
    runs = page.evaluate(TEXT_RUNS, CONTENT)
    page.add_style_tag(content=NO_TEXT)
    page.wait_for_timeout(100)
    bg = np.asarray(Image.open(io.BytesIO(page.screenshot())).convert("RGB"), dtype=np.float64)
    results = []
    for run in runs:
        fg, a = parse_colour(run["color"])
        a *= run["opacity"]
        px = []
        for x0, y0, x1, y1 in run["rects"]:
            x0, y0 = max(0, int(x0)), max(0, int(y0))
            x1, y1 = min(1280, int(np.ceil(x1))), min(720, int(np.ceil(y1)))
            if x1 > x0 and y1 > y0:
                px.append(bg[y0:y1, x0:x1].reshape(-1, 3))
        if not px or a == 0:
            continue
        b = np.concatenate(px)
        text_rgb = a * fg + (1 - a) * b
        lt, lb = lum(text_rgb), lum(b)
        ratio = (np.maximum(lt, lb) + 0.05) / (np.minimum(lt, lb) + 0.05)
        results.append((float(np.percentile(ratio, 1)), run["text"], run["color"], round(a, 3)))
    return results


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--screens", default="design/screens")
    ap.add_argument("--style", choices=("dark", "light"), default="light")
    ap.add_argument("--out", type=Path)
    ap.add_argument("names", nargs="*")
    args = ap.parse_args()
    pages = sorted(Path(args.screens).glob("*.html"))
    if args.names:
        pages = [p for p in pages if p.stem in args.names]
    shared = Path(args.screens) / "light.css"
    lines, fails_total = [], 0
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        for path in pages:
            res = check_page(page, path, args.style, shared)
            fails = sorted(r for r in res if r[0] < LIMIT)
            fails_total += len(fails)
            worst = min((r[0] for r in res), default=float("nan"))
            lines.append(f"{path.stem} ({args.style}): {len(res)} text runs, lowest {worst:.2f}:1, "
                         f"{len(fails)} under {LIMIT}:1")
            for ratio, text, colour, a in fails:
                lines.append(f"    {ratio:5.2f}:1  {text!r}  {colour} (alpha {a})")
        browser.close()
    lines.append(f"{len(pages)} pages, {fails_total} text runs under {LIMIT}:1")
    report = "\n".join(lines)
    print(report)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(report + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
