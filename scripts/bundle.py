"""Private reference bundle: everything the theme puts on this console's SD card, laid out like the SD root.

build/bundle/Clearpane-SD.zip (extract to the SD root, merge folders, restart) holds:
  - the seven theme parts already applied for this console (NxThemeTool apply on build/sysdata = this console's
    systemData): atmosphere/contents/<title>/romfs/lyt/<part>.szs, as NXThemes Installer writes them, plus the
    installer's own small files for them (fsmitm.flag per title, the HOME Menu's version_hash.bin = this firmware,
    its HOME Menu patch exefs_patches/NxThemesInstaller/<qlaunch build ID>.ips when the console has one);
  - every file `make deploy-applets` uploads (build_applets.TARGETS);
  - the fade patches (build/out/exefs/clearpane_fade/*.ips);
  - the font as the installer installs it: contents/0100000000000811/romfs/nintendo_udsg-r_std_003.bfttf (the TTF
    XOR-encoded with the installer's 8-byte header, SwitchThemesNX TTF.cpp ConvertToBFTTF) and
    contents/0100000000000039/romfs/dummy.bin (36 36 36), each with fsmitm.flag;
  - themes/Clearpane/bundle/: README.txt, manifest.json (path, size, SHA-256, source per file), uninstall.ps1 /
    uninstall.bat (run on a PC with the SD card mounted: deletes exactly the manifest's files, then the folders that
    became empty, then itself).
Personal use only: it holds patched copies of Nintendo's files. Firmware 21.0.0 only.
One bundle per style (CLEARPANE_STYLE, the Makefile's STYLE): Clearpane-SD is dark, Clearpane-SD-light the light style
built in build/light/; what the styles share (font, fade patches, flags, version_hash.bin) is in both. The installer's
patch set (scripts/patchset.py) is made from the two.

Usage:
  python -I scripts/bundle.py fetch [--wait S]    copy the console's installer files (version_hash.bin, fsmitm.flag,
                                                  the installer's HOME Menu patch) into build/bundle/console-cache/
  python -I scripts/bundle.py build --font <ttf>  assemble the style's bundle folder and zip it
  python -I scripts/bundle.py compare [--wait S]  read the console's files back over FTP and compare with the bundles:
                                                  the files in place with the style the boot guard's list names (dark
                                                  before Clearpane 1.1.0), the other style's in its stored set
                                                  (report: build/bundle/compare.txt)
  python -I scripts/bundle.py compare --parts     the same for a parts-only install (stage 5): only the seven parts'
                                                  archives, the font and the small files (build/bundle/compare-parts.txt)
"""
import hashlib
import json
import shutil
import struct
import sys
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import style  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "bundle"
CACHE = OUT / "console-cache"
INFO = "themes/Clearpane/bundle"
FADE = "atmosphere/exefs_patches/clearpane_fade"
QLAUNCH_BUILD_ID = "D2974F38DF43169A1CD61B774CCEC5C702D48072"
FIRMWARE = "21.0.0"
# the parts NxThemeTool applied for this console: (title, archive)
PART_FILES = [
    ("0100000000001000", "ResidentMenu.szs"), ("0100000000001000", "common.szs"), ("0100000000001000", "Entrance.szs"),
    ("0100000000001000", "Flaunch.szs"), ("0100000000001000", "Set.szs"), ("0100000000001000", "Notification.szs"),
    ("0100000000001013", "MyPage.szs"), ("0100000000001007", "Psl.szs"),
]
# small files the installer writes next to the parts and the font, taken from the console as they are
CONSOLE_FILES = [
    "atmosphere/contents/0100000000001000/fsmitm.flag",
    "atmosphere/contents/0100000000001000/version_hash.bin",
    "atmosphere/contents/0100000000001013/fsmitm.flag",
    "atmosphere/contents/0100000000001007/fsmitm.flag",
    "atmosphere/contents/0100000000000811/fsmitm.flag",
    "atmosphere/contents/0100000000000039/fsmitm.flag",
    # the installer names it by the 32-byte build ID field (the 20-byte ID + 12 zero bytes: 64 hex digits)
    f"atmosphere/exefs_patches/NxThemesInstaller/{QLAUNCH_BUILD_ID}{'0' * 24}.ips",
]
# files the running HOME Menu holds open: reading them back can hang sys-ftpd (seen 2026-11-08), so size only
SIZE_ONLY = {"atmosphere/contents/0100000000001000/romfs/lyt/ResidentMenu.szs"}
# read back last (a hang there then costs nothing already read): programs running now (HOME Menu, overlay) and the font
RUNNING = ("atmosphere/contents/0100000000001000/", "atmosphere/contents/010000000000100C/",
           "atmosphere/contents/0100000000000811/")
