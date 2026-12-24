"""Patch the archives no theme part reaches: the applets' own footers and the software options menu.

  User page (0100000000001013) and Player Select (0100000000001007): their own romfs:/lyt/common.szs draws
  their bottom bar; the console installer only patches qlaunch's (for the home part). Patched like home's
  common.json: footer lines and console icon at scale 0, hints raised 5 px with head spacer 6, cursor blue.
  Software options (+ on a game; qlaunch 0100000000001000 lyt/Option.szs): the theme installer patches only
  ResidentMenu/Entrance/Flaunch/Set/Notification. Patched per design/proposals/GameOptions.html (approved
  2026-11-09; round 2 the same day): glass sheet over the system's blur, full-screen dim, header,
  Settings-style sidebar rows (anims.json's retarget; parts.json clears the rows' own palette overrides),
  hint pill.
  Controllers (0100000000001003, lyt/Controller.szs + its own lyt/common.szs; NCA copied over USB with DBI and
  found by scripts/find_ncas.ps1): per design/proposals/Controllers*.html (approved 2026-11-09 with changes):
  glass sheet, white rows, filled dialog buttons, Find tiles, popup plate ending above its button.
  Album (010000000000100D, lyt/PhotoViewer.szs + its own lyt/common.szs; NCA copied like Controllers'): the grid
  per design/screens/Album.html (approved 2026-11-10), with the wallpaper baked in through NxThemeTool's local
  "album" background template (src/patches/nxthemetool-album-template.patch): BACKGROUNDS passes its DDS. Delete
  mode's side panel restyled too (design/proposals/AlbumDelete.html). Its common.szs gets the Controllers popup
  patch (byte-identical layouts) with a near-opaque box (design/proposals/AlbumDeletePopup.html).
  Quick Settings (hold HOME; the overlay applet 010000000000100C, lyt/MiniSet.szs + its own lyt/common.szs
  footer; NCA copied like Controllers'): per design/proposals/QuickSettings.html (approved 2026-11-10):
  floating glass panel, rounded focus ring, iOS-style sliders, footer lines and console icon off. The overlay
  runs from boot: a new file loads after a restart. Its POWER menu (hold POWER; lyt/SleepMenu.szs) per
  design/proposals/PowerMenu.html (approved 2026-11-10): rows as rounded glass cards with the blue ring, lines off,
  a darker screen dim. Its pop-up notifications (lyt/OverlayNotification.szs) per design/proposals/Notification.html
  (approved 2026-11-10): one floating glass card (#2D3038 at 90%, rounded with the archive's own quarter-circle
  texture) for every pop-up, volume bar like the Quick Settings sliders. Its warning screens (lyt/Curtain.szs) per
  design/proposals/CurtainLowBattery.html + CurtainVR.html (approved 2026-11-10): the battery's charge bar in the
  tokens' red, the VR screen's Close button a rounded glass card (mask in place of its outline texture) with a blue
  tap plate, its separator grey.
  Every popup box (options sheet, Controllers sheet and popup, Album popup and delete panel, Quick Settings, POWER
  menu cards, notifications) is #2D3038 at 90% (user, 2026-11-10).
  Software keyboard (library applet 0100000000001008; NCA copied like Controllers'): per
  design/proposals/Keyboard.html (approved 2026-11-11): glass panel, rounded keys (letters white 14%, function keys
  6%, OK blue), blue ring, caret and input-mode label, secondary underline and counter, console icon off. Its four
  key-set archives (Qwerty, Sign, Numeric, 50on) share one layout JSON (keyboard/Keys.json: the button layouts
  they have in common; NxThemeTool skips files an archive doesn't have) with per-archive parts files
  (keyboard/<archive>.parts.json: fill alphas, Sign's tab overrides).
Every archive also gets the theme's tap plates (touch_patch.py), and every one outside the overlay the theme's blue
for the system accent (accent_patch.py, as the theme parts; the overlay numbers its palette differently and is styled
by hand). A `<layout stem>.parts.json` next to the layout
JSON (`parts.json` for a `layout.json`) edits part instances first (prt_patch.py: overrides layout JSON can't
reach); its "TexRename" entries (a longer texture-list name) go through NxThemeTool `texname` (same local patch)
right after. A `<layout stem>.textures.json` replaces textures of the archive's bntx with generated masks
(masks.py, then NxThemeTool `texrep`, a local addition: src/patches/nxthemetool-texrep.patch) before the layout
JSON is applied. A `<archive stem>.parts.json` next to the layout JSON wins over both (one layout JSON shared by
several archives, each with its own part-instance edits: the keyboard's key sets).

  build/applets/<titleid>/romfs/lyt/<archive>   stock, from the console's NCA (`make applets-extract`)
  build/applets/<titleid>/<archive stem>.prep.szs  stock + parts edits (only with a parts file)
  build/applets/<titleid>/<archive stem>.texname.szs  + renamed texture-list entries (only with TexRename)
  build/applets/<titleid>/<archive stem>.tex.szs   + replaced textures (only with a textures file; masks in tex-<stem>/)
  build/applets/<titleid>/<archive>.json        layout JSON + generated tap plates (+ Anims)
  build/anim/<titleid>-<archive stem>.json      generated animation patch (only with an anims JSON)
  build/out/applets/<titleid>/<archive>         patched, what `make deploy-applets` uploads
The light style (CLEARPANE_STYLE=light) writes the same under build/light/ (style.out(); the stock archives stay
shared; the Album's background is build/light/bake/Album.dds) and so far builds only LIGHT_TARGETS (the User page's
and Player Select's own archives, the options menu and the HOME Menu's other archives, Controllers, the Album, the
system apps); the other apps (keyboard, overlay) wait for their stages. In light, part-instance copies take their
part's colour too (copy_lock.py).

The archives build side by side in worker processes (since 2026-12-23), each printing its log whole, in TARGETS order.

Usage: python -I scripts/build_applets.py
"""
import contextlib
import io
import json
import sys
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import accent_patch  # noqa: E402
import copy_lock  # noqa: E402
import palette_lock  # noqa: E402
import style  # noqa: E402
import touch_patch  # noqa: E402
from build_theme import ROOT, nx  # noqa: E402

