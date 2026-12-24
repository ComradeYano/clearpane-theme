"""Build a theme part with NxThemeTool and apply it to the local systemData copy.

  build/theme/<part>/         assembled theme folder (info.json, layout.json, image.dds, icons);
                              src/themes/<part>/anims.json, if present, becomes layout.json "Anims"
                              (and home's common.anims.json common.json's, for qlaunch's common.szs),
                              and every tap plate in the part's archive (and common.szs for home) gets
                              the theme's tap look (touch_patch.py), and in ACCENT_PARTS every pane that
                              takes the system accent gets the theme's blue (accent_patch.py), and every
                              pane still on a palette slot with a known role gets the theme's colour, so
                              the Basic White / Black toggle leaves the theme alone (palette_lock.py), and in
                              the light style part-instance copies take their part's colour (copy_lock.py);
                              all generated from systemData at build time, so they never land in src/
  build/out/<part>.nxtheme    the installable theme
  build/prep/<titleid>/       only for a part with src/themes/<part>/notes.json: the stock .szs with those notes in it
                              (layout_note.py), which apply then starts from; the .nxtheme itself can't hold them
  build/out/apply/<titleid>/  patched .szs files, what the bundles take and `make deploy-ftp` uploads (`make deploy`
                              sends the .nxtheme)
The light style (CLEARPANE_STYLE=light, the Makefile's STYLE) builds the same into build/light/ (style.out()):
its patch files resolved for light, its background from build/light/bake/. build/sysdata is shared.

NxThemeTool exits 0 even when it fails, so any "Error [" line in its output fails the build.

Usage: python -I scripts/build_theme.py home     (or lock, apps, set, news, user, psl)
       python -I scripts/build_theme.py stage    only fills build/sysdata, before several parts build side by side
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOTNET_DIR = Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "dotnet"
TOOL = ROOT / "tools" / "nxthemetool" / "NxThemeTool.dll"
SYSDATA = ROOT / "build" / "sysdata"

# theme part -> (background screen, icon names)
PARTS = {
    "home": ("Home", ["nso", "news", "shop", "album", "share", "card", "controller", "settings", "power"]),
    "lock": ("LockScreen", []),
    "apps": ("AllSoftware", []),
    "set": ("SystemSettings", []),
    "user": ("UserPage", []),
    "news": ("News", []),
    "psl": ("PlayerSelect", []),
}
# theme part -> stock .szs under build/sysdata (for animation patches)
PART_SZS = {
    "home": "0100000000001000/ResidentMenu.szs",
    "lock": "0100000000001000/Entrance.szs",
    "apps": "0100000000001000/Flaunch.szs",
    "set": "0100000000001000/Set.szs",
    "user": "0100000000001013/MyPage.szs",
    "news": "0100000000001000/Notification.szs",
    "psl": "0100000000001007/Psl.szs",
}

# parts whose archives get the accent recolour (accent_patch.py: palette slots 18 / 20 -> the theme's blue / white);
# for home also qlaunch's common.szs (common.json). Lock (Entrance.szs) has no accent panes.
ACCENT_PARTS = {"set", "home", "apps", "news", "user", "psl"}

# title ID folders NxThemeTool's apply expects, filled from systemData/extracted
SYSDATA_LAYOUT = {
    "0100000000001000": "qlaunch/lyt",
    "0100000000001013": "mypage/lyt",
    "0100000000001007": "playerselect/lyt",
}


def nx(*args: str) -> list[str]:
    env = dict(os.environ, DOTNET_ROOT=str(DOTNET_DIR), DOTNET_CLI_TELEMETRY_OPTOUT="1")
    r = subprocess.run([str(DOTNET_DIR / "dotnet.exe"), str(TOOL), *args], capture_output=True, text=True, env=env)
    lines = [l for l in (r.stdout + r.stderr).splitlines()
             if l.strip() and not l.startswith(("NxThemeTool - ", "Version 3"))]
    for l in lines:
        print("   ", l)
    errors = [l for l in lines if "Error [" in l]
    if r.returncode != 0 or errors:
        raise SystemExit(f"NxThemeTool {args[0]} failed")
    return lines


def stage_sysdata() -> None:
    src = ROOT / "systemData" / "extracted"
    for tid, sub in SYSDATA_LAYOUT.items():
        dst = SYSDATA / tid
        dst.mkdir(parents=True, exist_ok=True)
        for f in (src / sub).glob("*.szs"):
            t = dst / f.name
            if not t.exists() or t.stat().st_mtime < f.stat().st_mtime:
                shutil.copy2(f, t)


def main(part: str) -> None:
    if part not in PARTS:
        raise SystemExit(f"unknown part {part}; known: {', '.join(PARTS)}")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import style
    screen, icons = PARTS[part]
    theme = style.out("theme", part)
    out = style.out("out")
    if theme.exists():
        shutil.rmtree(theme)
    theme.mkdir(parents=True)
    out.mkdir(parents=True, exist_ok=True)

    stage_sysdata()
    src = ROOT / "src" / "themes" / part
    for name in ("info.json", "layout.json", "common.json"):
        if (src / name).exists():
            shutil.copy2(src / name, theme / name)
    sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I leaves scripts/ off sys.path
    import accent_patch
    import copy_lock
    import palette_lock
    import style
    import touch_patch
    targets = {"layout.json": PART_SZS[part]}
    if part == "home":  # the home part also carries common.json, applied to qlaunch's common.szs
        targets["common.json"] = "0100000000001000/common.szs"
    for name, rel in targets.items():
        if not (theme / name).exists():
            continue
        layout = style.load(theme / name)  # roles resolved for STYLE (scripts/style.py)
        items = touch_patch.merge(layout, SYSDATA / rel)
        accent = accent_patch.merge(layout, SYSDATA / rel) if part in ACCENT_PARTS else []
        lock = palette_lock.merge(layout, SYSDATA / rel)   # after the others: it leaves what they set
        copies = copy_lock.merge(layout, SYSDATA / rel)    # light only, last: the parts' final colours
        (theme / name).write_text(json.dumps(layout, indent=2), encoding="utf-8")
        print(f"[{part}] tap plates: {len(items)} in {Path(rel).name} -> {name}")
        if accent:
            print(f"[{part}] accent: {len(accent)} panes in {Path(rel).name} -> {name}")
        print(f"[{part}] palette lock: {len(lock)} panes in {Path(rel).name} -> {name}")
        if copies:
            print(f"[{part}] copy lock: {len(copies)} materials in {Path(rel).name} -> {name}")
    if (src / "anims.json").exists():
        import anim_patch  # lazy: anim_patch imports nx() from this module
        print(f"[{part}] anims")
        anims = style.out("anim", f"{part}.json")
        anim_patch.main(SYSDATA / PART_SZS[part], src / "anims.json", anims)
        layout = json.loads((theme / "layout.json").read_text(encoding="utf-8"))
        layout["Anims"] = json.loads(anims.read_text(encoding="utf-8"))["Anims"]
        (theme / "layout.json").write_text(json.dumps(layout, indent=2), encoding="utf-8")
    if (src / "common.anims.json").exists() and (theme / "common.json").exists():
        # home's common.json carries Anims for qlaunch's common.szs too (both installers apply a common layout's Anims)
        import anim_patch
        print(f"[{part}] common anims")
        anims = style.out("anim", f"{part}-common.json")
        anim_patch.main(SYSDATA / "0100000000001000" / "common.szs", src / "common.anims.json", anims)
        common = json.loads((theme / "common.json").read_text(encoding="utf-8"))
        common["Anims"] = json.loads(anims.read_text(encoding="utf-8"))["Anims"]
        (theme / "common.json").write_text(json.dumps(common, indent=2), encoding="utf-8")
    dds = style.out("bake", f"{screen}.dds")
    if not dds.exists():
        raise SystemExit(f"{dds} missing: run `make wallpapers STYLE={style.current()}` first")
    shutil.copy2(dds, theme / "image.dds")
    for icon in icons:
        shutil.copy2(ROOT / "icons" / f"{icon}.dds", theme / f"{icon}.dds")

    print(f"[{part}] validate"); nx("validate", str(theme))
    nxtheme = out / f"{part}.nxtheme"
    print(f"[{part}] pack");     nx("pack", str(theme), str(nxtheme))
    apply_dir = out / "apply"
    stock = SYSDATA
    if (src / "notes.json").exists():
        import layout_note
        stock = style.out("prep")
        n = layout_note.apply(SYSDATA / PART_SZS[part], src / "notes.json", stock / PART_SZS[part])
        print(f"[{part}] notes: {n} -> {(stock / PART_SZS[part]).relative_to(ROOT)}")
    print(f"[{part}] apply");    nx("apply", str(nxtheme), str(stock), str(apply_dir))
    for f in sorted(apply_dir.rglob("*.szs")):
        print(f"    {f.relative_to(ROOT)}  {f.stat().st_size} bytes")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    if sys.argv[1] == "stage":
        stage_sysdata()
    else:
        main(sys.argv[1])
