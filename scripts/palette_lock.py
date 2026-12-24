"""Theme-toggle lock: panes that still take a colour from the system theme's palette get the theme's own colour, so
switching Settings > Themes to Basic White doesn't recolour the theme (user 2026-11-10: "the native switcher ...
just makes some fonts dark"; a theme can't hide or disable the switcher, Settings' list and actions are code).

The palette (Basic Black / Basic White values for each slot) lives in the HOME Menu program, not in a file the theme can
read or change, so slots are locked by role, to the colour they show on Basic Black or the design token for that role:
  text      9, 71 primary -> white; 12, 74, 107, 21 secondary -> #EBEBF5 at 60% (the tokens' secondary);
            77 (the dialogs' mint) -> #54A9FF (the accent text, as accent_patch.py gives slot 18)
  pictures  9, 71 (white glyphs) -> white; 1 (list-row focus plates) -> #1C1C1E (the tokens' card colour, its focus
            fade gives the 86%); 44 (grey sheets) -> #464646 (Basic Black's, measured on the console); 77 (the dialogs'
            mint, which accent_patch.py's slot 18 / 20 sweep didn't cover) -> #0A84FF
For each side (C_W -> the material's white, C_B -> its black) whose table slots map to one colour: those entries 0
(palette off) and that material colour set (RGB, and alpha where the role has one; else as stock). Other states on that
side keep their own slot (round 2, 2026-11-11: the status bar, footer hints and clock digits are [9, 75, 4] /
[9, 71, 4], white plus two other states); such a partial lock changes RGB only (the material's alpha shows in every
state) and only where states already palette-off keep their colour. Left as they are (and listed by `plan`): sides
the layout JSON or an earlier generator sets (touch_patch.py, accent_patch.py run first), sides with no slot in the
table or table slots that map to different colours (state changes one material colour can't keep), materials an
animation recolours, materials another pane shares with a different result and accent_patch.py's SKIP_LAYOUTS.
In the light style text takes four more slots (TEXT_LIGHT: 91, 100, 116, 35), so it is black or the secondary grey
whatever the system setting. Generated from systemData like the other patches; nothing lands in src/.

How the palette draws (console, 2026-11-15): a slot tints the material rather than replacing it, so a white material
shows the slot's colour and a black one stays black in every state. A part instance that overrides a child with its own
pane copy (prt1) draws that copy with a material of the parent layout, which this lock (and any patch of the part's
layout) doesn't reach: patch the parent's material by name (HudBatteryNum's three P_GTNum_00 copies, light).
An instance that overrides only the child's user data draws the part's own material under its own slot, so a lock
that darkens the material darkens it too (light stage 3, 2026-11-16: the interrupt screens' buttons take slot 4 on a
black dim and would draw black; dialog buttons take the accent slot 77 and would draw black). In light, a side is left
on the palette when some instance gives that pane a slot the table maps to another colour or not at all
(instance_slots): Basic Light's own colours then show, as stock. The rule is light only, so dark keeps its 1.0.0
output (its label and glyph targets are the stock white, so most of its locks never changed a material anyway).

Usage: python -I scripts/palette_lock.py plan <stock.szs> <src layout.json>
       python -I scripts/palette_lock.py check <patched.szs> <stock.szs> <src layout.json>
"""
import io
import json
import struct
import sys
from collections import defaultdict
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import accent_patch as ap  # noqa: E402
import bflan_dump as bd  # noqa: E402
import prt_patch as pp  # noqa: E402
import style  # noqa: E402
import touch_patch  # noqa: E402

def _colour(role: str) -> tuple[str, int | None]:
    """(RRGGBB, alpha) of a design/roles.json role for STYLE; alpha None (the material's own stays) when opaque."""
    v = style.value(role)
    a = int(v[:2], 16)
    return v[6:8] + v[4:6] + v[2:4], (None if a == 0xFF else a)


