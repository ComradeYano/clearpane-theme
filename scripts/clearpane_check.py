"""Checks Clearpane's Install / Remove on the console against the private bundle (build/bundle/), over sys-ftpd.

  record    fetch SD:/config/clearpane/installed.json (one small RETR) to build/bundle/installed-record.json and check
            it. Formats 1 to 3 (stage 5, Clearpane 0.5.0: one install per firmware). The full install for the bundle's
            firmware: paths against the bundle manifest (plus the boot guard's module, and NXThemes Installer's
            lock-screen patch when Clearpane wrote it), the recorded hash of every non-archive file against the
            bundle's copy (archives are Clearpane's own Yaz0, so their bytes differ from the bundle's: `make
            bundle-compare` checks their content). Every install: each recorded size against the console's STAT
            listing, or against the copy in a set the boot guard stores. .cptmp leftovers.
  removed   after Remove and a restart: STAT listing of the theme's folders (no data transfers) saved to
            build/bundle/console-inventory-removed.json, sorted against the last fetched record (every install), the
            bundle and the inventory taken before Clearpane's first install (build/bundle/console-inventory.json).
            --stock-module: NXThemes Installer's own boot module is expected back (Remove puts back what Install
            replaced), at the sizes of the reference copy in build/guard/stock-module/ if there is one. --kept PATH
            (repeatable): a recorded file the user kept at Remove ("Keep it"), expected to stay.
  diff A B  compare two local record copies (per install: paths, sizes, SHA-256, order)
  change    for the console check of Remove's question: rewrites SD:/atmosphere/contents/0100000000000039/romfs/dummy.bin
            (the font switch's 3-byte file, which nothing reads) with 3 other bytes, so it no longer matches the record

Exit code 1 on any finding. Usage: python -I scripts/clearpane_check.py record | removed [--stock-module]
[--kept PATH ...] | diff <a.json> <b.json> | change [--wait S]"""
import hashlib
import io
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from deploy import settings  # noqa: E402
from deploy_font import connect  # noqa: E402
from pull_screenshot import Ftp  # noqa: E402
from console_inventory import ROOTS, TITLES, walk  # noqa: E402

B = ROOT / "build" / "bundle"
TREE = B / "Clearpane-SD"
FIRMWARE = "21.0.0"  # the bundle's firmware
RECORD = "/config/clearpane/installed.json"
SD = "sdmc:"  # the record's path prefix
GUARD_MODULE = "atmosphere/contents/00FF007468656D65/"  # Clearpane's boot guard (stage 4)
LOCK_PATCH = "atmosphere/exefs_patches/NxThemesInstaller/"
DUMMY = "/atmosphere/contents/0100000000000039/romfs/dummy.bin"
SET = re.compile(r"^config/clearpane/sets/([^/]+)/(.+)$")


def bundle_files() -> dict:
    m = json.loads((TREE / "themes/Clearpane/bundle/manifest.json").read_text(encoding="utf-8"))
    return {f["path"]: f for f in m["files"]}


def installs(rec: dict) -> list[dict]:
    """Each install of a record as a format 3 entry (formats 1 and 2 hold one, at the top level)."""
    if rec.get("format") == 3:
        return rec["installs"]
    return [{"firmware": rec.get("firmware"), "hash": "", "kind": "full", "complete": rec.get("complete"),
             "app_version": "", "files": rec.get("files", [])}]


