"""Accent colour: every pane of an archive that takes the system theme's accent gets the theme's blue, at build time.

The HOME Menu colours panes from the system palette through user data: C_W / C_B hold one palette slot per colour
state (C_Id picks the state; some animations switch it), and the slot's colour replaces the material's white / black
RGB (the material's alpha stays: a slider's cut-off part stays clear). Slot 0 = palette off: the material's own
colour shows. On Basic Black the accent, slot 18, is mint #00FFC9 (the brightness slider's fill, measured on the
console 2026-11-08), and slot 20 is what the menu draws on top of it (check marks, labels on accent buttons). For
every pane that takes slot 18 or 20:
  - those states are switched off (18 / 20 -> 0); every other state keeps its slot (white, greys, the disabled look);
  - the material colour on that side (white for C_W, black for C_B) gets the theme's colour, RGB only, alpha as stock:
      slot 18 on text: #54A9FF (the theme's accent text: 6.7:1 on the wallpaper's navy, where #0A84FF is 4.6:1)
      slot 18 on pictures: #0A84FF (fills, bars, check circles, buttons), except glyphs that sit in a line of text
        (GLYPHS), which take the text blue
      slot 20: white (marks and labels on the blue)
      SPECIAL lists the exceptions (labels on accent plates that use slot 91, an icon on a selected row's blue fill:
        white)
    By role (design/roles.json): the accent, the accent text, and three that only differ in light: in a layout with
    something white on the accent (slot 20, or a SPECIAL white), the accent pictures are plates under a white label,
    which take `accent-button` (light #0070EB, so white on it reads 4.65:1); text in dialog layouts ("Dlg" in the
    name) takes `accent-text-popup` (light #005CBF on the white popup); other text in the archives that draw on the
    wallpaper gradient (GRADIENT_ARCHIVES: the HOME Menu's other screens, the system apps) takes
    `accent-text-gradient` (light #005CBF: #0069DB reads 4.05:1 there, LightStyle.md 4.3). In dark all three equal the
    accent / accent text.
  - panes the layout JSON already colours (its UsdPatches C_W / C_B for that side, its Materials) are left to it;
    panes without a material (null panes) have nothing to colour and are left as they are; SKIP_LAYOUTS keeps some
    layouts of an archive stock.
Part-instance overrides (prt1) can set a child's slots too and win over the part's own; layout JSON can't edit them,
so the few that take slot 18 / 20 stay mint on the installer-patched screens (Settings: Time Zone rows, five
parental-controls values, that feature's setup-complete OK button; User page: three friend-suggestion tab icons).
A state that was already 0 in stock shows the material colour too; `plan` lists such panes. Animations that key a
changed material's colour would override it once the palette is off; `plan` and `check` look for them (none in
Set.szs, 2026-11-10).
Generated from systemData like the tap plates (touch_patch.py), so nothing from the console lands in src/.

Usage: python -I scripts/accent_patch.py plan <stock.szs> <src layout.json>
       python -I scripts/accent_patch.py check <patched.szs> <stock.szs> <src layout.json>
         check exits 1 on any mismatch or if the plan is empty
"""
import io
import json
import struct
import sys
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bflan_dump as bd  # noqa: E402
import style  # noqa: E402

ACCENT, ON_ACCENT = 18, 20


def _rgb(role: str) -> str:
    """RRGGBB of a design/roles.json role (AABBGGRR) for STYLE."""
    v = style.value(role)
    return v[6:8] + v[4:6] + v[2:4]


# RRGGBB: the accent on pictures, the accent text, white on the accent (the same in both styles); plates under a
# white label, text in dialogs and text on the wallpaper gradient (equal to FILL / TEXT in dark)
FILL, TEXT, WHITE = _rgb("accent"), _rgb("accent-text"), "FFFFFF"
BUTTON, TEXT_POPUP, TEXT_GRADIENT = _rgb("accent-button"), _rgb("accent-text-popup"), _rgb("accent-text-gradient")
# archives whose screens draw on the wallpaper gradient (extras.json's BgNml; the system apps' common.szs too): their
# text that isn't in a dialog takes TEXT_GRADIENT (light stage 3: the HOME Menu's other screens; stage 5: the apps)
SYSAPPS = ("0100000000001001", "0100000000001002", "0100000000001004", "0100000000001005", "0100000000001006",
           "0100000000001012", "0100000000001015", "0100000000001048")
