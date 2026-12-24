"""Rounded-rectangle mask textures for layouts whose app draws no S_RoundRadius (the Quick Settings overlay).

A mask is one quarter of the shape (its top-left corner, the rest up to the centre lines), drawn with mirror wrap
and texture coordinates 0-2 on the pane, so one small texture covers all four corners (as the overlay's own slider
knob does). RGB is white (the material's white colour shows), alpha is the coverage, supersampled, as DXT5 (BC3,
the format NxThemeTool's DDS path encodes with 8-bit alpha).

Spec (src/themes/<x>/<layout stem>.textures.json):
  {"Textures": [{"Replace": "Grd8x64^r", "Width": 428, "Height": 688, "Radius": 32, "Texels": [108, 172]}, ...]}
  Width/Height/Radius: the whole shape on screen, px; Texels: the quarter's texture size (multiples of 4; fewer
  texels than quarter pixels means bilinear magnification on the console: a softer edge, a smaller file).
  {"Replace": "White1x1_180^r", "Dds": "build/bake/Album.dds"} instead puts an existing DDS (repo-relative) in place
  of the texture as it is (the applets' screen-change backdrop showing the wallpaper, 2026-11-11).

Usage: python -I scripts/masks.py <textures.json> <out dir>   (writes <out dir>/<name>.dds per entry)
"""
import json
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import style  # noqa: E402
from dxt1 import encode_dxt5  # noqa: E402


def quarter_coverage(width: float, height: float, radius: float, tw: int, th: int, ss: int = 16) -> np.ndarray:
    """Coverage (0..1, shape (th, tw)) of the top-left quarter of a width x height rounded rectangle."""
    qw, qh = width / 2, height / 2
    sx = (np.arange(tw * ss) + 0.5) * (qw / (tw * ss))
    sy = (np.arange(th * ss) + 0.5) * (qh / (th * ss))
    x, y = np.meshgrid(sx, sy)
    inside = (x >= radius) | (y >= radius) | ((x - radius) ** 2 + (y - radius) ** 2 <= radius ** 2)
    return inside.reshape(th, ss, tw, ss).mean(axis=(1, 3))


def mask_rgba(spec: dict) -> np.ndarray:
    tw, th = spec["Texels"]
    if tw % 4 or th % 4:
        raise SystemExit(f"masks: {spec['Replace']}: texel size {tw}x{th} must be multiples of 4")
    cov = quarter_coverage(float(spec["Width"]), float(spec["Height"]), float(spec["Radius"]), tw, th)
    rgba = np.full((th, tw, 4), 255, np.uint8)
    rgba[..., 3] = np.clip(np.rint(cov * 255), 0, 255).astype(np.uint8)
    return rgba


def file_name(texture: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", texture) + ".dds"


def build(spec_path: Path, out_dir: Path) -> list[tuple[str, Path]]:
    """Write every mask in the spec; returns (texture name, dds path) pairs for NxThemeTool texrep."""
    spec = style.load(spec_path)  # roles resolved for STYLE (scripts/style.py)
    out_dir.mkdir(parents=True, exist_ok=True)
    done = []
    for t in spec["Textures"]:
        if "Dds" in t:   # an existing image, used as it is
            path = Path(__file__).resolve().parent.parent / t["Dds"]
            if not path.exists():
                raise SystemExit(f"masks: {t['Replace']}: {t['Dds']} missing (run `make wallpapers`)")
            done.append((t["Replace"], path))
            continue
        path = out_dir / file_name(t["Replace"])
        path.write_bytes(encode_dxt5(mask_rgba(t)))
        done.append((t["Replace"], path))
    return done


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    for name, path in build(Path(sys.argv[1]), Path(sys.argv[2])):
        print(f"{name} -> {path}")


if __name__ == "__main__":
    main()