# written by Atmosphère itself (LayeredFS's metadata cache), not by the theme
ATMOSPHERE_CACHE = "romfs_metadata.bin"
GUARD_MODULE = "atmosphere/contents/00FF007468656D65/"  # Clearpane's boot guard (stage 4), not part of the bundle
GUARD_LIST = "config/clearpane/guard.txt"  # the guard's list of the files in place, and their style
GUARD_SETS = "config/clearpane/sets/"      # the files it keeps stored: <version hash>-<style>/ (1.0.0: <version hash>/)
SETTING = {"dark": "Basic Dark", "light": "Basic Light"}  # the console's names for them (System Settings > Themes)
# the scripts that make the archives, for sources()
BUILDERS = ("accent_patch", "anim_patch", "bflan_dump", "build_applets", "build_theme", "copy_lock", "dxt1",
            "layout_note", "make_icons", "masks", "palette_lock", "prt_patch", "render_screens", "style", "touch_patch",
            "zoom_accent")


def tree(st: str | None = None) -> Path:
    """A style's bundle folder: Clearpane-SD (dark), Clearpane-SD-light"""
    st = st or style.current()
    return OUT / ("Clearpane-SD" if st == "dark" else f"Clearpane-SD-{st}")


def archive_path(st: str | None = None) -> Path:
    return OUT / f"{tree(st).name}.zip"


def manifest(st: str | None = None) -> dict:
    p = tree(st) / INFO / "manifest.json"
    if not p.exists():
        raise SystemExit(f"{p.relative_to(ROOT)} missing: run `make bundle STYLE={st or style.current()}`")
    return json.loads(p.read_text(encoding="utf-8"))


def moves_with_style(rel: str) -> bool:
    """The files the boot guard swaps with the style: the layout archives and the HOME Menu's version_hash.bin"""
    return rel.startswith("atmosphere/contents/") and (
        rel.endswith("/version_hash.bin") or ("/romfs/lyt/" in rel and rel.endswith(".szs")))


def sources() -> str:
    """A digest of what the archives are made from (patch files, roles, design pages, wallpapers, icons, the scripts):
    patchset.py refuses a bundle built from anything else than what's here now, so no style can be left behind."""
    files = [ROOT / "design" / "roles.json", ROOT / "art" / "wallpaper.png", ROOT / "light" / "art" / "wallpaper.png",
             *(ROOT / "scripts" / f"{n}.py" for n in BUILDERS)]
    for folder, patterns in ((ROOT / "src" / "themes", ("*.json",)), (ROOT / "design" / "screens", ("*.html", "*.css")),
                             (ROOT / "icons", ("*.dds",))):
        for pattern in patterns:
            files += folder.rglob(pattern)
    h = hashlib.sha256()
    for p in sorted(set(files)):
        h.update(f"{p.relative_to(ROOT).as_posix()} {sha(p.read_bytes())}\n".encode())
    return h.hexdigest()


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def bfttf(ttf: bytes) -> bytes:
    """SwitchThemesNX TTF.cpp ConvertToBFTTF: 8-byte header, then every whole u32 (LE) XOR the magic."""
    magic = 0x06186249
    out = bytearray(struct.pack("<I", 0x18029A7F ^ magic))
    out += struct.pack("<I", int.from_bytes(len(ttf).to_bytes(4, "little"), "big") ^ magic)
    words = struct.unpack_from(f"<{len(ttf) // 4}I", ttf, 0)
    out += struct.pack(f"<{len(words)}I", *(w ^ magic for w in words))
    return bytes(out)


