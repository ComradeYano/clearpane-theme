"""Renders the installer fork's app icon: design/installer/icon.html -> installer/SwitchThemesNX/Clearpane.jpg
(256x256 JPEG, what the homebrew menu shows; the fork's Makefile picks up <TARGET>.jpg) and a PNG preview in
build/installer/icon.png.
Usage: python -I scripts/make_installer_icon.py"""
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "design" / "installer" / "icon.html"
PNG = ROOT / "build" / "installer" / "icon.png"
JPG = ROOT / "installer" / "SwitchThemesNX" / "Clearpane.jpg"


def main() -> None:
    PNG.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 256, "height": 256}, device_scale_factor=1)
        page.goto(SRC.as_uri())
        page.wait_for_load_state("networkidle")
        page.screenshot(path=str(PNG), clip={"x": 0, "y": 0, "width": 256, "height": 256})
        browser.close()
    img = Image.open(PNG).convert("RGB")
    if img.size != (256, 256):
        raise SystemExit(f"icon is {img.size}, want 256x256")
    img.save(JPG, "JPEG", quality=95, subsampling=0, optimize=True)
    print(f"{JPG.relative_to(ROOT)}  {JPG.stat().st_size:,} bytes (preview {PNG.relative_to(ROOT)})")


if __name__ == "__main__":
    main()
