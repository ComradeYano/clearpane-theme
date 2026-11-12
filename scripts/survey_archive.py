"""Survey an untouched layout archive for what the theme would have to change: accent (palette 18 / 20) and dialog-mint
(77) panes, palette-lock candidates, touch plates, a Cursor3, background layouts (BgNml / BaseBg / BgPlate / BgNav_Root)
and their palette slots, and textures that could carry the wallpaper (White1x1_180^r as in the apps' common.szs).
Usage: python -I scripts/survey_archive.py <stock szs> [...]"""
import io
import json
import sys
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import accent_patch  # noqa: E402
import palette_lock  # noqa: E402
import touch_patch  # noqa: E402
from anim_patch import sarc_ranges  # noqa: E402
from bflan_dump import yaz0  # noqa: E402

EMPTY = {"PatchName": "survey", "Files": []}

for arg in sys.argv[1:]:
    p = Path(arg)
    d = yaz0(p.read_bytes())
    files = sarc_ranges(d)
    lays = sorted(n[5:-6] for n in files if n.startswith("blyt/"))
    slots = Counter()
    for n, (a, b) in files.items():
        if n.startswith("blyt/"):
            blob = d[a:b]
            for s in (18, 20, 77):
                slots[s] += blob.count(b"C_W")  # rough: user data present; exact counts come from the planners
    buf = io.StringIO()
    with redirect_stdout(buf):
        lay = json.loads(json.dumps(EMPTY)); acc = accent_patch.merge(lay, p)
        lay = json.loads(json.dumps(EMPTY)); lock = palette_lock.merge(lay, p)
        lay = json.loads(json.dumps(EMPTY)); taps = touch_patch.merge(lay, p)
    bgs = [l for l in lays if l in ("BgNml", "BaseBg", "BgPlate", "BgNav_Root", "BaseBlurBg", "BgMask")]
    tex = [n for n in ("White1x1_180^r", "White1x1^r") if f"{n}".encode() in d]
    print(f"== {p.name}: {len(lays)} layouts; accent {len(acc)} panes, palette lock {len(lock)}, tap plates {len(taps)}; "
          f"Cursor3 {'yes' if 'Cursor3' in lays else 'no'}; backgrounds {bgs or 'none'}; textures {tex}")
    print("   layouts: " + ", ".join(lays[:40]) + (" ..." if len(lays) > 40 else ""))