# by role (design/roles.json): text 9 / 71 the label, pictures 9 / 71 glyphs (both white in dark), secondary text,
# the dialogs' slot 77 as blue text in popups and as the accent, list-row focus plates as cards, grey sheets
LABEL, GLYPH, SECONDARY = _colour("label"), _colour("glyph"), _colour("secondary")
ACCENT_TEXT, CARD, SHEET, ACCENT_FILL = _colour("accent-text-popup"), _colour("card-opaque"), _colour("sheet"), _colour("accent")
TEXT = {9: LABEL, 71: LABEL, 12: SECONDARY, 74: SECONDARY, 107: SECONDARY, 21: SECONDARY, 77: ACCENT_TEXT}
PICTURE = {9: GLYPH, 71: GLYPH, 1: CARD, 44: SHEET, 77: ACCENT_FILL}
# Light only: text slots the system draws white or near-white under Basic Dark that sit on the theme's light surfaces:
# 91 names and titles on cards (the News article's side cards, the friend list, Player Select's add-user names), 100 the
# News article's body, 116 / 35 secondary lines on friend and channel cards. Locked so they read black whatever the
# setting (user 2026-11-15: "replace all white fonts with black unless they are on a dark background"); the white-on-
# accent labels on slot 91 are accent_patch.py's (SPECIAL), which runs first, so this lock leaves them.
TEXT_LIGHT = {**TEXT, 91: LABEL, 100: LABEL, 116: SECONDARY, 35: SECONDARY}
ROLE = {}   # names for the reports (dark's label and glyph are the same colour: "white")
for _t, _n in ((LABEL, "white" if LABEL == GLYPH else "label"), (GLYPH, "glyph"), (SECONDARY, "secondary"),
               (ACCENT_TEXT, "accent text"), (CARD, "card plate"), (SHEET, "sheet plate"), (ACCENT_FILL, "accent fill")):
    ROLE.setdefault(_t, _n)


def _usd_slots(d: bytes, pos: int) -> dict[str, list[int]]:
    """C_W / C_B of the usd1 block at d[pos]."""
    out = {}
    if d[pos:pos + 4] != b"usd1":
        return out
    for i in range(struct.unpack_from("<H", d, pos + 8)[0]):
        e = pos + 12 + i * 12
        name_off, data_off, count, typ = struct.unpack_from("<IIHB", d, e)
        name = d[e + name_off:d.index(b"\0", e + name_off)].decode()
        if typ == 1 and name in ("C_W", "C_B"):
            out[name] = list(struct.unpack_from(f"<{count}i", d, e + data_off))
    return out


def instance_slots(stock: Path, cleared: set = frozenset()) -> dict[tuple[str, str], dict[str, set[int]]]:
    """(part layout, pane) -> {"C_W" / "C_B": slots}: the palette slots part instances anywhere in the archive give that
    pane through their own user data (prt1 entries without a pane copy: such an instance draws its slot over the part's
    own material; a pane copy draws a parent-layout material instead, copy_lock.py's business). Overrides the build
    clears (`cleared`: (layout, instance, pane), prt_patch.cleared_user_data) don't count."""
    d = bd.yaz0(stock.read_bytes())
    out: dict = defaultdict(lambda: defaultdict(set))
    for k, (b, e) in pp.sarc_files(d).items():
        if not (k.startswith("blyt/") and k.endswith(".bflyt")):
            continue
        for inst, sec in pp.instances(d, b, e).items():
            count = struct.unpack_from("<I", d, sec + 0x54)[0]
            tail = sec + 0x60 + count * pp.ENTRY
            part = d[tail:tail + 24].split(b"\0")[0].decode(errors="replace")
            for i in range(count):
                ent = sec + 0x60 + i * pp.ENTRY
                child = d[ent:ent + 24].split(b"\0")[0].decode(errors="replace")
                pane_off, usd_off, _ = struct.unpack_from("<III", d, ent + 28)
                if not usd_off or pane_off or (k[len("blyt/"):-len(".bflyt")], inst, child) in cleared:
                    continue
                for key, slots in _usd_slots(d, sec + usd_off).items():
                    out[(part, child)][key] |= {s for s in slots if s}
    return out


def anim_colours(files: dict[str, bytes], layout: str) -> set[tuple[str, str]]:
    """(material, side) pairs whose RGB some animation of the layout keys (FLMC targets 0-2 black, 4-6 white)."""
    out = set()
    for n in sorted(files):
        if not (n.startswith(f"anim/{layout}_") and n.endswith(".bflan")):
            continue
        buf = io.StringIO()
        with redirect_stdout(buf):
            bd.dump(files[n])
        for ln in buf.getvalue().splitlines():
            t = ln.split()
            if len(t) > 4 and t[0] == "mat" and t[2] == "FLMC" and t[4] in ("0", "1", "2", "4", "5", "6"):
                out.add((t[1], "black" if t[4] in ("0", "1", "2") else "white"))
    return out


