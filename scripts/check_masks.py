"""Check the mask textures (masks.py) inside a patched archive: each replaced texture has the mask's size, is BC3
(DXT5), and its decoded alpha matches the mask (DXT5 alpha: within a few levels); a "Dds" entry (an existing image
used as it is) has that DDS's size and block format. Prints ok/FAIL per texture, exits 1 on any failure.

Usage: python -I scripts/check_masks.py <patched.szs> <textures.json>
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import masks  # noqa: E402
import style  # noqa: E402
from bntx_dump import textures  # noqa: E402

# alpha levels: an 8-value DXT5 palette spanning 0-255 has steps of 255/7 = 36, so an edge block can be off by up
# to half a step (18); the mean stays near 0 (round 3: worst 15, mean 0.02)
MAX_ERR, MEAN_ERR = 18, 0.5


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    spec = style.load(Path(sys.argv[2]))  # roles resolved for STYLE (scripts/style.py)
    found = {name: (info, img) for name, info, img in textures(Path(sys.argv[1]))}
    fails = 0
    for t in spec["Textures"]:
        name = t["Replace"]
        if "Dds" in t:   # an existing DDS used as it is: same size and block format in the archive
            dds = (Path(__file__).resolve().parent.parent / t["Dds"]).read_bytes()
            h, w = int.from_bytes(dds[12:16], "little"), int.from_bytes(dds[16:20], "little")
            fourcc = dds[84:88].decode(errors="replace")
            fmt = {"DXT1": "BC1", "DXT5": "BC3"}.get(fourcc, fourcc)
            info, img = found.get(name, (None, None))
            ok = info is not None and f"{w}x{h}" in info and fmt in info
            fails += not ok
            print(f"  {'ok  ' if ok else 'FAIL'}  texture {name}: {info.split(': ', 1)[1] if info else 'missing'}; "
                  f"want {t['Dds']} {w}x{h} {fmt}")
            continue
        want = masks.mask_rgba(t)
        info, img = found.get(name, (None, None))
        if img is None:
            print(f"  FAIL  mask {name}: {'missing' if info is None else info + ' (not decodable)'}")
            fails += 1
            continue
        same_size = img.shape[:2] == want.shape[:2] and "BC3" in info
        err = np.abs(img[..., 3].astype(int) - want[..., 3].astype(int)) if same_size else None
        rgb_ok = same_size and int(img[..., :3].min()) >= 250
        ok = same_size and rgb_ok and err.max() <= MAX_ERR and err.mean() <= MEAN_ERR
        fails += not ok
        detail = (f"alpha error max {err.max()}, mean {err.mean():.2f}; rgb min {img[..., :3].min()}"
                  if same_size else f"size {img.shape[1]}x{img.shape[0]} (want {want.shape[1]}x{want.shape[0]})")
        print(f"  {'ok  ' if ok else 'FAIL'}  mask {name}: {info.split(': ', 1)[1]}; "
              f"{t['Width']}x{t['Height']} radius {t['Radius']} quarter; {detail}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
