"""Checks Clearpane's Install / Remove on the console against the private bundles (build/bundle/), over sys-ftpd.

  record    fetch SD:/config/clearpane/installed.json and the boot guard's list (two small RETRs) to
            build/bundle/installed-record.json and check them. Formats 1 to 4 (stage 5, Clearpane 0.5.0: one install per
            firmware; 1.1.0: each style's files apart). Every install: each recorded file is where it belongs, at its
            recorded size (STAT listing, no other transfers): the shared files and the active style's in place, the other
            style's in the set the boot guard stores. An install for the bundles' firmware also: paths against the bundle
            manifests (plus the boot guard's module, and NXThemes Installer's lock-screen patch when Clearpane wrote
            it), and every recorded hash: the archives against build/bundle/expected-szs.json (patchset.py: each archive
            as the app compresses it), the rest against the bundle's copy. .cptmp leftovers. A 1.0.0 install is checked
            against 1.0.0's bundle (build/reference/), its archives by size only.
  removed   after Remove and a restart: STAT listing of the theme's folders (no data transfers) saved to
            build/bundle/console-inventory-removed.json, sorted against the last fetched record (every install), the
            bundle and the inventory taken before Clearpane's first install (build/bundle/console-inventory.json).
            --stock-module: NXThemes Installer's own boot module is expected back (Remove puts back what Install
            replaced), at the sizes of the reference copy in build/guard/stock-module/ if there is one. --kept PATH
            (repeatable): a recorded file the user kept at Remove ("Keep it"), expected to stay.
  diff A B  compare two local record copies (per install and style: paths, sizes, SHA-256, order)
  change    for the console check of Remove's question: rewrites SD:/atmosphere/contents/0100000000000039/romfs/dummy.bin
            (the font switch's 3-byte file, which nothing reads) with 3 other bytes, so it no longer matches the record

Exit code 1 on any finding. Usage: python -I scripts/clearpane_check.py record | removed [--stock-module]
[--kept PATH ...] | diff <a.json> <b.json> | change [--wait S]"""
import hashlib
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from bundle import INFO, moves_with_style, tree  # noqa: E402
from deploy import settings  # noqa: E402
from deploy_font import connect  # noqa: E402
from pull_screenshot import Ftp  # noqa: E402
from console_inventory import ROOTS, TITLES, walk  # noqa: E402

B = ROOT / "build" / "bundle"
EXPECTED = B / "expected-szs.json"
FIRMWARE = "21.0.0"  # the bundles' firmware
OLD = {"1.0.0": ROOT / "build" / "reference" / "dark-1.0.0" / "Clearpane-SD"}  # earlier versions' own bundles
RECORD = "/config/clearpane/installed.json"
LIST = "config/clearpane/guard.txt"
SETS = "config/clearpane/sets/"
SD = "sdmc:"  # the record's path prefix
GUARD_MODULE = "atmosphere/contents/00FF007468656D65/"  # Clearpane's boot guard (stage 4)
LOCK_PATCH = "atmosphere/exefs_patches/NxThemesInstaller/"
DUMMY = "/atmosphere/contents/0100000000000039/romfs/dummy.bin"


def bundle_files(folder: Path) -> dict:
    m = json.loads((folder / INFO / "manifest.json").read_text(encoding="utf-8"))
    return {f["path"]: f for f in m["files"]}


def installs(rec: dict) -> list[dict]:
    """Each install of a record as a format 4 entry: "files" shared by the styles, "styles" by name. Formats 1 and 2 hold
    one install at the top level, format 3 one per firmware; their one list holds the shared and the dark files."""
    if rec.get("format") == 4:
        return rec["installs"]
    entries = rec["installs"] if rec.get("format") == 3 else [
        {"firmware": rec.get("firmware"), "hash": "", "kind": "full", "complete": rec.get("complete"),
         "app_version": "", "files": rec.get("files", [])}]
    out = []
    for e in entries:
        moves = [moves_with_style(x["path"].removeprefix(SD + "/")) for x in e["files"]]
        out.append({**e, "files": [x for x, m in zip(e["files"], moves) if not m],
                    "styles": {"dark": [x for x, m in zip(e["files"], moves) if m]}})
    return out


def read_list(data: bytes) -> dict:
    """The header of a boot guard list: version, hash, firmware, style (Clearpane 1.0.0's lists are dark), and its paths"""
    lines = data.decode("ascii", "replace").split("\n")
    out = {"version": lines[0].removeprefix("clearpane-guard ") if lines[0].startswith("clearpane-guard ") else "",
           "hash": "", "firmware": "", "style": "dark", "paths": [x for x in lines[1:] if x.startswith("/")]}
    for x in lines[1:]:
        key, _, value = x.partition(" ")
        if key in ("hash", "firmware", "style"):
            out[key] = value
    return out


