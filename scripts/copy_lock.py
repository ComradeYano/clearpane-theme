"""Part-instance copies, light style: their parent layout's materials take the colour their part draws.

A part instance can override a child with its own pane copy (a prt1 entry with a pane offset). The copy draws with a
material of the parent layout, often one of several same-named copies, so the colours the build gives the part's own
pane (touch_patch, accent_patch, palette_lock, the layout JSON) never reach it: in light the part draws black and the
copy draws Nintendo's white (console, 2026-11-15: Settings' Parental Controls text, All Software's headers, list and
dialog buttons, scroll indicators; the battery digits and the News side column were set by hand in the layout JSON).

For every copy whose instance doesn't override the user data (so it shares the part's palette state) and whose part
pane, as built, draws differently from stock, the parent layout's material of that name gets the colour the part
draws: the material for pictures, the material's white point times the font colour for text. A material patch reaches
every material of that name in the layout, so copies are grouped by (parent layout, material name): each group takes
the darkest colour its copies need, and also turns the other panes drawing a material of that name (instances that set
their own palette slot, top-level panes, copies of unchanged parts such as a white label on an accent button). That is
the light style's rule: no white text on its light surfaces (user, 2026-11-15). Left: groups the layout JSON or an
earlier generator already colours by that name (it reaches the copies too), and copies whose part sets vertex colours
(a material can't carry them).

Light only: dark's parts draw what its copies draw already (white), and dark stays 1.0.0. Runs after
palette_lock.merge in build_theme.py. Generated from systemData like the other patches; nothing lands in src/.

Usage: python -I scripts/copy_lock.py plan <stock.szs> <src layout.json>
       python -I scripts/copy_lock.py check <patched.szs> <stock.szs> <src layout.json>
"""
import struct
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import accent_patch as ap  # noqa: E402
import material_dump  # noqa: E402
import palette_lock as pl  # noqa: E402
import prt_patch as pp  # noqa: E402
import style  # noqa: E402
from bflan_dump import yaz0  # noqa: E402

PANES = (b"pan1", b"pic1", b"txt1", b"wnd1", b"prt1", b"bnd1")
VERTEX_KEYS = ("ColorTL", "ColorTR", "ColorBL", "ColorBR")


def _swap(c: str) -> str:
    """Layout JSON AABBGGRR <-> RRGGBBAA (the same byte swap both ways)."""
    return c[6:8] + c[4:6] + c[2:4] + c[0:2]


def _mul(a: str, b: str) -> str:
    """Two RRGGBBAA colours multiplied channel by channel."""
    return "".join(f"{round(int(a[i:i + 2], 16) * int(b[i:i + 2], 16) / 255):02X}" for i in range(0, 8, 2))


def _lum(c: str) -> float:
    r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _layout(d: bytes, base: int, end: int):
    """(materials [(name, black, white RRGGBBAA)], panes {name: (magic, offset)}) of the BFLYT at d[base:end]."""
    mats, panes = [], {}
    pos = base + struct.unpack_from("<H", d, base + 6)[0]
    for _ in range(struct.unpack_from("<H", d, base + 0x10)[0]):
        magic, size = d[pos:pos + 4], struct.unpack_from("<I", d, pos + 4)[0]
        if magic == b"mat1":
            n = struct.unpack_from("<H", d, pos + 8)[0]
            for mo in struct.unpack_from(f"<{n}I", d, pos + 12):
                m = pos + mo  # name[28], flags, u32, black RGBA, white RGBA
                mats.append((d[m:m + 28].split(b"\0")[0].decode(), d[m + 36:m + 40].hex().upper(),
                             d[m + 40:m + 44].hex().upper()))
        elif magic in PANES:
            panes[d[pos + 12:pos + 36].split(b"\0")[0].decode()] = (magic, pos)
        pos += size
        if pos >= end:
            break
    return mats, panes


def _material_index(d: bytes, magic: bytes, p: int) -> int:
    return struct.unpack_from("<H", d, p + (0x64 if magic == b"pic1" else 0x58))[0]


