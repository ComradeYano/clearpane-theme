"""The dark style is unchanged (design/proposals/LightStyle.md, 3.3): the bundle `make bundle` just built against the
1.0.0 reference, file by file (path, size, SHA-256 from the two manifests; their README and manifest carry the build
date), and the patch files' role resolution (style.py check). Then whether the installer fork's patch set holds this
dark (its results' hashes, fade patches and font against the bundle) and whether the light bundle is made from the
theme's files as they are now: both only said, since they're behind while a change is under way.

The reference is build/reference/dark-1.0.0/Clearpane-SD (copied from the 1.0.0 bundle before the light work began).
A deliberate change to dark (LightStyle.md: the fade patch set in stage 6; the game title's blue, the lock-screen
icons and the All Software name colour, 2026-11-15) is listed in design/dark-changes.txt (or, one-off, with
--expect): bundle paths, and the patch files behind them (relative to src/themes, e.g. home/layout.json), whose dark
differences style.py check lists. An expected file that turns out identical fails. --fork (`make dark-proof FORK=1`,
which has just rebuilt it from both bundles): the fork's patch set must hold this dark, and git must see no change in it.

Usage: python -I scripts/dark_proof.py [--fork] [--expect PATH ...]   (--expect last)
"""
import json
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bundle  # noqa: E402
from bflan_dump import yaz0  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
REF = ROOT / "build" / "reference" / "dark-1.0.0" / "Clearpane-SD" / "themes" / "Clearpane" / "bundle" / "manifest.json"
NEW = bundle.tree("dark") / bundle.INFO / "manifest.json"
FORK_PATCHSET = "SwitchThemesNX/romfs/clearpane"
CHANGES = ROOT / "design" / "dark-changes.txt"  # the deliberate changes to dark since 1.0.0, read on every run


def unpacked(path: str) -> str:
    return bundle.sha(yaz0((bundle.tree("dark") / path).read_bytes()))


def behind() -> list[str]:
    """What of the new dark the fork's patch set doesn't hold"""
    romfs = ROOT / "installer" / FORK_PATCHSET
    data = json.loads((romfs / f"{bundle.FIRMWARE}.json").read_text(encoding="utf-8"))
    if data.get("format") != 3:
        return [f"all of it (format {data.get('format')})"]
    held = {f"atmosphere/contents/{t['title']}/romfs{f['path']}": f["dark"]["result_sha256"]
            for t in data["titles"] for f in t["files"]}
    there = [f["path"] for f in bundle.manifest("dark")["files"] if f["path"].endswith(".szs")]
    with ProcessPoolExecutor(8) as pool:
        now = dict(zip(there, pool.map(unpacked, there)))
    out = sorted(p for p in set(held) | set(now) if held.get(p) != now.get(p))
    for t in data["titles"]:
        if "fade" in t and (romfs / t["fade"]["file"]).read_bytes() != (bundle.tree("dark") / t["fade"]["dest"]).read_bytes():
            out.append(t["fade"]["dest"])
    font = (bundle.tree("dark") / "atmosphere/contents/0100000000000811/romfs/nintendo_udsg-r_std_003.bfttf").read_bytes()
    if bundle.bfttf((romfs / data["font"]["file"]).read_bytes()) != font:
        out.append("the font")
    return out


def main() -> int:
    args = sys.argv[1:]
    expect = set()
    if "--expect" in args:
        k = args.index("--expect")
        expect = set(args[k + 1:])
        args = args[:k]
    if CHANGES.exists():
        listed = {l.strip() for l in CHANGES.read_text(encoding="utf-8").splitlines()
                  if l.strip() and not l.lstrip().startswith("#")}
        print(f"deliberate changes: {len(listed)} in {CHANGES.relative_to(ROOT).as_posix()}"
              f"{f', {len(expect - listed)} more from --expect' if expect - listed else ''}")
        expect |= listed
    fails = 0
    ref = {f["path"]: f for f in json.loads(REF.read_text(encoding="utf-8"))["files"]}
    new = {f["path"]: f for f in json.loads(NEW.read_text(encoding="utf-8"))["files"]}
    same = sorted(p for p in ref if p in new and ref[p]["sha256"] == new[p]["sha256"])
    changed = sorted(p for p in ref if p in new and ref[p]["sha256"] != new[p]["sha256"])
    gone, added = sorted(set(ref) - set(new)), sorted(set(new) - set(ref))
    # --expect names bundle paths and patch files (relative to src/themes, e.g. home/layout.json, for style.py check)
    patch_files = sorted(e for e in expect if e not in ref and e.endswith(".json"))
    for e in sorted(expect - set(ref) - set(patch_files)):
        print(f"  FAIL  --expect {e}: neither a bundle file nor a patch file")
        fails += 1
    for p in changed:
        ok = p in expect
        print(f"  {'ok  ' if ok else 'FAIL'}  changed{' (expected)' if ok else ''}: {p}  {ref[p]['size']} -> {new[p]['size']} bytes")
        fails += 0 if ok else 1
    for p in sorted(expect & set(same)):
        print(f"  FAIL  expected a change, still identical: {p}")
        fails += 1
    for p in gone:
        print(f"  FAIL  missing from the new bundle: {p}")
    for p in added:
        print(f"  FAIL  not in the reference: {p}")
    fails += len(gone) + len(added)
    print(f"bundle: {len(same)} of {len(ref)} files identical to dark 1.0.0 (manifest built {json.loads(NEW.read_text(encoding='utf-8'))['built']})")
    r = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "style.py"), "check"]
                       + (["--expect", *patch_files] if patch_files else []), capture_output=True, text=True)
    lines = r.stdout.strip().splitlines() or ["?"]
    for line in lines:  # the deliberate changes, difference by difference
        if "as expected" in line or "change was expected" in line or line.startswith("        "):
            print(f"  {line}")
    print(f"style.py check: {lines[-1]}")
    fails += 0 if r.returncode == 0 else 1
    old = behind()
    print(f"the app's patch set ({FORK_PATCHSET}) holds this dark: "
          + ("yes" if not old else f"no, {len(old)} behind (make bundles, make patchset): {', '.join(old[:6])}"))
    if "--fork" in args:
        g = subprocess.run(["git", "-C", str(ROOT / "installer"), "status", "--porcelain", "--", FORK_PATCHSET],
                           capture_output=True, text=True)
        dirty = [l for l in g.stdout.splitlines() if l.strip()]
        print(f"rebuilt from both bundles: {'git sees no change' if not dirty else f'{len(dirty)} files changed: ' + ', '.join(dirty[:6])}")
        fails += (1 if dirty else 0) + (1 if old else 0)
    try:
        light = bundle.manifest("light").get("sources") == bundle.sources()
    except SystemExit:
        light = False
    print(f"the light bundle is made from the theme's files as they are now: {'yes' if light else 'no (make bundle STYLE=light)'}")
    if fails:
        print(f"{fails} difference(s)")
    else:
        print("dark changed only where expected" if expect else "dark is unchanged")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
