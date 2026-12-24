"""Check baked backgrounds for banding after DXT1 compression.

For each build/bake/<Name>.png: encode with dxt1.encode_background (what the theme ships),
decode per the BC1 spec, and report:
  shift      mean signed error per channel (should be ~0)
  banding    low-frequency error: |blur(decoded) - blur(source)|, max over channels, in
             0-255 levels (mean, 99th percentile and worst). Fine noise and dither are
             blurred away, so this is what reads as bands from a normal viewing distance.
             The blur runs in floating point: an 8-bit blur would add up to 1 level.
Writes build/review/banding/<Name>.png: the worst 160x160 area, source left and decoded right,
contrast x6, zoomed 3x.

Usage: python -I scripts/check_banding.py [--grain N] [Name ...]
  --grain N   preview N levels of luminance grain before encoding (not applied to the wallpaper)
"""
import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import dxt1  # noqa: E402
import style  # noqa: E402  (STYLE=light: build/light/bake, build/light/review/banding)


def blur(a: np.ndarray, sigma: int = 3) -> np.ndarray:
    """Gaussian blur over the image axes, in float, edges clamped."""
    k = np.exp(-0.5 * (np.arange(-3 * sigma, 3 * sigma + 1) / sigma) ** 2)
    k /= k.sum()
    out = a.astype(np.float64)
    for axis in (0, 1):
        pad = [(3 * sigma, 3 * sigma) if ax == axis else (0, 0) for ax in range(out.ndim)]
        p = np.pad(out, pad, mode="edge")
        n = out.shape[axis]
        out = sum(kv * (p[i:i + n] if axis == 0 else p[:, i:i + n]) for i, kv in enumerate(k))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--grain", type=float, default=0)
    ap.add_argument("names", nargs="*")
    args = ap.parse_args()
    out = style.out("review", "banding")
    out.mkdir(parents=True, exist_ok=True)
    files = sorted(style.out("bake").glob("*.png"))
    if args.names:
        files = [f for f in files if f.stem in args.names]
    rng = np.random.default_rng(7)
    print(f"{'screen':15} {'shift R,G,B':>20}  banding mean / p99 / worst")
    for f in files:
        src = np.asarray(Image.open(f).convert("RGB"))
        enc_in = src
        if args.grain:
            g = (rng.random(src.shape[:2]) - rng.random(src.shape[:2]))[..., None] * args.grain
            enc_in = np.clip(np.rint(src + g), 0, 255).astype(np.uint8)
        dec = dxt1.decode(dxt1.encode_background(enc_in))
        shift = (dec.astype(np.float64) - src).mean((0, 1))
        lf = np.abs(blur(dec) - blur(src)).max(axis=2)
        print(f"{f.stem:15} {np.array2string(shift.round(2), separator=','):>20}  "
              f"{lf.mean():5.2f} / {np.percentile(lf, 99):4.1f} / {lf.max():4.1f}")
        # worst 160x160 window by summed low-frequency error
        k = 160
        sums = np.add.reduceat(np.add.reduceat(lf, np.arange(0, lf.shape[0], k), 0), np.arange(0, lf.shape[1], k), 1)
        i, j = np.unravel_index(sums.argmax(), sums.shape)
        y, x = min(i * k, src.shape[0] - k), min(j * k, src.shape[1] - k)
        pair = np.concatenate([src[y:y + k, x:x + k], dec[y:y + k, x:x + k]], 1).astype(np.float64)
        pair = np.clip((pair - pair.mean((0, 1))) * 6 + 128, 0, 255).astype(np.uint8)
        Image.fromarray(pair).resize((pair.shape[1] * 3, pair.shape[0] * 3), Image.NEAREST).save(out / f.name)


if __name__ == "__main__":
    main()