def check(rec: dict, listed: dict | None, console: dict) -> bool:
    """A record against the console's files (path: size, no leading slash) and the active list (None if there's none)"""
    ok = True
    predicted = json.loads(EXPECTED.read_text(encoding="utf-8")) if EXPECTED.exists() else {}
    print(f"boot guard's list: " + (f"version {listed['version']}, firmware {listed['firmware']}, {listed['style']} style, "
                                    f"{len(listed['paths'])} files" if listed else "not active"))
    known = set()
    for e in installs(rec):
        kind, fw, version = e.get("kind", "full"), e.get("firmware"), (e.get("hash") or "").lower()
        n = len(e["files"]) + sum(len(x) for x in e["styles"].values())
        print(f"\ninstall: firmware {fw}, hash {version[:12] or '?'}, {kind}, complete {e.get('complete')}, app "
              f"{e.get('app_version') or '?'}, {n} files: {len(e['files'])} shared"
              + "".join(f", {len(x)} {st}" for st, x in e["styles"].items()))
        ok &= e.get("complete") is True
        old = OLD.get(e.get("app_version") or "")
        ours = fw == FIRMWARE and (kind == "full" or bool(predicted))
        for st, files in [("", e["files"]), *e["styles"].items()]:
            label = st or "shared"
            paths = {x["path"][len(SD) + 1:]: x for x in files if x["path"].startswith(SD + "/")}
            odd = [x["path"] for x in files if not x["path"].startswith(SD + "/")]
            folders = [""]  # where the files belong: in place, or in the guard's stored set for the style
            here = bool(listed) and (listed["hash"].lower() == version or (not version and listed["firmware"] == fw))
            if st and not (here and listed["style"] == st):
                folders = [f"{SETS}{version}-{st}/", f"{SETS}{version}/"]
                folder = next((d for d in folders if any(p.lower().startswith(d.lower()) for p in console)), folders[0])
                folders = [folder]
            at = {p.lower(): s for p, s in console.items()} if st else console
            missing, size_bad = [], []
            for p, x in paths.items():
                where = folders[0] + p
                known.add(where.lower())
                got = at.get(where.lower() if st else where)
                if got is None:
                    missing.append(where)
                elif got != x["size"]:
                    size_bad.append((where, got, x["size"]))
            place = "in place" if not folders[0] else f"stored in {folders[0]}"
            print(f"  {label}: {len(paths) - len(missing)} of {len(paths)} {place}")
            for title, found in (("unexpected path prefix", odd), ("missing", missing), ("size differs from the record", size_bad)):
                if found:
                    print(f"    {title}: {found[:20]}{f' (and {len(found) - 20} more)' if len(found) > 20 else ''}")
                    ok = False
            if not (ours or (old and fw == FIRMWARE)):
                continue
            folder = old or tree(st or "dark")
            want = {p: w for p, w in bundle_files(folder).items() if moves_with_style(p) == bool(st)}
            if kind == "full":
                # the boot guard's module, and the lock-screen patch if Clearpane wrote it, aren't in the bundle's list
                extra = sorted(p for p in paths if p.startswith((GUARD_MODULE, LOCK_PATCH)) and p not in want)
                outside, absent = sorted(set(paths) - set(want) - set(extra)), sorted(set(want) - set(paths))
                absent = [p for p in absent if not p.startswith(LOCK_PATCH)]  # there before, so not recorded
                if extra:
                    print(f"    boot guard / lock-screen patch files: {extra}")
                for title, found in (("paths outside the bundle", outside), ("bundle paths not in the record", absent)):
                    if found:
                        print(f"    {title}: {found}")
                        ok = False
            sha_bad, checked = [], 0
            for p, x in paths.items():
                if p.endswith(".szs"):
                    w = None if old else predicted.get(st, {}).get(p, {}).get("sha256")
                else:
                    w = hashlib.sha256((folder / p).read_bytes()).hexdigest() if p in want else None
                if w is None:
                    continue
                checked += 1
                if x.get("sha256", "").lower() != w:
                    sha_bad.append(p)
            print(f"    hashes: {checked - len(sha_bad)} of {checked} as this version's files"
                  + (f"; {len(paths) - checked} not compared" if checked < len(paths) else ""))
            if sha_bad:
                print(f"    hash isn't this version's: {sha_bad[:20]}{f' (and {len(sha_bad) - 20} more)' if len(sha_bad) > 20 else ''}")
                ok = False
    leftovers = sorted(p for p in console if p.endswith((".cptmp", ".cpoff")))
    strays = sorted(p for p in console if p.startswith(SETS) and p.lower() not in known and not p.endswith("/guard.txt"))
    print(f"\n.cptmp / .cpoff leftovers: {leftovers or 'none'}")
    print(f"files in the guard's sets that no install names: {strays[:10] or 'none'}")
    return ok and not leftovers and not strays


