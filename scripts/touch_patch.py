"""Tap highlights: every touch-feedback plate in an archive gets the theme's look, at build time.

While a finger is on a control the HOME Menu fades in a plate over it (P_BtnTouch on buttons, rows and
tiles; P_TouchEff on footer hints and the lock screen's Back; P_ArwEffTouch on page arrows;
P_BtnFocusTouch on slider knobs; P_EffectDecideTouch, the parental-controls ripple). Stock, the plate
is palette slot 41 (the touch cyan, about #0BD5FA on Basic Dark) at pane alpha 32 (12.5%), mostly
square. Every animation on these plates only fades or sizes them (checked 2026-11-09; the lock Back's
colour animation switches C_Id, which picks among the C_W slots), so a layout patch sticks:
  - usd C_W [0, 0, 0, 0] (palette off in every state) and material #0974E0, the selected-row fill
    (the sidebar's touch plate, approved on the console 2026-11-09), so a tap shows that blue at 12.5%;
  - S_RoundRadius: what the part's layout already sets for that plate (tiles 12/10, avatars 198,
    sidebar rows and cards 14), else the stock radius when it is at least 14 (round dock buttons, page
    arrows, the ripple), else 14 (the theme's row and button radius);
  - footer hints (common FooterBtn, lock EntBtnBack): 50 px tall (stock 62) with radius 25, a capsule
    the height of the baked hint pill; the menu sets the width from the hint;
  - the ripple's drop-shadow glow off (as on the focus cursor).
A plate whose material the layout JSON already sets keeps that colour (Quick Settings' rows: P_BtnTouch is also
the focus ring plate there, #0A84FF); the check then expects that colour.
Generated from systemData like the animation patches, so nothing from the console lands in src/.

Usage: python -I scripts/touch_patch.py check <patched.szs> <stock.szs> <src layout.json>
  checks every plate in the patched archive against the plan; exits 1 on any mismatch
"""
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bflan_dump as bd  # noqa: E402
import style  # noqa: E402

TOUCH = ("P_BtnTouch", "P_TouchEff", "P_ArwEffTouch", "P_BtnFocusTouch", "P_EffectDecideTouch")
FILL = style.value("accent-fill")[2:]   # the accent fill (#0974E0 / #0070EB) as the layout JSON's BBGGRR
RADIUS = 14
CAPSULE = {"FooterBtn": 50, "EntBtnBack": 50}   # layout -> plate height (radius = half)
PANES = (b"pan1", b"pic1", b"txt1", b"wnd1", b"prt1", b"bnd1")


def read_layout(d: bytes) -> dict[str, dict]:
    """Panes of a BFLYT (v8+): name -> {kind, w, h, material, black, white, usd}."""
    pos, mats, panes, last = struct.unpack_from("<H", d, 6)[0], [], {}, None
    for _ in range(struct.unpack_from("<H", d, 0x10)[0]):
        magic, size = d[pos:pos + 4], struct.unpack_from("<I", d, pos + 4)[0]
        if magic == b"mat1":
            n = struct.unpack_from("<H", d, pos + 8)[0]
            for mo in struct.unpack_from(f"<{n}I", d, pos + 12):
                m = pos + mo  # name[28], flags, u32, black RGBA, white RGBA
                mats.append((d[m:m + 28].split(b"\0")[0].decode(), d[m + 36:m + 40].hex().upper(), d[m + 40:m + 44].hex().upper()))
        elif magic in PANES:
            last = d[pos + 12:pos + 36].split(b"\0")[0].decode()
            w, h = struct.unpack_from("<2f", d, pos + 0x4C)
            p = {"kind": magic.decode(), "w": w, "h": h, "material": None, "usd": {}}
            if magic == b"pic1":
                mi = struct.unpack_from("<H", d, pos + 0x64)[0]
                if mi < len(mats):
                    p["material"], p["black"], p["white"] = mats[mi]
            panes[last] = p
        elif magic == b"usd1" and last in panes:
            for i in range(struct.unpack_from("<H", d, pos + 8)[0]):
                e = pos + 12 + i * 12
                name_off, data_off, count, typ = struct.unpack_from("<IIHB", d, e)
                name = d[e + name_off:d.index(b"\0", e + name_off)].decode()
                fmt = "i" if typ == 1 else "f" if typ == 2 else None
                if fmt:
                    panes[last]["usd"][name] = list(struct.unpack_from(f"<{count}{fmt}", d, e + data_off))
        pos += size
    return panes


def layouts(szs: Path) -> dict[str, bytes]:
    return {n: d for n, d in bd.sarc(bd.yaz0(szs.read_bytes())).items() if n.endswith(".bflyt")}


def set_radius(layout: dict, fname: str, pane: str) -> float | None:
    """S_RoundRadius the theme's layout JSON already gives this pane, if any."""
    for f in layout.get("Files", []):
        if f.get("FileName") == fname:
            for p in f.get("Patches", []):
                if p.get("PaneName") == pane:
                    for u in p.get("UsdPatches", []):
                        if u.get("PropName") == "S_RoundRadius":
                            return float(u["PropValues"][0])
    return None


def own_colour(layout: dict, fname: str, material: str | None) -> tuple[str, str] | None:
    """(black, white) as RRGGBBAA hex if the layout JSON already sets this material, else None."""
    def rgba(c: str) -> str:  # layout JSON colours are AABBGGRR
        c = c.upper()
        return c[6:8] + c[4:6] + c[2:4] + c[0:2]
    for f in layout.get("Files", []):
        if f.get("FileName") == fname:
            for m in f.get("Materials") or []:
                if m.get("MaterialName") == material:
                    return rgba(m["ForegroundColor"]), rgba(m["BackgroundColor"])
    return None


