"""Minimal wallpapers for the Clearpane Switch theme: dark (Midnight, Teal, Plum) and light (Daylight, Seafoam, Lilac).

Each is a deep base gradient plus a few large, soft glows (mixed in linear
light), placed where the glass sits: lower left (sidebars), bottom centre-right
(dock and hint bar), and a faint one top right. Rendered in float, dithered to
8-bit to avoid banding in the dark gradients.

Usage: python3 -I make_walls.py <out_dir>
Writes <name>-1920x1080.jpg (canvas) and <name>-1280x720.png (console size).
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

WALLS = {
    "midnight": {
        "top": "#0B1022", "bottom": "#04060C",
        "glows": [  # (cx, cy, radius, color, strength)
            (0.10, 0.96, 0.55, "#3349C4", 0.48),
            (0.70, 1.04, 0.46, "#1F66DA", 0.36),
            (0.94, 0.02, 0.40, "#6236BC", 0.18),
        ],
    },
    "teal": {
        "top": "#071216", "bottom": "#030709",
        "glows": [
            (0.10, 0.96, 0.55, "#0F8287", 0.40),
            (0.70, 1.04, 0.46, "#1B56B8", 0.31),
            (0.94, 0.02, 0.40, "#10755A", 0.16),
        ],
    },
    "plum": {
        "top": "#110A18", "bottom": "#06040A",
        "glows": [
            (0.10, 0.96, 0.55, "#7330A8", 0.44),
            (0.70, 1.04, 0.46, "#962E66", 0.31),
            (0.94, 0.02, 0.40, "#3E3EB4", 0.16),
        ],
    },
    # light twins: off-white base, glows mixed in (not added) so nothing goes brighter than the base
    "daylight": {
        "mode": "mix", "top": "#EEF2F8", "bottom": "#E2E8F2",
        "glows": [
            (0.10, 0.96, 0.55, "#8DAEEE", 0.55),
            (0.70, 1.04, 0.46, "#7FA3EC", 0.42),
            (0.94, 0.02, 0.40, "#C2B4EE", 0.30),
        ],
    },
    "seafoam": {
        "mode": "mix", "top": "#EEF5F5", "bottom": "#E2ECEC",
        "glows": [
            (0.10, 0.96, 0.55, "#86CBC6", 0.50),
            (0.70, 1.04, 0.46, "#8DB2E6", 0.38),
            (0.94, 0.02, 0.40, "#A3D8C2", 0.28),
        ],
    },
    "lilac": {
        "mode": "mix", "top": "#F3EFF8", "bottom": "#E9E3F1",
        "glows": [
            (0.10, 0.96, 0.55, "#B79DE6", 0.50),
            (0.70, 1.04, 0.46, "#E3A3C5", 0.38),
            (0.94, 0.02, 0.40, "#A6B2EE", 0.28),
        ],
    },
}


def hex_lin(h):
    c = np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], dtype=np.float64) / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lin_srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - 0.055)


def render(spec, w, h, seed):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    u, v = (xx + 0.5) / w, (yy + 0.5) / h
    aspect = w / h
    t = np.clip(0.3 * u + 0.7 * v, 0, 1)
    t = t * t * (3 - 2 * t)
    img = hex_lin(spec["top"]) * (1 - t)[..., None] + hex_lin(spec["bottom"]) * t[..., None]
    for cx, cy, r, col, s in spec["glows"]:
        d2 = ((u - cx) * aspect) ** 2 + (v - cy) ** 2
        g = np.exp(-d2 / (2 * (r * 0.62) ** 2))
        if spec.get("mode") == "mix":
            a = (s * g)[..., None]
            img = img * (1 - a) + hex_lin(col) * a
        else:
            img = img + s * g[..., None] * hex_lin(col)
    if spec.get("mode") != "mix":
        # gentle vignette keeps corners and edges calm (dark wallpapers only)
        d = np.sqrt(((u - 0.5) * aspect / (aspect * 0.5)) ** 2 + ((v - 0.5) / 0.5) ** 2) / np.sqrt(2)
        img = img * (1 - 0.28 * np.clip((d - 0.45) / 0.55, 0, 1) ** 1.5)[..., None]
    srgb = lin_srgb(img) * 255
    rng = np.random.default_rng(seed)
    dither = rng.random(srgb.shape) - rng.random(srgb.shape)  # TPDF, +-1 LSB
    return np.clip(np.round(srgb + dither), 0, 255).astype(np.uint8)


def main(out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for i, (name, spec) in enumerate(WALLS.items()):
        big = render(spec, 1920, 1080, seed=10 + i)
        Image.fromarray(big).save(out / f"{name}-1920x1080.jpg", quality=95, subsampling=0, optimize=True)
        small = render(spec, 1280, 720, seed=20 + i)
        Image.fromarray(small).save(out / f"{name}-1280x720.png", optimize=True)
        lum = (0.2126 * big[..., 0] + 0.7152 * big[..., 1] + 0.0722 * big[..., 2])
        print(f"{name}: mean {lum.mean():.1f}/255, 99th pct {np.percentile(lum, 99):.1f}/255, max RGB {big.reshape(-1, 3).max(0)}")


if __name__ == "__main__":
    main(sys.argv[1])