SRC = ROOT / "src" / "themes"
WORKERS = 6  # archives patched at the same time: each runs one NxThemeTool at a time
OVERLAY = "010000000000100C"  # its accent controls take other slots (94 on the sliders and "On"): styled by hand, no accent_patch
# (title ID, name, archive, layout JSON, anims JSON or None)
TARGETS = [
    ("0100000000001013", "User page", "common.szs", SRC / "applets" / "common.json", SRC / "applets" / "common.anims.json"),
    ("0100000000001007", "Player Select", "common.szs", SRC / "applets" / "common.json", SRC / "applets" / "common.anims.json"),
    # the User page's own settings archive (User Settings > Profile Settings ...; no theme part reaches it): the
    # Settings part's component styles (ring, separators, hidden panel) + the header mark off as on the User page
    ("0100000000001013", "User page settings", "Set.szs", SRC / "applets" / "Set.json", None),
    ("0100000000001000", "Software options", "Option.szs", SRC / "options" / "layout.json", SRC / "options" / "anims.json"),
    # the HOME Menu's other archives (no theme part reaches them; user 2026-11-11: no stock teal or grey anywhere): blue
    # ring, accent, palette lock, tap plates, grey separators, header rule off, side panel glass tint, and the grey
    # background (BgNml) as a four-corner gradient fitted to the wallpaper (the image can't go in: these archives
    # have no texture to carry it), its fades held. SaveMove has no BgNml (no animation file).
    ("0100000000001000", "Virtual Game Cards", "Vgc.szs", SRC / "extras" / "extras.json", SRC / "extras" / "extras.anims.json"),
    ("0100000000001000", "Save data transfer", "SaveMove.szs", SRC / "extras" / "extras.json", None),
    ("0100000000001000", "Data transfer", "DataTransfer.szs", SRC / "extras" / "extras.json", SRC / "extras" / "extras.anims.json"),
    ("0100000000001000", "System transfer", "Migration.szs", SRC / "extras" / "extras.json", SRC / "extras" / "extras.anims.json"),
    ("0100000000001000", "Interrupt screens", "Interrupt.szs", SRC / "extras" / "extras.json", SRC / "extras" / "extras.anims.json"),
    ("0100000000001000", "Gift", "Gift.szs", SRC / "extras" / "extras.json", SRC / "extras" / "extras.anims.json"),
    ("0100000000001000", "Licence", "Eula.szs", SRC / "extras" / "extras.json", SRC / "extras" / "extras.anims.json"),
    ("0100000000001003", "Controllers", "Controller.szs", SRC / "controllers" / "Controller.json", None),
    ("0100000000001003", "Controllers common", "common.szs", SRC / "controllers" / "common.json",
     SRC / "controllers" / "common.anims.json"),
    ("010000000000100D", "Album", "PhotoViewer.szs", SRC / "album" / "PhotoViewer.json",
     SRC / "album" / "PhotoViewer.anims.json"),
    ("010000000000100D", "Album common", "common.szs", SRC / "album" / "common.json", SRC / "album" / "common.anims.json"),
    ("010000000000100C", "Quick Settings", "MiniSet.szs", SRC / "quicksettings" / "MiniSet.json",
     SRC / "quicksettings" / "MiniSet.anims.json"),
    ("010000000000100C", "Quick Settings common", "common.szs", SRC / "quicksettings" / "common.json", None),
    ("010000000000100C", "POWER menu", "SleepMenu.szs", SRC / "powermenu" / "SleepMenu.json",
     SRC / "powermenu" / "SleepMenu.anims.json"),
    ("010000000000100C", "Notifications", "OverlayNotification.szs", SRC / "notifications" / "OverlayNotification.json",
     SRC / "notifications" / "OverlayNotification.anims.json"),
    ("010000000000100C", "Warnings", "Curtain.szs", SRC / "warnings" / "Curtain.json", None),
    # mint -> the theme's blue (materials; animation keys from scripts/zoom_accent.py plan)
    ("010000000000100C", "Zoom guide", "ZoomGuide.szs", SRC / "zoomguide" / "ZoomGuide.json",
     SRC / "zoomguide" / "ZoomGuide.anims.json"),
    # the other system apps (user 2026-11-11: "Yes, restyle them"): their own archives take the HOME Menu extras'
    # passes (extras.json), their common.szs the approved popups, footer, ring, navy fader backdrop and the wallpaper
    # gradient (sysapps/common.json; dialog, footer, fader and background layouts byte-identical to the Album's or the
    # HOME Menu's); all fades held (optional tracks: not every archive has every layout)
    *[(tid, f"{name} {arc}", f"{arc}.szs", SRC / "extras" / "extras.json",
       SRC / "extras" / "extras.anims.json" if arc in ("Auth", "NetConnect", "Splay") else None)
      for tid, name, arcs in (
          ("0100000000001001", "Account sign-in", ("Auth",)),
          ("0100000000001002", "amiibo settings", ("dataDelete", "entry", "initialize")),
          ("0100000000001004", "Data management", ("DataErase",)),
          ("0100000000001005", "Error screens", ("Error",)),
          ("0100000000001006", "Network connection", ("NetConnect",)),
          ("0100000000001015", "Maintenance", ("maintenance",)),
          ("0100000000001048", "GameShare", ("Splay",)))
      for arc in arcs],
    *[(tid, f"{name} common", "common.szs", SRC / "sysapps" / "common.json", SRC / "sysapps" / "common.anims.json")
      for tid, name in (("0100000000001001", "Account sign-in"), ("0100000000001002", "amiibo settings"),
                        ("0100000000001004", "Data management"), ("0100000000001005", "Error screens"),
                        ("0100000000001006", "Network connection"), ("0100000000001012", "First-time setup"),
                        ("0100000000001015", "Maintenance"), ("0100000000001048", "GameShare"))],
    ("0100000000001008", "Keyboard frame", "Swkbd.szs", SRC / "keyboard" / "Swkbd.json", SRC / "keyboard" / "Swkbd.anims.json"),
    ("0100000000001008", "Keyboard keys", "Qwerty.szs", SRC / "keyboard" / "Keys.json", None),
    ("0100000000001008", "Keyboard symbols", "Sign.szs", SRC / "keyboard" / "Keys.json", None),
    ("0100000000001008", "Keyboard numbers", "Numeric.szs", SRC / "keyboard" / "Keys.json", None),
    ("0100000000001008", "Keyboard kana", "50on.szs", SRC / "keyboard" / "Keys.json", None),
    ("0100000000001008", "Keyboard common", "common.szs", SRC / "keyboard" / "common.json", None),
]
def _zoom_anims(stock: Path, out: Path) -> None:
    import zoom_accent  # lazy: its colour table is read for STYLE when imported
    zoom_accent.plan(stock, out)