def payload(font: Path) -> list[tuple[str, bytes, str]]:
    """(SD path, bytes, source) for every file of the bundle except its own README / manifest / uninstall."""
    from build_applets import TARGETS, out_path
    items = []
    for tid, name in PART_FILES:
        p = style.out("out", "apply", tid, name)
        if not p.exists():
            raise SystemExit(f"{p.relative_to(ROOT)} missing: build the parts first (make bundle does)")
        items.append((f"atmosphere/contents/{tid}/romfs/lyt/{name}", p.read_bytes(), "theme part (NxThemeTool apply)"))
    for tid, label, archive, _, _ in TARGETS:
        p = out_path(tid, archive)
        if not p.exists():
            raise SystemExit(f"{p.relative_to(ROOT)} missing: run `make applets`")
        items.append((f"atmosphere/contents/{tid}/romfs/lyt/{archive}", p.read_bytes(), f"app file ({label})"))
    fade = ROOT / "build" / "out" / "exefs" / "clearpane_fade"
    for p in sorted(fade.glob("*.ips")):
        items.append((f"{FADE}/{p.name}", p.read_bytes(), "fade patch"))
    items.append(("atmosphere/contents/0100000000000811/romfs/nintendo_udsg-r_std_003.bfttf", bfttf(font.read_bytes()),
                  f"font ({font.name}, as NXThemes Installer converts it)"))
    items.append(("atmosphere/contents/0100000000000039/romfs/dummy.bin", bytes([0x36, 0x36, 0x36]), "font switch (installer's dummy)"))
    for rel in CONSOLE_FILES:
        c = CACHE / rel
        if c.exists():
            items.append((rel, c.read_bytes(), "installer file, copied from the console"))
    paths = [i[0] for i in items]
    dup = {p for p in paths if paths.count(p) > 1}
    if dup:
        raise SystemExit(f"two sources for {sorted(dup)}")
    return items


def readme(n: int, total: int) -> str:
    return f"""Clearpane theme - private reference bundle ({time.strftime('%Y-%m-%d')})

PERSONAL USE ONLY. NEVER SHARE THIS ZIP. It holds patched copies of Nintendo's own files (the HOME Menu's and the
system apps' layout archives) and is only valid for one console's firmware.

Firmware: {FIRMWARE} only (HOME Menu build {QLAUNCH_BUILD_ID}). On any other firmware the HOME Menu or
the apps may crash. The fade patches are tied to {FIRMWARE}'s program build IDs and are ignored elsewhere.
Style: {style.current()}, for System Settings > Themes set to {SETTING[style.current()]}.

Install: copy the zip's contents to the SD card's root (merge folders, replace files), then restart the console.
  {n} files, {total:,} bytes. themes/Clearpane/bundle/manifest.json lists every file with its SHA-256.

Remove: with the SD card in a PC, run themes/Clearpane/bundle/uninstall.bat (or uninstall.ps1) from the card.
  It deletes exactly the files in the manifest, then any folder that became empty, then this bundle folder.
  Other files (other themes, mods) are left alone. Atmosphère's own cache files (romfs_metadata.bin) can keep a few
  atmosphere/contents/<title ID>/ folders; they're harmless and Atmosphère manages them.

Recovery:
  - Console doesn't reach the HOME Menu: on a PC delete atmosphere/contents/0100000000001000/ and
    atmosphere/exefs_patches/clearpane_fade/, then restart.
  - Font problems: delete atmosphere/contents/0100000000000811/ and atmosphere/contents/0100000000000039/.
  - One app misbehaves: delete atmosphere/contents/<its title ID>/romfs/lyt/ (the manifest names each file's title).
  - NXThemes Installer's "Uninstall theme" also removes the HOME Menu, User page, Player Select and font folders.
"""


UNINSTALL_PS1 = r'''# Clearpane private bundle: remove exactly the files this bundle installed (manifest.json next to this script),
# then the folders that became empty, then this bundle folder. Run on a PC with the Switch's SD card mounted.
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$sd = (Resolve-Path (Join-Path $here '..\..\..')).Path
$manifest = Get-Content (Join-Path $here 'manifest.json') -Raw | ConvertFrom-Json
$removed = 0; $missing = 0; $changed = 0; $dirs = @{}
foreach ($f in $manifest.files) {
  $p = Join-Path $sd ($f.path -replace '/', '\')
  if (Test-Path -LiteralPath $p -PathType Leaf) {
    $h = (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($h -ne $f.sha256) { $changed++; Write-Host "changed since install (removed anyway): $($f.path)" }
    Remove-Item -LiteralPath $p -Force
    $removed++
    $d = Split-Path -Parent $p
    while ($d.Length -gt $sd.Length) { $dirs[$d] = $true; $d = Split-Path -Parent $d }
  } else { $missing++ }
}
# deepest folders first; only empty ones, never atmosphere\, atmosphere\contents\ or atmosphere\exefs_patches\
$keep = @('atmosphere', 'atmosphere\contents', 'atmosphere\exefs_patches', 'themes', 'themes\Clearpane') | ForEach-Object { Join-Path $sd $_ }
foreach ($d in ($dirs.Keys | Sort-Object { $_.Length } -Descending)) {
  if ($keep -contains $d) { continue }
  if ((Test-Path -LiteralPath $d) -and -not (Get-ChildItem -LiteralPath $d -Force | Select-Object -First 1)) { Remove-Item -LiteralPath $d -Force }
}
Write-Host "removed $removed files ($missing already gone, $changed changed since install)"
foreach ($n in 'README.txt', 'manifest.json', 'uninstall.bat', 'uninstall.ps1') {
  $p = Join-Path $here $n; if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p -Force }
}
if (-not (Get-ChildItem -LiteralPath $here -Force | Select-Object -First 1)) { Remove-Item -LiteralPath $here -Force }
Write-Host 'done: restart the console'
'''