def record() -> bool:
    f = Ftp(settings())
    try:
        console = {}
        for r in ROOTS:
            walk(f, r, console)
        console = {p.lstrip("/"): s for p, s in console.items()}
        if RECORD.lstrip("/") not in console:
            print(f"no install record on the console: Clearpane's theme isn't installed ({len(console)} files in the "
                  "folders it uses; `removed` sorts them)")
            return False
        raw = f.get(RECORD)
        listed = read_list(f.get("/" + LIST)) if LIST in console else None
    finally:
        f.quit()
    out = B / "installed-record.json"
    out.write_bytes(raw)
    rec = json.loads(raw)
    print(f"record: {len(raw)} bytes, format {rec.get('format')}, {len(installs(rec))} install(s) -> {out.relative_to(ROOT)}")
    return check(rec, listed, console)

def removed(stock_module: bool, kept: list[str]) -> bool:
    """kept: recorded files the user chose to keep at Remove (changed since install), expected to stay"""
    rec = json.loads((B / "installed-record.json").read_text(encoding="utf-8"))
    recorded = {x["path"][len(SD):] for e in installs(rec) for files in (e["files"], *e["styles"].values())
                for x in files}  # "/atmosphere/..."
    bundle = {"/" + p for p in bundle_files(tree("dark"))}  # both styles' bundles have the same paths
    before = json.loads((B / "console-inventory.json").read_text(encoding="utf-8"))
    f = Ftp(settings())
    try:
        contents = {n.upper() for n, d, _ in f.ls("/atmosphere/contents") if d}
        patches = {n for n, d, _ in f.ls("/atmosphere/exefs_patches") if d}
        config = {n for n, d, _ in f.ls("/config") if d}
        now = {}
        for r in ROOTS:
            walk(f, r, now)
    finally:
        f.quit()
    out = B / "console-inventory-removed.json"
    out.write_text(json.dumps(now, indent=1), encoding="utf-8")
    print(f"{len(now)} files in the theme's folders now; {len(before)} before Clearpane's first install; "
          f"last record {len(recorded)} files -> {out.relative_to(ROOT)}")
    groups: dict[str, list[str]] = {}
    for p, s in sorted(now.items()):
        if stock_module and p.startswith("/" + GUARD_MODULE):
            k = "NXThemes Installer's own module, put back by Remove"
        elif p in kept:
            k = "recorded, changed and kept at Remove (expected)"
        elif p in recorded:
            k = "FAIL recorded by Clearpane, still there"
        elif p.endswith(".cptmp"):
            k = "FAIL .cptmp leftover"
        elif p.startswith("/" + LOCK_PATCH):
            k = "NxThemesInstaller's lock-screen patch (kept unless the record lists it)"
        elif p.endswith("/romfs_metadata.bin"):
            k = "Atmosphere's romfs_metadata.bin cache (not ours; kept)"
        elif p in before and p not in bundle:
            k = "there before Clearpane, not the theme's (other mods)"
        elif p in bundle:
            k = "FAIL a bundle file, not in the record"
        else:
            k = "new / unknown: look at it"
        groups.setdefault(k, []).append(f"{s:>10}  {p}")
    for k, rows in groups.items():
        print(f"\n{k}: {len(rows)}")
        for r in rows[:40]:
            print("  " + r)
        if len(rows) > 40:
            print(f"  ... {len(rows) - 40} more")
    others = {p: s for p, s in before.items() if p not in bundle and not p.endswith("/romfs_metadata.bin")}
    gone = sorted(p for p in others if p not in now)
    resized = sorted(p for p in others if p in now and now[p] != others[p])
    module_back = any(p == f"/{GUARD_MODULE}exefs.nsp" for p in now)
    print(f"\nother mods' files in the earlier inventory: {len(others)}; gone now: {gone}; size changed: {resized}")
    print(f"title folders still there: {sorted(t for t in TITLES if t.upper() in contents)}")
    print(f"exefs_patches folders: {sorted(patches)}")
    print(f"/config/clearpane present: {'clearpane' in config}")
    if stock_module:
        print(f"NXThemes Installer's module back in place: {module_back}")
        ref = B.parent / "guard" / "stock-module"  # the copy `ftp_pull.py` took before Clearpane replaced it
        if ref.is_dir():
            for name, remote in (("exefs.nsp", "exefs.nsp"), ("toolbox.json", "toolbox.json"), ("boot2.flag", "flags/boot2.flag")):
                want = (ref / name).stat().st_size if (ref / name).exists() else None
                got = now.get(f"/{GUARD_MODULE}{remote}")
                print(f"  {remote}: {got} bytes on the console, {want} in the reference copy")
                module_back &= got == want
    missing_kept = [p for p in kept if p not in now]
    if kept:
        print(f"kept files still there: {[p for p in kept if p in now]}; missing: {missing_kept}")
    return (not any(k.startswith("FAIL") for k in groups) and not gone and "clearpane" not in config
            and (module_back or not stock_module) and not missing_kept)