# animation specs generated from the stock archive (scripts/zoom_accent.py: the zoom guide's mint keys in the accent):
# src/ holds dark's, generated and committed; another style regenerates it at build time (build/light/anim/...)
GENERATED_ANIMS = {("010000000000100C", "ZoomGuide.szs"): _zoom_anims}
# background images baked in with NxThemeTool szs (needs a background template for the archive): the style's own
# render (style.out(): build/bake for dark, build/light/bake for light)
BACKGROUNDS = {
    ("010000000000100D", "PhotoViewer.szs"): ("bake", "Album.dds"),
}
# (title ID, archive) the light style builds so far (LightStyle.md section 5). Stage 2 round 4: the User page's and
# Player Select's footers and the User page's own settings (user 2026-11-15: no white text anywhere). Stage 3: the
# software options menu and the HOME Menu's seven other archives. Stage 5: Controllers, the Album, the system apps.
SYSAPP_ARCHIVES = (("0100000000001001", ("Auth.szs", "common.szs")),
                   ("0100000000001002", ("dataDelete.szs", "entry.szs", "initialize.szs", "common.szs")),
                   ("0100000000001004", ("DataErase.szs", "common.szs")), ("0100000000001005", ("Error.szs", "common.szs")),
                   ("0100000000001006", ("NetConnect.szs", "common.szs")), ("0100000000001012", ("common.szs",)),
                   ("0100000000001015", ("maintenance.szs", "common.szs")), ("0100000000001048", ("Splay.szs", "common.szs")))