def _own_colours(d: bytes, magic: bytes, p: int) -> list[str]:
    """A picture's four vertex colours, a text's font top / bottom colours (RRGGBBAA)."""
    if magic == b"pic1":
        return [d[p + 0x54 + 4 * k:p + 0x58 + 4 * k].hex().upper() for k in range(4)]
    return [d[p + 0x68:p + 0x6C].hex().upper(), d[p + 0x6C:p + 0x70].hex().upper()]


def _json_material(layout: dict, layout_name: str, material: str, stock: tuple[str, str] | None = None):
    """(black, white) RRGGBBAA that the layout JSON gives a material of that name, or None. An entry may name one
    side only (the keyboard's BackgroundColor entries): the other keeps `stock`'s colour (black / white if not given)."""
    for f in layout.get("Files", []):
        if f.get("FileName") == f"blyt/{layout_name}.bflyt":
            for m in f.get("Materials") or []:
                if m.get("MaterialName") == material:
                    fore, back = m.get("ForegroundColor"), m.get("BackgroundColor")
                    black, white = stock or ("00000000", "FFFFFFFF")
                    return (_swap(fore) if fore else black), (_swap(back) if back else white)
    return None


def plan(stock: Path, layout: dict, cleared: set = frozenset()) -> tuple[list[dict], dict]:
    """Items (one per parent layout and material name to colour) and the counts of copies left, by reason.
    `cleared`: (layout, instance, pane) overrides whose user data the build removes (prt_patch.cleared_user_data): such
    a copy shares its part's palette state in the built archive, so it counts as one without user data."""
    d = yaz0(stock.read_bytes())
    files = pp.sarc_files(d)
    info = {k[len("blyt/"):-len(".bflyt")]: (b, e) + _layout(d, b, e)
            for k, (b, e) in files.items() if k.startswith("blyt/") and k.endswith(".bflyt")}
    groups = defaultdict(lambda: {"wants": [], "also": []})
    left = defaultdict(int)
    for parent, (b, e, mats, panes) in info.items():
        for name, (magic, pos) in panes.items():
            if magic in (b"pic1", b"txt1"):
                mi = _material_index(d, magic, pos)
                if mi < len(mats):
                    groups[(parent, mats[mi][0])]["also"].append(f"{name} (top-level pane)")
        for inst, sec in pp.instances(d, b, e).items():
            count = struct.unpack_from("<I", d, sec + 0x54)[0]
            tail = sec + 0x60 + count * pp.ENTRY
            part = d[tail:tail + 24].split(b"\0")[0].decode(errors="replace")
            if part not in info:
                continue
            _, _, pmats, ppanes = info[part]
            for i in range(count):
                ent = sec + 0x60 + i * pp.ENTRY
                child = d[ent:ent + 24].split(b"\0")[0].decode(errors="replace")
                pane_off, usd_off, _ = struct.unpack_from("<III", d, ent + 28)
                if not pane_off or child not in ppanes:
                    continue
                cp = sec + pane_off
                magic = d[cp:cp + 4]
                pkind, ppos = ppanes[child]
                if magic not in (b"pic1", b"txt1") or magic != pkind:
                    continue
                ci, pi = _material_index(d, magic, cp), _material_index(d, pkind, ppos)
                if ci >= len(mats) or pi >= len(pmats):
                    continue
                key, label = (parent, mats[ci][0]), f"{inst}/{child}"
                if usd_off and (parent, inst, child) not in cleared:
                    groups[key]["also"].append(f"{label} (its instance sets the palette)")
                    continue
                jp = ap.json_patch(layout, f"blyt/{part}.bflyt", child)
                stock_mat = (pmats[pi][1], pmats[pi][2])
                built = _json_material(layout, part, pmats[pi][0], stock_mat) or stock_mat
                stock_cols = _own_colours(d, pkind, ppos)
                cols = stock_cols
                if magic == b"txt1":
                    top = jp.get("ColorTL") or jp.get("PaneSpecific0")
                    if top:
                        cols = [_swap(top), _swap(jp.get("ColorBL") or jp.get("PaneSpecific2") or top)]
                elif any(jp.get(k) for k in VERTEX_KEYS):
                    left["its part sets vertex colours"] += 1
                    groups[key]["also"].append(f"{label} (part sets vertex colours)")
                    continue
                if built == stock_mat and cols == stock_cols:
                    groups[key]["also"].append(f"{label} (part as stock)")
                    continue
                white = _mul(built[1], cols[0]) if magic == b"txt1" else built[1]
                groups[key]["wants"].append((built[0], white, label))
    items = []
    for (parent, material), g in sorted(groups.items()):
        if not g["wants"]:
            continue
        if _json_material(layout, parent, material) is not None:
            left["already coloured by name (layout JSON or a generator)"] += len(g["wants"])
            continue
        black, white, _ = min(g["wants"], key=lambda w: (_lum(w[1]), w[1]))
        items.append({"file": f"blyt/{parent}.bflyt", "layout": parent, "material": material, "black": black,
                      "white": white, "copies": [w[2] for w in g["wants"]], "also": g["also"]})
    return items, dict(left)