GRADIENT_ARCHIVES = {("0100000000001000", a) for a in ("Vgc.szs", "SaveMove.szs", "DataTransfer.szs", "Migration.szs",
                                                       "Interrupt.szs", "Gift.szs", "Eula.szs")} \
    | {(t, a) for t, arcs in (("0100000000001001", ("Auth.szs",)),
                              ("0100000000001002", ("dataDelete.szs", "entry.szs", "initialize.szs")),
                              ("0100000000001004", ("DataErase.szs",)), ("0100000000001005", ("Error.szs",)),
                              ("0100000000001006", ("NetConnect.szs",)), ("0100000000001015", ("maintenance.szs",)),
                              ("0100000000001048", ("Splay.szs",))) for a in arcs} \
    | {(t, "common.szs") for t in SYSAPPS}
# pictures that sit in a line of text or beside their own label (digits, inline arrows, status and key icons): they
# take the text blue, like their label
GLYPHS = {
    ("AlarmNumL", "P_GTNum_00"), ("AlarmTime", "P_Colon"), ("AlarmTime", "P_Dot"), ("AlarmTime", "P_Comma"),
    ("AlarmTime", "P_A"), ("AlarmTime", "P_P"), ("AlarmTime", "P_M"), ("BtnSlotNum2", "P_ArwU"), ("BtnSlotNum2", "P_ArwD"),
    ("MeterDataMngSide", "P_Enough"), ("SetStoryDataStatusSide", "P_IcoCloud"), ("SetStoryDataStatusSide", "P_IcoLocal"),
    ("SetCntDataMngScan", "P_ResultIcon"), ("SetBtnListAlarm", "P_Notice"),
    ("BtnNavHorizonPictChangeColor_Root", "P_Pict"), ("NtfBtnSearchChannel", "P_IcoSearch"),
    ("NtfBtnChannelListCheckLine", "P_IcoPlus"), ("BtnExpand", "P_Key"),
}
# layouts left stock per archive (title ID, archive name), found from the stock archive's path:
#   Album: the full-screen view and video trimming stay Nintendo's (user, 2026-11-10);
#   Controllers: the console drawing's and the Change Grip/Order frames' key icons draw their normal look (black disc)
#   from the same material colour the accent state would need, so one colour can't keep the two apart; Change
#   Grip/Order (CtrlApplet) is still stock, light-themed, anyway
SKIP_LAYOUTS = {
    ("010000000000100D", "PhotoViewer.szs"): {"PvrDetailBase", "PvrVwrTrimming"},
    ("0100000000001003", "Controller.szs"): {"CtrlConsole", "CtrlFrame", "CtrlFrameInfo"},
}
# panes that don't follow the rule above: palette slot -> colour
SPECIAL = {
    ("NtfBtnNewsMore", "T_00"): {91: WHITE},         # label on an accent plate (its icon is white): white on the blue
    ("BtnIslandCenterIcon", "T_00"): {91: WHITE},    # the same on the User page's centre-icon button
    ("NtfBtnNavAddChannel", "P_Icon"): {ACCENT: WHITE},  # News add-channel icon, on the selected row's blue fill
}
PANES = (b"pan1", b"pic1", b"txt1", b"wnd1", b"prt1", b"bnd1")