def plan(stock: Path, layout: dict, cleared: set = frozenset()) -> tuple[list[dict], dict]:
    """Items to lock (one per pane with at least one lockable side) and the counts of what was left, by reason.
    `cleared`: the part-instance overrides the build removes (prt_patch.cleared_user_data)."""
    files = ap.archive(stock)
    skip_layouts = ap.skipped_layouts(stock)
    light = style.current() == "light"
    inst = instance_slots(stock, cleared) if light else {}
    items, left = [], defaultdict(int)
    for fname in sorted(n for n in files if n.startswith("blyt/") and n.endswith(".bflyt")):
        name = fname[len("blyt/"):-len(".bflyt")]
        if name in skip_layouts:
            continue
        panes = ap.read_layout(files[fname])
        animated = None
        found = []
        text_table = TEXT_LIGHT if style.current() == "light" else TEXT
        for pane, p in panes.items():
            if p["kind"] not in ("pic1", "txt1", "wnd1") or not p["material"]:
                continue
            table = text_table if p["kind"] == "txt1" else PICTURE
            own = {u.get("PropName") for u in ap.json_patch(layout, fname, pane).get("UsdPatches", [])}
            if ap.json_material(layout, fname, p["material"]):
                own |= {"C_W", "C_B"}
            lists = [v for k in ("C_W", "C_B") if isinstance(v := p["usd"].get(k), list)]
            used = max((i for v in lists for i, s in enumerate(v) if s), default=-1)   # C_W / C_B share C_Id
            sides = {}
            for key, side in (("C_W", "white"), ("C_B", "black")):
                slots = p["usd"].get(key)
                live = {s for s in slots if s} if isinstance(slots, list) else set()
                if not live:
                    continue
                if key in own:
                    left["set by the layout JSON or another generator"] += 1
                    continue
                lockable = live & set(table)
                if not lockable:
                    left["slot not in the table"] += 1
                    continue
                targets = {table[s] for s in lockable}
                if len(targets) > 1:
                    left["slots with different colours (states)"] += 1
                    continue
                target = targets.pop()
                stock = p["white"] if side == "white" else p["black"]
                # light: instances that give this pane other slots draw them over the material, so it may only
                # change if every such slot means the same colour (module docstring)
                other = inst.get((name, pane), {}).get(key, set())
                changes = target[0] != stock[:6] or (target[1] is not None and f"{target[1]:02X}" != stock[6:8])
                if other and changes and any(table.get(s) != target for s in other):
                    left["instances give it other slots (light)"] += 1
                    continue
                # a partial lock (other states keep their palette slot): those states take the material's alpha too,
                # so only RGB may change; states already palette-off show the material colour, so it must stay
                if lockable != live and target[1] is not None and f"{target[1]:02X}" != stock[6:8]:
                    left["other states would change opacity"] += 1
                    continue
                if any(s == 0 and i <= used for i, s in enumerate(slots)) and stock[:6] != target[0]:
                    left["palette-off states would change colour"] += 1
                    continue
                if animated is None:
                    animated = anim_colours(files, name)
                if (p["material"], side) in animated:
                    left["colour animated"] += 1
                    continue
                sides[key] = {"side": side, "slots": slots, "new": [0 if s in lockable else s for s in slots],
                              "target": target, "partial": lockable != live}
            if sides:
                found.append({"file": fname, "layout": name, "pane": pane, "kind": p["kind"], "material": p["material"],
                              "black": p["black"], "white": p["white"], "sides": sides})
        # one material colour per (material, side): a side is dropped when another pane drawing the same material
        # would show the change (it is locked to a different colour, or draws that side with the palette off already);
        # panes that keep a palette slot on that side don't see the material's colour
        need = defaultdict(set)
        for it in found:
            for s in it["sides"].values():
                need[(it["material"], s["side"])].add(s["target"])
        locked = {(it["pane"], k) for it in found for k in it["sides"]}
        exposed = defaultdict(set)   # (material, side) -> panes drawing it with the palette off that we don't lock
        for pane, p in panes.items():
            if not p["material"]:
                continue
            for key, side in (("C_W", "white"), ("C_B", "black")):
                slots = p["usd"].get(key)
                if (pane, key) not in locked and not (isinstance(slots, list) and any(slots)):
                    exposed[(p["material"], side)].add(pane)
        for it in found:
            for key in list(it["sides"]):
                ms = (it["material"], it["sides"][key]["side"])
                if len(need[ms]) > 1 or exposed[ms] - {it["pane"]}:
                    del it["sides"][key]
                    left["material shared with another pane"] += 1
            if it["sides"]:
                items.append(it)
    return items, dict(left)