def plan(stock: Path, layout: dict) -> list[dict]:
    """One entry per touch plate in the stock archive: what the theme makes of it."""
    out = []
    for fname, data in sorted(layouts(stock).items()):
        name = fname[len("blyt/"):-len(".bflyt")]
        for pane, p in read_layout(data).items():
            if pane not in TOUCH or p["kind"] != "pic1" or "C_W" not in p["usd"]:
                continue
            stock_r = (p["usd"].get("S_RoundRadius") or [0])[0]
            colour = own_colour(layout, fname, p["material"])
            rgb = FILL[4:6] + FILL[2:4] + FILL[0:2]  # BBGGRR -> RRGGBB
            item = {"file": fname, "layout": name, "pane": pane, "material": p["material"], "w": p["w"], "h": p["h"],
                    "glow_off": "S_DropShadowColorSelect" in p["usd"], "height": None, "own": False,
                    "colour": colour if colour and colour != (rgb + "00", rgb + "FF") else None}
            if name in CAPSULE:
                item["height"] = CAPSULE[name]
                item["radius"] = CAPSULE[name] / 2
            elif (r := set_radius(layout, fname, pane)) is not None:
                item["radius"], item["own"] = r, True
            else:
                item["radius"] = stock_r if stock_r >= RADIUS else RADIUS
            out.append(item)
    return out


def merge(layout: dict, stock: Path) -> list[dict]:
    """Add the tap-plate patch for every plate in `stock` to `layout` (a layout JSON dict), keeping
    whatever the layout already sets for a plate. Returns the plan."""
    items = plan(stock, layout)
    files = layout.setdefault("Files", [])
    for it in items:
        f = next((x for x in files if x.get("FileName") == it["file"]), None)
        if f is None:
            f = {"FileName": it["file"], "Patches": []}
            files.append(f)
        patches = f.setdefault("Patches", [])
        p = next((x for x in patches if x.get("PaneName") == it["pane"]), None)
        if p is None:
            p = {"PaneName": it["pane"]}
            patches.append(p)
        usd = p.setdefault("UsdPatches", [])
        have = {u["PropName"] for u in usd}
        add = [("C_W", ["0", "0", "0", "0"], 1), ("S_RoundRadius", [f"{it['radius']:g}"], 2)]
        if it["glow_off"]:
            add += [("S_DropShadowColorSelect", ["0"], 1), ("S_DropShadowColor", ["0", "0", "0", "0"], 2)]
        usd += [{"PropName": n, "PropValues": v, "type": t} for n, v, t in add if n not in have]
        if it["height"] and "Size" not in p:
            p["Size"] = {"X": it["w"], "Y": it["height"]}
        mats = f.setdefault("Materials", [])
        if it["material"] and not any(m.get("MaterialName") == it["material"] for m in mats):
            mats.append({"MaterialName": it["material"], "ForegroundColor": "00" + FILL, "BackgroundColor": "FF" + FILL})
    return items


def check(patched: Path, stock: Path, src_layout: Path) -> int:
    items = plan(stock, style.load(src_layout))
    new = {n: read_layout(d) for n, d in layouts(patched).items()}
    rgb = FILL[4:6] + FILL[2:4] + FILL[0:2]  # BBGGRR -> RRGGBB
    fails, radii = 0, set()
    for it in items:
        p = new.get(it["file"], {}).get(it["pane"])
        problems = []
        if p is None:
            problems.append("pane missing")
        else:
            u = p["usd"]
            if u.get("C_W") != [0, 0, 0, 0]:
                problems.append(f"C_W={u.get('C_W')}")
            r = (u.get("S_RoundRadius") or [None])[0]
            if r is None or abs(r - it["radius"]) > 1e-3:
                problems.append(f"radius {r} (want {it['radius']:g})")
            black, white = it["colour"] or (rgb + "00", rgb + "FF")
            if p.get("black") != black or p.get("white") != white:
                problems.append(f"material {p.get('black')}/{p.get('white')} (want {black}/{white})")
            if it["glow_off"] and (u.get("S_DropShadowColorSelect") != [0] or u.get("S_DropShadowColor") != [0, 0, 0, 0]):
                problems.append("glow on")
            if it["height"] and abs(p["h"] - it["height"]) > 1e-3:
                problems.append(f"height {p['h']:g} (want {it['height']})")
        label = f"{it['layout']} {it['pane']}"
        if problems:
            fails += 1
            print(f"  FAIL  tap plate {label}  {'; '.join(problems)}")
        else:
            radii.add(f"{it['radius']:g}")
            if it["height"]:
                print(f"  ok    tap plate {label}: {it['height']} px capsule, radius {it['radius']:g}, #0974E0, palette off")
            if it["colour"]:
                print(f"  ok    tap plate {label}: the layout's own colour #{it['colour'][1]}, radius {it['radius']:g}, palette off")
    ok = len(items) - fails
    own = sum(1 for it in items if it["colour"])
    print(f"  {'ok  ' if not fails else 'FAIL'}  tap plates in {patched.name}: {ok} of {len(items)} "
          f"{'#0974E0' if not own else f'#0974E0 or their own colour ({own})'}, palette off, "
          f"rounded (radius {', '.join(sorted(radii, key=float))})")
    return 1 if fails or not items else 0


def main() -> None:
    if len(sys.argv) != 5 or sys.argv[1] != "check":
        raise SystemExit(__doc__)
    raise SystemExit(check(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])))


if __name__ == "__main__":
    main()