def read_layout(d: bytes) -> dict[str, dict]:
    """Panes of a BFLYT (v8+): name -> {kind, material, black, white (RRGGBBAA), usd}."""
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
            p = {"kind": magic.decode(), "material": None, "black": None, "white": None, "usd": {}}
            mi = None
            if magic == b"pic1":
                mi = struct.unpack_from("<H", d, pos + 0x64)[0]
            elif magic == b"txt1":
                mi = struct.unpack_from("<H", d, pos + 0x58)[0]
            elif magic == b"wnd1":  # content: 4 vertex colours, material index (layout varies: bounds-checked)
                content = pos + struct.unpack_from("<I", d, pos + 0x54 + 0x10)[0]
                if content + 18 <= pos + size:
                    mi = struct.unpack_from("<H", d, content + 16)[0]
            if mi is not None and mi < len(mats):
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


def archive(szs: Path) -> dict[str, bytes]:
    return bd.sarc(bd.yaz0(szs.read_bytes()))


def json_patch(layout: dict, fname: str, pane: str) -> dict:
    for f in layout.get("Files", []):
        if f.get("FileName") == fname:
            for p in f.get("Patches", []):
                if p.get("PaneName") == pane:
                    return p
    return {}


def json_material(layout: dict, fname: str, material: str | None) -> bool:
    for f in layout.get("Files", []):
        if f.get("FileName") == fname:
            if any(m.get("MaterialName") == material for m in f.get("Materials") or []):
                return True
    return False


def colour_anims(files: dict[str, bytes], layout: str, material: str) -> list[str]:
    """Tracks in the layout's animations that key this material's black or white RGB (FLMC targets 0-2 / 4-6)."""
    out = []
    for n in sorted(files):
        if not (n.startswith(f"anim/{layout}_") and n.endswith(".bflan")):
            continue
        buf = io.StringIO()
        with redirect_stdout(buf):
            bd.dump(files[n])
        for ln in buf.getvalue().splitlines():
            t = ln.split()
            if len(t) > 4 and t[0] == "mat" and t[1] == material and t[2] == "FLMC" and t[4] in ("0", "1", "2", "4", "5", "6"):
                out.append(f"{n[5:-6]}: {ln.strip()}")
    return out


def title_id(stock: Path) -> str | None:
    """The title ID folder in an archive's path (build/applets/<tid>/..., build/sysdata/<tid>/...)."""
    return next((p.upper() for p in stock.parts if len(p) == 16 and all(c in "0123456789ABCDEFabcdef" for c in p)), None)


def skipped_layouts(stock: Path) -> set[str]:
    """SKIP_LAYOUTS entry for an archive, by the title ID folder in its path and its file name."""
    tid = title_id(stock)
    return SKIP_LAYOUTS.get((tid, stock.name), set()) if tid else set()


def on_gradient(stock: Path) -> bool:
    """The archive draws its screens on the wallpaper gradient (GRADIENT_ARCHIVES)."""
    return (title_id(stock), stock.name) in GRADIENT_ARCHIVES


def white_on_accent(layout: str, pane: str, p: dict) -> bool:
    """The pane draws white on the accent: it takes slot 20, or SPECIAL turns one of its slots white."""
    slots = {s for k in ("C_W", "C_B") if isinstance(v := p["usd"].get(k), list) for s in v}
    special = SPECIAL.get((layout, pane), {})
    return ON_ACCENT in slots or any(s in slots and c == WHITE for s, c in special.items())