LIGHT_TARGETS = {("0100000000001013", "common.szs"), ("0100000000001007", "common.szs"), ("0100000000001013", "Set.szs"),
                 ("0100000000001000", "Option.szs"),
                 *(("0100000000001000", a) for a in ("Vgc.szs", "SaveMove.szs", "DataTransfer.szs", "Migration.szs",
                                                     "Interrupt.szs", "Gift.szs", "Eula.szs")),
                 ("0100000000001003", "Controller.szs"), ("0100000000001003", "common.szs"),
                 ("010000000000100D", "PhotoViewer.szs"), ("010000000000100D", "common.szs"),
                 *((t, a) for t, arcs in SYSAPP_ARCHIVES for a in arcs),
                 *(("0100000000001008", a) for a in ("Swkbd.szs", "Qwerty.szs", "Sign.szs", "Numeric.szs", "50on.szs",
                                                     "common.szs")),
                 # stage 4: the overlay (it doesn't follow the setting: every colour on its light panels is set)
                 *((OVERLAY, a) for a in ("MiniSet.szs", "common.szs", "SleepMenu.szs", "OverlayNotification.szs",
                                          "Curtain.szs", "ZoomGuide.szs"))}


def targets() -> list[tuple]:
    """TARGETS for the current style: every one in dark, LIGHT_TARGETS in light."""
    if style.current() == "dark":
        return TARGETS
    return [t for t in TARGETS if (t[0], t[2]) in LIGHT_TARGETS]


def parts_path(src: Path, archive: str) -> Path:
    """Part-instance edits for a layout JSON: <archive stem>.parts.json (a layout JSON shared by several archives),
    else <stem>.parts.json, or parts.json next to a layout.json (prt_patch.spec_path)."""
    import prt_patch
    return prt_patch.spec_path(src, archive)


def stock_path(tid: str, archive: str) -> Path:
    return ROOT / "build" / "applets" / tid / "romfs" / "lyt" / archive


def out_path(tid: str, archive: str) -> Path:
    return style.out("out", "applets", tid, archive)