def merge(layout: dict, stock: Path, parts: Path | None = None) -> list[dict]:
    """Add each copy group's material colour to `layout` (light only; after palette_lock.merge). `parts`: the
    archive's part-instance spec (build_applets.py), whose ClearUserData the plan takes into account."""
    if style.current() != "light":
        return []
    items, _ = plan(stock, layout, pp.cleared_user_data(parts))
    files = layout.setdefault("Files", [])
    for it in items:
        f = next((x for x in files if x.get("FileName") == it["file"]), None)
        if f is None:
            f = {"FileName": it["file"], "Patches": []}
            files.append(f)
        f.setdefault("Patches", [])
        f.setdefault("Materials", []).append(
            {"MaterialName": it["material"], "ForegroundColor": _swap(it["black"]), "BackgroundColor": _swap(it["white"])})
    return items


def build_layout(src_layout: Path, stock: Path, parts: Path | None = None) -> dict:
    """The layout JSON as the build has it before this lock: src + tap plates + accent + palette lock."""
    layout = pl.build_layout(src_layout, stock)
    pl.merge(layout, stock, parts)
    return layout


def show_plan(stock: Path, src_layout: Path) -> int:
    parts = pp.spec_path(src_layout, stock.name)
    items, left = plan(stock, build_layout(src_layout, stock, parts), pp.cleared_user_data(parts))
    for it in items:
        print(f"  {it['layout']} {it['material']} -> #{it['white']}: {', '.join(it['copies'])}"
              + (f"; also {', '.join(it['also'])}" if it["also"] else ""))
    print(f"{len(items)} materials ({sum(len(it['copies']) for it in items)} copies); left: {left}")
    return 0


def check(patched: Path, stock: Path, src_layout: Path) -> int:
    if style.current() != "light":
        print("  ok    copy lock: dark style, nothing to check")
        return 0
    parts = pp.spec_path(src_layout, patched.name)   # the spec build_applets.py applies (theme parts have none)
    items, left = plan(stock, build_layout(src_layout, stock, parts), pp.cleared_user_data(parts))
    files = ap.archive(patched)
    fails = 0
    for it in items:
        mats = [m for m in material_dump.materials(files[it["file"]]) if m[0] == it["material"]]
        bad = [m for m in mats if (m[1], m[2]) != ("#" + it["black"], "#" + it["white"])]
        if not mats or bad:
            fails += 1
            print(f"  FAIL  copy lock {it['layout']} {it['material']}  want #{it['black']}/#{it['white']}, have "
                  + ", ".join(f"{m[1]}/{m[2]}" for m in (bad or mats)))
    copies = sum(len(it["copies"]) for it in items)
    print(f"  {'ok  ' if not fails else 'FAIL'}  copy lock in {patched.name}: {len(items) - fails} of {len(items)} materials "
          f"on their parts' colours ({copies} part-instance copies); left: "
          + (", ".join(f"{n} {r}" for r, n in sorted(left.items())) or "none"))
    return 1 if fails else 0


def main() -> None:
    if len(sys.argv) == 4 and sys.argv[1] == "plan":
        raise SystemExit(show_plan(Path(sys.argv[2]), Path(sys.argv[3])))
    if len(sys.argv) == 5 and sys.argv[1] == "check":
        raise SystemExit(check(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])))
    raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