def plan(stock: Path, layout: dict) -> list[dict]:
    """One entry per pane taking slot 18 or 20 in the stock archive: what the theme makes of it."""
    files = archive(stock)
    skip = skipped_layouts(stock)
    gradient = on_gradient(stock)
    out = []
    for fname in sorted(n for n in files if n.startswith("blyt/") and n.endswith(".bflyt")):
        name = fname[len("blyt/"):-len(".bflyt")]
        if name in skip:
            continue
        panes = read_layout(files[fname])
        users: dict[str, list[str]] = {}
        for pn, p in panes.items():
            if p["material"]:
                users.setdefault(p["material"], []).append(pn)
        on_accent = any(white_on_accent(name, pn, p) for pn, p in panes.items())
        popup = "Dlg" in name
        for pane, p in panes.items():
            if p["kind"] == "txt1" or (name, pane) in GLYPHS:
                accent, role = (TEXT_POPUP, "text in dialogs") if popup else \
                    (TEXT_GRADIENT, "text on the gradient") if gradient else (TEXT, "text")
            else:
                accent, role = (BUTTON, "under white labels") if on_accent else (FILL, "fill")
            repl = {ACCENT: accent, ON_ACCENT: WHITE}
            repl.update(SPECIAL.get((name, pane), {}))
            roles = {ACCENT: role, ON_ACCENT: "white on blue"}
            roles.update({s: "special" for s in SPECIAL.get((name, pane), {})})
            # C_W and C_B share one state index (C_Id): a state is in use if either list names a slot there
            lists = [v for k in ("C_W", "C_B") if isinstance(v := p["usd"].get(k), list)]
            used = max((i for v in lists for i, s in enumerate(v) if s), default=-1)
            sides = {}
            for key, side in (("C_W", "white"), ("C_B", "black")):
                slots = p["usd"].get(key)
                hits = {s for s in slots if s in repl} if isinstance(slots, list) else set()
                if not hits:
                    continue
                colours = {repl[s] for s in hits}
                if len(colours) > 1:
                    raise SystemExit(f"{name} {pane} {key}={slots}: slots {sorted(hits)} want different colours on one side, decide by hand")
                rgb = colours.pop()
                stock_rgb = ((p["white"] if side == "white" else p["black"]) or "")[:6]
                # states that were palette-off already show the material colour too: listed where that colour changes
                zero = [i for i, s in enumerate(slots) if s == 0 and i <= used] if stock_rgb != rgb else []
                sides[key] = {"side": side, "slots": slots, "new": [0 if s in hits else s for s in slots], "replaced": sorted(hits),
                              "rgb": rgb, "zero_states": zero, "role": roles[min(hits)]}
            if not sides:
                continue
            jp = json_patch(layout, fname, pane)
            own_usd = {u.get("PropName") for u in jp.get("UsdPatches", [])} & {"C_W", "C_B"}
            out.append({"file": fname, "layout": name, "pane": pane, "kind": p["kind"], "material": p["material"],
                        "skip": not p["material"],  # null panes etc.: no material to colour, left as they are
                        "black": p["black"], "white": p["white"], "sides": sides, "own_usd": sorted(own_usd),
                        "own_material": json_material(layout, fname, p["material"]),
                        "shared": [u for u in users.get(p["material"], []) if u != pane],
                        "anims": colour_anims(files, name, p["material"]) if p["material"] else []})
    return out


def to_json(rgba: str) -> str:
    """RRGGBBAA -> the layout JSON's AABBGGRR."""
    return rgba[6:8] + rgba[4:6] + rgba[2:4] + rgba[0:2]


def target_colours(it: dict) -> tuple[str, str]:
    """(black, white) RRGGBBAA after the patch: stock alpha, theme RGB on the changed sides."""
    black, white = it["black"], it["white"]
    for key, s in it["sides"].items():
        if key in it["own_usd"]:
            continue
        if s["side"] == "white":
            white = s["rgb"] + white[6:8]
        else:
            black = s["rgb"] + black[6:8]
    return black, white


def merge(layout: dict, stock: Path) -> list[dict]:
    """Add the accent patch for every slot-18/20 pane in `stock` to `layout` (a layout JSON dict), keeping whatever
    the layout already sets. Returns the plan."""
    items = [it for it in plan(stock, layout) if not it["skip"]]
    files = layout.setdefault("Files", [])
    for it in items:
        if it["anims"]:
            raise SystemExit(f"{it['layout']} {it['pane']}: animations key its material colour, patch them first: {it['anims']}")
        todo = [k for k in it["sides"] if k not in it["own_usd"]]
        if not todo:
            continue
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
        for key in todo:
            usd.append({"PropName": key, "PropValues": [str(v) for v in it["sides"][key]["new"]], "type": 1})
        if it["material"] and not it["own_material"]:
            black, white = target_colours(it)
            f.setdefault("Materials", []).append(
                {"MaterialName": it["material"], "ForegroundColor": to_json(black), "BackgroundColor": to_json(white)})
    return items