def record() -> bool:
    want = bundle_files()
    f = Ftp(settings())
    try:
        console = {}
        for r in ROOTS:
            walk(f, r, console)
        console = {p.lstrip("/"): s for p, s in console.items()}
        raw = f.get(RECORD)
    finally:
        f.quit()
    out = B / "installed-record.json"
    out.write_bytes(raw)
    rec = json.loads(raw)
    entries = installs(rec)
    print(f"record: {len(raw)} bytes, format {rec.get('format')}, {len(entries)} install(s) -> {out.relative_to(ROOT)}")
    stored = {}  # (set hash, path) -> size of the copy the boot guard keeps
    for p, s in console.items():
        m = SET.match(p)
        if m:
            stored[m.group(2)] = (m.group(1), s)
    ok = True
    for e in entries:
        kind = e.get("kind", "full")
        print(f"\ninstall: firmware {e.get('firmware')}, hash {(e.get('hash') or '?')[:12]}, {kind}, complete "
              f"{e.get('complete')}, app {e.get('app_version') or '?'}, {len(e['files'])} files")
        paths, odd = {}, []
        for x in e["files"]:
            if x["path"].startswith(SD + "/"):
                paths[x["path"][len(SD) + 1:]] = x
            else:
                odd.append(x["path"])
        size_bad, missing, in_set = [], [], 0
        for p, x in paths.items():
            if p in console:
                if console[p] != x["size"]:
                    size_bad.append((p, console[p], x["size"]))
            elif p in stored:
                in_set += 1
                if stored[p][1] != x["size"]:
                    size_bad.append((p, stored[p][1], x["size"]))
            else:
                missing.append(p)
        if e.get("firmware") == FIRMWARE and kind == "full":
            # the files of the bundle, the boot guard's module, and the lock-screen patch if Clearpane wrote it
            extra = sorted(p for p in paths if p.startswith((GUARD_MODULE, LOCK_PATCH)) and p not in want)
            outside = sorted(set(paths) - set(want) - set(extra))
            print(f"boot guard / lock-screen patch files in the record: {extra}")
            print(f"record paths outside the bundle: {outside}")
            print(f"bundle paths not in the record (expected: files that were on the card before, e.g. "
                  f"NxThemesInstaller's IPS): {sorted(set(want) - set(paths))}")
        else:
            outside = []
            print(f"paths: {sorted(paths)[:12]}{' ...' if len(paths) > 12 else ''}")
        # non-archive files the bundle has too are the bundle's bytes (version_hash.bin carries each install's stamp)
        sha_bad = [p for p, x in paths.items() if p in want and not p.endswith((".szs", "version_hash.bin"))
                   and hashlib.sha256((TREE / p).read_bytes()).hexdigest() != x.get("sha256", "").lower()]
        print(f"unexpected path prefix: {odd}")
        print(f"in place: {len(paths) - in_set - len(missing)}, in a set the boot guard stores: {in_set}, "
              f"missing: {missing}")
        print(f"size differs from the record: {size_bad}")
        print(f"non-archive files whose recorded hash differs from the bundle's: {sha_bad}")
        ok &= e.get("complete") is True and not (odd or outside or missing or size_bad or sha_bad)
    leftovers = sorted(p for p in console if p.endswith(".cptmp"))
    print(f"\n.cptmp leftovers: {leftovers}")
    return ok and not leftovers


def removed(stock_module: bool, kept: list[str]) -> bool:
    """kept: recorded files the user chose to keep at Remove (changed since install), expected to stay"""
    rec = json.loads((B / "installed-record.json").read_text(encoding="utf-8"))
    recorded = {x["path"][len(SD):] for e in installs(rec) for x in e["files"]}  # "/atmosphere/..."
    bundle = {"/" + p for p in bundle_files()}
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
        fa = {x["path"]: x for x in ea["files"]}
        fb = {x["path"]: x for x in eb["files"]}
        print(f"files: {len(fa)} vs {len(fb)}")
        only_a, only_b = sorted(set(fa) - set(fb)), sorted(set(fb) - set(fa))
        print(f"only in the first: {only_a}")
        print(f"only in the second: {only_b}")
        changed = [p for p in sorted(set(fa) & set(fb))
                   if (fa[p]["size"], fa[p].get("sha256", "").lower()) != (fb[p]["size"], fb[p].get("sha256", "").lower())]
        print(f"same path, different size or hash: {len(changed)}")
        for p in changed:
            print(f"  {p}: {fa[p]['size']} {fa[p].get('sha256', '')[:12]} vs {fb[p]['size']} {fb[p].get('sha256', '')[:12]}")
        print(f"same order: {[x['path'] for x in ea['files']] == [x['path'] for x in eb['files']]}")
        same &= not (only_a or only_b or changed) and ea.get("complete") == eb.get("complete")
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