UNINSTALL_BAT = "@echo off\r\npowershell -NoProfile -ExecutionPolicy Bypass -File \"%~dp0uninstall.ps1\"\r\npause\r\n"


def build(font: Path) -> None:
    items = payload(font)
    folder, archive = tree(), archive_path()
    if folder.exists():
        shutil.rmtree(folder)
    files = []
    for rel, data, source in items:
        p = folder / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        files.append({"path": rel, "size": len(data), "sha256": sha(data), "source": source})
    total = sum(f["size"] for f in files)
    info = folder / INFO
    info.mkdir(parents=True, exist_ok=True)
    (info / "manifest.json").write_text(json.dumps(
        {"name": "Clearpane private bundle", "firmware": FIRMWARE, "qlaunch_build_id": QLAUNCH_BUILD_ID,
         "style": style.current(), "built": time.strftime("%Y-%m-%d %H:%M:%S"), "sources": sources(), "files": files},
        indent=1), encoding="utf-8")
    (info / "README.txt").write_text(readme(len(files), total).replace("\n", "\r\n"), encoding="utf-8")
    (info / "uninstall.ps1").write_text(UNINSTALL_PS1, encoding="utf-8-sig")
    (info / "uninstall.bat").write_bytes(UNINSTALL_BAT.encode("ascii"))
    if archive.exists():
        archive.unlink()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(folder.rglob("*")):
            if p.is_file():
                zi = zipfile.ZipInfo(p.relative_to(folder).as_posix(), date_time=(2026, 11, 11, 0, 0, 0))
                zi.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(zi, p.read_bytes())
    kinds = {}
    for f in files:
        k = f["source"].split(" (")[0]
        kinds[k] = kinds.get(k, 0) + 1
    print(f"{style.current()} style: {len(files)} files, {total:,} bytes: " + ", ".join(f"{v} {k}" for k, v in kinds.items()))
    missing = [c for c in CONSOLE_FILES if not (CACHE / c).exists()]
    if missing:
        fetched = (CACHE / ".fetched").exists()
        print(("not on the console, so not in the bundle: " if fetched else
               "not fetched from the console yet (make bundle-fetch, then make bundle): ") + ", ".join(missing))
    print(f"{archive.relative_to(ROOT)}  {archive.stat().st_size:,} bytes")


def connect(wait: float):
    from deploy import settings
    from pull_screenshot import Ftp
    deadline = time.monotonic() + wait
    while True:
        try:
            return Ftp(settings())
        except OSError as e:
            if time.monotonic() > deadline:
                raise SystemExit(f"console not reachable ({e.__class__.__name__}): wake the Switch, check sys-ftpd")
            print(f"  console not reachable yet ({e.__class__.__name__}), retrying", flush=True)
            time.sleep(15)


def fetch(wait: float) -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    f = connect(wait)
    try:
        for rel in CONSOLE_FILES:
            folder, name = rel.rsplit("/", 1)
            here = {n: s for n, d, s in f.ls("/" + folder) if not d}
            dst = CACHE / rel
            if name not in here:
                print(f"  not on the console: {rel}")
                if dst.exists():
                    dst.unlink()
                continue
            data = f.get("/" + rel) if here[name] else b""
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)
            print(f"  {rel}  {len(data)} bytes")
        (CACHE / ".fetched").write_text(time.strftime("%Y-%m-%d %H:%M:%S"), encoding="utf-8")
    finally:
        f.quit()