def show_plan(stock: Path, src_layout: Path) -> int:
    items = plan(stock, style.load(src_layout))
    for it in items:
        sides = "; ".join(f"{k} {s['slots']} -> {s['new']} #{s['rgb']}" for k, s in it["sides"].items())
        if it["skip"]:
            print(f"{it['layout']:28} {it['pane']:20} {it['kind']} skipped: no material ({sides.split(' -> ')[0]})")
            continue
        notes = []
        if it["own_usd"]:
            notes.append(f"layout JSON sets {','.join(it['own_usd'])}")
        if it["own_material"]:
            notes.append("layout JSON sets the material")
        if it["shared"]:
            notes.append(f"material shared with {','.join(it['shared'])}")
        zero = [f"{k} {s['zero_states']}" for k, s in it["sides"].items() if s["zero_states"]]
        if zero:
            notes.append(f"stock palette-off states {' '.join(zero)}")
        if it["anims"]:
            notes.append(f"COLOUR ANIMS {it['anims']}")
        print(f"{it['layout']:28} {it['pane']:20} {it['kind']} {sides}" + (f"  ({'; '.join(notes)})" if notes else ""))
    done = [it for it in items if not it["skip"]]
    print(f"{len(done)} panes in {len({it['layout'] for it in done})} layouts ({len(items) - len(done)} skipped)")
    return 0


def check(patched: Path, stock: Path, src_layout: Path) -> int:
    items = [it for it in plan(stock, style.load(src_layout)) if not it["skip"]]
    new = {n: read_layout(d) for n, d in archive(patched).items() if n.startswith("blyt/")}
    fails = 0
    counts = {}   # (role, rgb) -> sides done
    for it in items:
        p = new.get(it["file"], {}).get(it["pane"])
        problems = []
        if p is None:
            problems.append("pane missing")
        else:
            for key, s in it["sides"].items():
                got = p["usd"].get(key)
                if isinstance(got, list) and set(s["replaced"]) & set(got):
                    problems.append(f"{key}={got} still takes slot(s) {s['replaced']}")
                if key not in it["own_usd"] and got != s["new"]:
                    problems.append(f"{key}={got} (want {s['new']})")
            if it["material"] and not it["own_material"]:
                black, white = target_colours(it)
                if p["black"] != black or p["white"] != white:
                    problems.append(f"material {p['black']}/{p['white']} (want {black}/{white})")
            if it["anims"]:
                problems.append(f"colour animations {it['anims']}")
        if problems:
            fails += 1
            print(f"  FAIL  accent {it['layout']} {it['pane']}  {'; '.join(problems)}")
        else:
            for key, s in it["sides"].items():
                if key not in it["own_usd"]:
                    k = (s["role"], s["rgb"])
                    counts[k] = counts.get(k, 0) + 1
    own = sum(1 for it in items if all(k in it["own_usd"] for k in it["sides"]))
    order = ("fill", "under white labels", "text", "text in dialogs", "text on the gradient", "white on blue", "special")
    done = ", ".join(f"{n} #{rgb} {role}" for (role, rgb), n in sorted(counts.items(), key=lambda kv: order.index(kv[0][0])))
    print(f"  {'ok  ' if not fails else 'FAIL'}  accent panes in {patched.name}: {len(items) - fails} of {len(items)} off the "
          f"palette accent ({done or 'none by the generator'}, {own} set by the layout JSON)")
    return 1 if fails or not items else 0


def main() -> None:
    if len(sys.argv) == 4 and sys.argv[1] == "plan":
        raise SystemExit(show_plan(Path(sys.argv[2]), Path(sys.argv[3])))
    if len(sys.argv) == 5 and sys.argv[1] == "check":
        raise SystemExit(check(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])))
    raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