def target_colours(it: dict) -> tuple[str, str]:
    black, white = it["black"], it["white"]
    for s in it["sides"].values():
        rgb, alpha = s["target"]
        if s["side"] == "white":
            white = rgb + (f"{alpha:02X}" if alpha is not None else white[6:8])
        else:
            black = rgb + (f"{alpha:02X}" if alpha is not None else black[6:8])
    return black, white


def merge(layout: dict, stock: Path, parts: Path | None = None) -> list[dict]:
    """Add the lock for every lockable pane of `stock` to `layout` (run after touch_patch / accent_patch merges).
    `parts`: the archive's part-instance spec (build_applets.py), whose cleared overrides the light rule ignores."""
    items, _ = plan(stock, layout, pp.cleared_user_data(parts))
    files = layout.setdefault("Files", [])
    done_mats = set()
    for it in items:
        f = next((x for x in files if x.get("FileName") == it["file"]), None)
        if f is None:
            f = {"FileName": it["file"], "Patches": []}
            files.append(f)
        p = next((x for x in f.setdefault("Patches", []) if x.get("PaneName") == it["pane"]), None)
        if p is None:
            p = {"PaneName": it["pane"]}
            f["Patches"].append(p)
        usd = p.setdefault("UsdPatches", [])
        for key, s in it["sides"].items():
            usd.append({"PropName": key, "PropValues": [str(v) for v in s["new"]], "type": 1})
        if (it["file"], it["material"]) not in done_mats:
            done_mats.add((it["file"], it["material"]))
            black, white = target_colours(it)
            f.setdefault("Materials", []).append(
                {"MaterialName": it["material"], "ForegroundColor": ap.to_json(black), "BackgroundColor": ap.to_json(white)})
    return items


def build_layout(src_layout: Path, stock: Path) -> dict:
    """The layout JSON as the build sees it before the lock: src + tap plates + accent."""
    layout = style.load(src_layout)  # roles resolved for STYLE (scripts/style.py)
    touch_patch.merge(layout, stock)
    ap.merge(layout, stock)
    return layout


def show_plan(stock: Path, src_layout: Path) -> int:
    items, left = plan(stock, build_layout(src_layout, stock), pp.cleared_user_data(pp.spec_path(src_layout, stock.name)))
    roles = defaultdict(int)
    for it in items:
        for s in it["sides"].values():
            roles[ROLE[s["target"]]] += 1
    print(f"{len(items)} panes to lock ({', '.join(f'{n} {r}' for r, n in sorted(roles.items()))}); left: {left}")
    return 0


def check(patched: Path, stock: Path, src_layout: Path) -> int:
    # the spec build_applets.py applies to this archive (theme parts have none)
    items, left = plan(stock, build_layout(src_layout, stock), pp.cleared_user_data(pp.spec_path(src_layout, patched.name)))
    new = {n: ap.read_layout(d) for n, d in ap.archive(patched).items() if n.startswith("blyt/")}
    fails, roles = 0, defaultdict(int)
    for it in items:
        p = new.get(it["file"], {}).get(it["pane"])
        problems = []
        if p is None:
            problems.append("pane missing")
        else:
            for key, s in it["sides"].items():
                if p["usd"].get(key) != s["new"]:
                    problems.append(f"{key}={p['usd'].get(key)} (want {s['new']})")
            black, white = target_colours(it)
            if p["black"] != black or p["white"] != white:
                problems.append(f"material {p['black']}/{p['white']} (want {black}/{white})")
        if problems:
            fails += 1
            print(f"  FAIL  palette lock {it['layout']} {it['pane']}  {'; '.join(problems)}")
        else:
            for s in it["sides"].values():
                roles[ROLE[s["target"]]] += 1
    print(f"  {'ok  ' if not fails else 'FAIL'}  palette lock in {patched.name}: {len(items) - fails} of {len(items)} panes off the "
          f"system palette ({', '.join(f'{n} {r}' for r, n in sorted(roles.items()))}); left on it: "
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