def diff(pa: str, pb: str) -> bool:
    a, b = (json.loads(Path(p).read_text(encoding="utf-8")) for p in (pa, pb))
    print(f"format: {a.get('format')!r} vs {b.get('format')!r}")
    key = lambda e: (e.get("firmware"), (e.get("hash") or "").lower(), e.get("kind", "full"))
    ia, ib = {key(e): e for e in installs(a)}, {key(e): e for e in installs(b)}
    print(f"installs: {sorted(ia)} vs {sorted(ib)}")
    same = set(ia) == set(ib)
    for k in sorted(set(ia) & set(ib)):
        ea, eb = ia[k], ib[k]
        print(f"\n{k}: complete {ea.get('complete')!r} vs {eb.get('complete')!r}")
        same &= ea.get("complete") == eb.get("complete")
        for st in ["", *sorted(set(ea["styles"]) | set(eb["styles"]))]:
            la = ea["styles"].get(st, []) if st else ea["files"]
            lb = eb["styles"].get(st, []) if st else eb["files"]
            fa, fb = {x["path"]: x for x in la}, {x["path"]: x for x in lb}
            print(f"{st or 'shared'} files: {len(fa)} vs {len(fb)}")
            only_a, only_b = sorted(set(fa) - set(fb)), sorted(set(fb) - set(fa))
            print(f"  only in the first: {only_a}")
            print(f"  only in the second: {only_b}")
            changed = [p for p in sorted(set(fa) & set(fb))
                       if (fa[p]["size"], fa[p].get("sha256", "").lower()) != (fb[p]["size"], fb[p].get("sha256", "").lower())]
            print(f"  same path, different size or hash: {len(changed)}")
            for p in changed:
                print(f"    {p}: {fa[p]['size']} {fa[p].get('sha256', '')[:12]} vs {fb[p]['size']} {fb[p].get('sha256', '')[:12]}")
            print(f"  same order: {[x['path'] for x in la] == [x['path'] for x in lb]}")
            same &= not (only_a or only_b or changed)
    return same

def change(wait: float) -> bool:
    ftp = connect(settings(), wait)
    try:
        size = ftp.size(DUMMY)
        if size != 3:
            print(f"{DUMMY}: {size} bytes, expected the font switch's 3: not changed")
            return False
        ftp.storbinary(f"STOR {DUMMY}", io.BytesIO(b"cpt"))
        ok = ftp.size(DUMMY) == 3
    finally:
        try:
            ftp.quit()
        except Exception:
            ftp.close()
    print(f"{DUMMY}: rewritten with 3 other bytes (same size): Remove should now ask about this one file" if ok
          else f"{DUMMY}: the write didn't come out at 3 bytes")
    return ok


def main() -> None:
    args = sys.argv[1:]
    wait = 60.0
    if "--wait" in args:
        k = args.index("--wait")
        wait = float(args[k + 1])
        del args[k:k + 2]
    if args[:1] == ["record"]:
        ok = record()
    elif args[:1] == ["removed"]:
        kept = [args[i + 1] for i, a in enumerate(args) if a == "--kept" and i + 1 < len(args)]
        ok = removed("--stock-module" in args, kept)
    elif args[:1] == ["diff"] and len(args) == 3:
        ok = diff(args[1], args[2])
    elif args[:1] == ["change"]:
        ok = change(wait)
    else:
        raise SystemExit(__doc__)
    print("\nOK" if ok else "\nFINDINGS (see above)")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