def build_one(tid: str, name: str, archive: str, src: Path, anims: Path | None) -> None:
    stock = stock_path(tid, archive)
    if not stock.exists():
        raise SystemExit(f"{stock.relative_to(ROOT)} missing: run `make applets-extract`")
    work_dir = style.out("applets", tid)
    work_dir.mkdir(parents=True, exist_ok=True)
    layout = style.load(src)  # roles resolved for STYLE (scripts/style.py)
    items = touch_patch.merge(layout, stock)
    accent = accent_patch.merge(layout, stock) if tid != OVERLAY else []
    if accent:
        print(f"[{name}] accent: {len(accent)} panes -> the theme's blue")
    parts = parts_path(src, archive)   # its ClearUserData counts for the locks: they read the stock archive
    lock = palette_lock.merge(layout, stock, parts) if tid != OVERLAY else []
    if lock:
        print(f"[{name}] palette lock: {len(lock)} panes -> the theme's colours")
    copies = copy_lock.merge(layout, stock, parts) if tid != OVERLAY else []   # light only
    if copies:
        print(f"[{name}] copy lock: {len(copies)} materials -> their parts' colours")
    if anims:
        import anim_patch  # lazy: anim_patch imports nx() from build_theme
        anim_json = style.out("anim", f"{tid}-{Path(archive).stem.lower()}.json")
        anim_json.parent.mkdir(parents=True, exist_ok=True)
        if (tid, archive) in GENERATED_ANIMS and style.current() != "dark":
            # a spec generated from the stock archive with the style's colours (src/ keeps dark's, as committed)
            anims = style.out("anim", f"{tid}-{Path(archive).stem.lower()}.spec.json")
            GENERATED_ANIMS[(tid, archive)](stock, anims)
        print(f"[{name}] anims")
        anim_patch.main(stock, anims, anim_json)
        layout["Anims"] = json.loads(anim_json.read_text(encoding="utf-8"))["Anims"]
    work = work_dir / f"{Path(archive).stem}.json"
    work.write_text(json.dumps(layout, indent=2), encoding="utf-8")
    base = stock
    if parts.exists():
        import prt_patch
        base = work_dir / f"{Path(archive).stem}.prep.szs"
        n = prt_patch.apply(stock, parts, base)
        print(f"[{name}] part instances: {n} edits ({parts.relative_to(ROOT)})")
        renames = style.load(parts).get("TexRename", [])
        if renames:
            named = work_dir / f"{Path(archive).stem}.texname.szs"
            nx("texname", str(base), *[f"{r['Layout']}:{r['Index']}={r['Name']}" for r in renames], str(named))
            print(f"[{name}] texture lists: " + ", ".join(f"{r['Layout']} #{r['Index']} -> {r['Name']}" for r in renames))
            base = named
    textures = src.parent / f"{src.stem}.textures.json"
    if textures.exists():
        import masks
        stem = Path(archive).stem
        made = masks.build(textures, work_dir / f"tex-{stem}")
        texed = work_dir / f"{stem}.tex.szs"
        nx("texrep", str(base), *[f"{t}={p}" for t, p in made], str(texed))
        print(f"[{name}] textures replaced: {', '.join(t for t, _ in made)} ({textures.relative_to(ROOT)})")
        base = texed
    out = out_path(tid, archive)
    out.parent.mkdir(parents=True, exist_ok=True)
    bg = style.out(*BACKGROUNDS[(tid, archive)]) if (tid, archive) in BACKGROUNDS else None
    if bg and not bg.exists():
        raise SystemExit(f"{bg.relative_to(ROOT)} missing: run `make wallpapers{' STYLE=light' if style.current() == 'light' else ''}`")
    print(f"[{name}] tap plates: {len(items)}; patching {base.relative_to(ROOT)}"
          + (f" + background {bg.relative_to(ROOT)}" if bg else ""))
    nx("szs", str(base), *([str(bg)] if bg else []), str(work), str(out))
    print(f"    {out.relative_to(ROOT)}  {out.stat().st_size} bytes")


def build_logged(target: tuple) -> tuple[str, str]:
    """build_one in a worker process: (what it printed, the error or an empty string); main prints in TARGETS order"""
    log = io.StringIO()
    try:
        with contextlib.redirect_stdout(log):
            build_one(*target)
    except SystemExit as e:
        return log.getvalue(), str(e.code or "stopped")
    except Exception:
        return log.getvalue(), traceback.format_exc()
    return log.getvalue(), ""


def main() -> None:
    chosen = targets()
    if len(chosen) < len(TARGETS):
        print(f"light style: {len(chosen)} of {len(TARGETS)} archives (LIGHT_TARGETS); the other apps wait for their stages")
    failed = []
    # every archive has its own work files and output, so they build side by side, WORKERS at a time
    with ProcessPoolExecutor(min(WORKERS, len(chosen))) as pool:
        for (tid, name, archive, _, _), (log, error) in zip(chosen, pool.map(build_logged, chosen)):
            print(log, end="", flush=True)
            if error:
                print(f"[{name}] {error}", flush=True)
                failed.append(f"{tid} {archive}")
    if failed:
        raise SystemExit(f"{len(failed)} of {len(chosen)} archives failed: {', '.join(failed)}")


if __name__ == "__main__":
    main()