def sarc_files(d: bytes) -> dict[str, bytes]:
    from anim_patch import sarc_ranges
    return {n: d[a:b] for n, (a, b) in sarc_ranges(d).items()}


def installer_size(folder: Path, rel: str) -> int:
    """Size NXThemes Installer's (and Clearpane's) compressor gives the bundle file's content
    (scripts/installer_yaz0_size.ps1, a C# port of its Yaz0 encoder)."""
    import subprocess
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                        str(ROOT / "scripts" / "installer_yaz0_size.ps1"), "-Tree", str(folder), "-Only", rel],
                       capture_output=True, text=True)
    try:
        return int(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return -1


def noted(rel: str) -> list[str]:
    """The layouts in this archive that hold a note of ours (src/themes/<part>/notes.json, layout_note.py): a parts-only
    install has them as stock."""
    from build_theme import PART_SZS
    for part, szs in PART_SZS.items():
        spec = ROOT / "src" / "themes" / part / "notes.json"
        if rel == "atmosphere/contents/{}/romfs/lyt/{}".format(*szs.split("/")) and spec.exists():
            return sorted(f"blyt/{n['Layout']}.bflyt" for n in json.loads(spec.read_text(encoding="utf-8"))["Notes"])
    return []


def verdict_for(got: bytes, local: bytes, w: dict, rel: str, parts: bool = False) -> str:
    from bflan_dump import yaz0
    if got == local:
        return "identical"
    if rel.endswith(".szs"):
        a, b = yaz0(got), yaz0(local)
        if a == b:
            return "same content (different Yaz0 compression)"
        fa, fb = sarc_files(a), sarc_files(b)
        diff = sorted(n for n in set(fa) | set(fb) if fa.get(n) != fb.get(n))
        if not diff:
            return f"same content (same {len(fa)} files inside, SARC packing differs)"
        if parts and diff == noted(rel):
            return "same content (but the note a parts-only install doesn't have)"
        return (f"DIFFERENT inner files ({len(diff)} of {len(fb)}): "
                f"{', '.join(diff[:8])}{' ...' if len(diff) > 8 else ''}")
    return f"DIFFERENT bytes (console sha {sha(got)[:12]}, bundle {w['sha256'][:12]})"


def compare(wait: float, parts: bool = False) -> None:
    """Reads the installed files back from the console (programs running now last, so a stuck transfer costs nothing
    already read) and writes build/bundle/compare.txt, also when the console stops answering part way. The boot guard's
    list says which style is in place, so which bundle to compare with; the other style is compared in its stored set.
    parts: only the files a parts-only install writes (its version_hash.bin carries its own firmware's stamp, so it's
    left out)."""
    from console_inventory import ROOTS, walk

    def wanted(st: str) -> dict:
        want = {e["path"]: e for e in manifest(st)["files"]}
        if not parts:
            return want
        keep = {f"atmosphere/contents/{tid}/romfs/lyt/{name}" for tid, name in PART_FILES}
        keep |= {"atmosphere/contents/0100000000000811/romfs/nintendo_udsg-r_std_003.bfttf",
                 "atmosphere/contents/0100000000000039/romfs/dummy.bin"}
        keep |= {c for c in CONSOLE_FILES if c.endswith("/fsmitm.flag")}
        return {p: w for p, w in want.items() if p in keep}

    lines, counts, extra, cache, guard, others, stopped = [], {}, [], [], [], [], ""
    active, want, jobs, sets = style.current(), {}, [], []
    f = connect(wait)
    try:
        console = {}
        for root in ROOTS:
            walk(f, root, console)
        console = {p.lstrip("/"): s for p, s in console.items()}
        version = ""
        if GUARD_LIST in console:
            listed = dict(line.split(" ", 1) for line in f.get("/" + GUARD_LIST).decode("ascii", "replace").split("\n")
                          if line.startswith(("hash ", "style ")))
            active, version = listed.get("style", "dark"), listed.get("hash", "")  # Clearpane 1.0.0's lists are dark
        want[active] = wanted(active)
        # (where the file is on the console, its style's bundle, its path in there)
        for st in style.STYLES:
            folder = f"{GUARD_SETS}{version}-{st}/"
            if st != active and version and any(p.startswith(folder) for p in console):
                want[st] = {p: w for p, w in wanted(st).items() if moves_with_style(p)}
                jobs += [(folder + rel, st, rel) for rel in sorted(want[st])]
                sets.append(st)
        jobs += [(rel, active, rel) for rel in sorted(want[active], key=lambda p: (p.startswith(RUNNING), p))]
        for remote, st, rel in jobs:
            w = want[st][rel]
            local = (tree(st) / rel).read_bytes()
            if remote not in console:
                verdict = "MISSING on the console"
            elif console[remote] != w["size"] and not rel.endswith(".szs"):
                verdict = f"DIFFERENT size (console {console[remote]}, bundle {w['size']})"
            elif remote in SIZE_ONLY:
                if console[remote] == w["size"]:
                    verdict = "same size (not read back: the HOME Menu holds it open)"
                elif console[remote] == installer_size(tree(st), rel):
                    verdict = ("same size as the installer's compression of the bundle's content (not read back: "
                               "held open)")
                else:
                    verdict = f"DIFFERENT size (console {console[remote]}, bundle {w['size']}; not read back: held open)"
            else:
                got, err = None, None
                for attempt in range(3):
                    try:
                        got = f.get("/" + remote)
                        break
                    except (RuntimeError, OSError) as e:
                        err = e
                        print(f"  {remote}: {e.__class__.__name__} {e}; reconnecting", flush=True)
                        f.quit()
                        time.sleep(20)
                        try:
                            f = connect(min(wait, 120.0))
                        except SystemExit as gone:
                            stopped = f"console stopped answering at {remote}: {gone}"
                            break
                    if stopped:
                        break
                verdict = verdict_for(got, local, w, rel, parts) if got is not None else f"NOT READ ({err})"
            key = verdict.split(" (")[0].split(":")[0]
            counts[key] = counts.get(key, 0) + 1
            lines.append(f"{verdict:62}  {st:5}  {remote}")
            print(lines[-1], flush=True)
            if stopped:
                break
        checked = {remote for remote, _, _ in jobs}
        ours = ("atmosphere/contents/", FADE + "/", "atmosphere/exefs_patches/NxThemesInstaller/", GUARD_SETS)
        for p in sorted(p for p in console if p not in checked and p.startswith(ours)):
            if p.endswith("/" + ATMOSPHERE_CACHE):
                cache.append(p)
                tag = "Atmosphère's own cache, not the theme's"
            elif p.startswith(GUARD_MODULE) or (p.startswith(GUARD_SETS) and p.endswith("/guard.txt")):
                guard.append(p)
                tag = "Clearpane's boot guard (not part of the bundle)"
            elif p.startswith(GUARD_SETS) and version and not p.startswith(f"{GUARD_SETS}{version}"):
                others.append(p)
                tag = "stored for another firmware, not compared"
            else:
                extra.append(p)
                tag = "ONLY ON THE CONSOLE"
            lines.append(f"{tag:62}  {p}  ({console[p]} bytes)")
    finally:
        try:
            f.quit()
        except Exception:
            pass
        done = sum(counts.values())
        summary = ", ".join(f"{v} {k}" for k, v in sorted(counts.items(), key=lambda kv: -kv[1]))
        head = (f"{archive_path(active).name} (in place){''.join(f' and {archive_path(s).name} (stored)' for s in sets)} "
                f"vs console {time.strftime('%Y-%m-%d %H:%M:%S')}{' (parts only)' if parts else ''}\n"
                f"{done} of {len(jobs)} bundle files checked: {summary}\n"
                f"{len(extra)} theme-folder files only on the console; {len(cache)} Atmosphère cache files; "
                f"{len(guard)} boot guard files" + (f"; {len(others)} stored for another firmware" if others else "") + "\n"
                + (f"STOPPED: {stopped}\n" if stopped else ""))
        report = OUT / ("compare-parts.txt" if parts else "compare.txt")
        report.write_text(head + "\n" + "\n".join(lines) + "\n", encoding="utf-8")
        print("\n" + head + f"-> {report.relative_to(ROOT)}")


def main() -> None:
    args = sys.argv[1:]
    wait = 600.0
    if "--wait" in args:
        k = args.index("--wait"); wait = float(args[k + 1]); del args[k:k + 2]
    if args[:1] == ["fetch"]:
        fetch(wait)
    elif args[:1] == ["build"] and len(args) == 3 and args[1] == "--font":
        build(Path(args[2]))
    elif args[:1] == ["compare"]:
        compare(wait, parts="--parts" in args)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
