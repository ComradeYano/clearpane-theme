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
animation recolours, materials another pane shares with a different result, and accent_patch.py's SKIP_LAYOUTS. Generated from systemData like the other patches; nothing lands in src/.

Usage: python -I scripts/palette_lock.py plan <stock.szs> <src layout.json>
       python -I scripts/palette_lock.py check <patched.szs> <stock.szs> <src layout.json>
"""
import io
import json
import sys
from collections import defaultdict
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import accent_patch as ap  # noqa: E402
import bflan_dump as bd  # noqa: E402
import touch_patch  # noqa: E402

WHITE, SECONDARY, ACCENT_TEXT, CARD, SHEET = ("FFFFFF", None), ("EBEBF5", 0x99), ("54A9FF", None), ("1C1C1E", None), ("464646", None)
ACCENT_FILL = ("0A84FF", None)
TEXT = {9: WHITE, 71: WHITE, 12: SECONDARY, 74: SECONDARY, 107: SECONDARY, 21: SECONDARY, 77: ACCENT_TEXT}
PICTURE = {9: WHITE, 71: WHITE, 1: CARD, 44: SHEET, 77: ACCENT_FILL}
ROLE = {WHITE: "white", SECONDARY: "secondary", ACCENT_TEXT: "accent text", CARD: "card plate", SHEET: "sheet plate",
        ACCENT_FILL: "accent fill"}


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


def plan(stock: Path, layout: dict) -> tuple[list[dict], dict]:
    """Items to lock (one per pane with at least one lockable side) and the counts of what was left, by reason."""
    files = ap.archive(stock)
    skip_layouts = ap.skipped_layouts(stock)
    items, left = [], defaultdict(int)
    for fname in sorted(n for n in files if n.startswith("blyt/") and n.endswith(".bflyt")):
        name = fname[len("blyt/"):-len(".bflyt")]
        if name in skip_layouts:
            continue
        panes = ap.read_layout(files[fname])
        animated = None
        found = []
        for pane, p in panes.items():
            if p["kind"] not in ("pic1", "txt1", "wnd1") or not p["material"]:
                continue
            table = TEXT if p["kind"] == "txt1" else PICTURE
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


def merge(layout: dict, stock: Path) -> list[dict]:
    """Add the lock for every lockable pane of `stock` to `layout` (run after touch_patch / accent_patch merges)."""
    items, _ = plan(stock, layout)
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
    layout = json.loads(src_layout.read_text(encoding="utf-8"))
    touch_patch.merge(layout, stock)
    ap.merge(layout, stock)
    return layout


def show_plan(stock: Path, src_layout: Path) -> int:
    items, left = plan(stock, build_layout(src_layout, stock))
    roles = defaultdict(int)
    for it in items:
        for s in it["sides"].values():
            roles[ROLE[s["target"]]] += 1
    print(f"{len(items)} panes to lock ({', '.join(f'{n} {r}' for r, n in sorted(roles.items()))}); left: {left}")
    return 0


def check(patched: Path, stock: Path, src_layout: Path) -> int:
    items, left = plan(stock, build_layout(src_layout, stock))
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
