"""Is a new Clearpane.nro the tested one, built again from another commit? The builds are reproducible (three builds of the
same code compared, 2026-12-24): only the commit's name in the program ("Commit: CI-<sha>") and the build ID the linker
makes from the program (in the NRO header and in the GNU note) may differ. Everything else has to be byte-identical:
the rest of the program, the icon, the NACP and every file in the RomFS.

So a release built from main needs no new round on the console when only documents changed since the tested build.
Exit code 1 when anything else differs.
Usage: python -I scripts/nro_compare.py TESTED.nro NEW.nro
"""
import hashlib
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nro_check import romfs_files  # noqa: E402

COMMIT = re.compile(rb"Commit: CI-([0-9a-f]{40})")
ID_AT, ID_SIZE = 0x40, 0x20    # the build ID in the NRO header (a SHA-1, padded with zeros)


def parts(path: Path) -> dict:
    nro = path.read_bytes()
    if nro[0x10:0x14] != b"NRO0":
        raise SystemExit(f"{path}: not an NRO")
    end = struct.unpack_from("<I", nro, 0x18)[0]
    if nro[end:end + 4] != b"ASET":
        raise SystemExit(f"{path}: no asset section")
    icon_off, icon_size, nacp_off, nacp_size, romfs_off, romfs_size = struct.unpack_from("<6Q", nro, end + 8)
    program = bytearray(nro[:end])
    commits = [(m.start(1), m.group(1).decode()) for m in COMMIT.finditer(program)]
    if len(commits) != 1:
        raise SystemExit(f"{path}: the commit's name is in the program {len(commits)} times, not once")
    build_id = bytes(program[ID_AT:ID_AT + 20])
    note = program.find(b"GNU\0" + build_id)
    if note < 0:
        raise SystemExit(f"{path}: the header's build ID isn't in the program's GNU note")
    for at, size in ((commits[0][0], 40), (ID_AT, ID_SIZE), (note + 4, 20)):
        program[at:at + size] = bytes(size)
    return {"size": len(nro), "sha256": hashlib.sha256(nro).hexdigest(), "commit": commits[0][1], "program": bytes(program),
            "icon": nro[end + icon_off:end + icon_off + icon_size], "nacp": nro[end + nacp_off:end + nacp_off + nacp_size],
            "image": nro[end:], "romfs": romfs_files(nro[end + romfs_off:end + romfs_off + romfs_size])}


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    old, new = (parts(Path(p)) for p in sys.argv[1:3])
    for name, p in (("tested", old), ("new", new)):
        print(f"{name}: {p['size']:,} bytes, commit {p['commit'][:12]}, sha256 {p['sha256']}")
    ok = True
    if len(old["program"]) != len(new["program"]):
        same, detail = False, f"{len(old['program']):,} and {len(new['program']):,} bytes"
    else:
        diff = sum(a != b for a, b in zip(old["program"], new["program"])) if old["program"] != new["program"] else 0
        same, detail = not diff, f"{len(new['program']):,} bytes, {diff:,} differ beside the commit's name and the build ID"
    print(f"program: same {same} ({detail})")
    ok &= same
    for name in ("icon", "nacp"):
        same = old[name] == new[name]
        print(f"{name}: same {same}")
        ok &= same
    a, b = old["romfs"], new["romfs"]
    changed = sorted(k for k in a.keys() & b.keys() if a[k] != b[k])
    print(f"RomFS: {len(b)} files, {len(b) - len(changed) - len(b.keys() - a.keys())} identical; changed: {changed[:8]}; "
          f"only in the tested one: {sorted(a.keys() - b.keys())[:8]}; only in the new one: {sorted(b.keys() - a.keys())[:8]}")
    ok &= not changed and a.keys() == b.keys()
    same = old["image"] == new["image"]    # everything after the program, the RomFS's own tables and padding included
    print(f"the whole asset section, byte for byte: same {same}")
    if ok and not same:
        print("  (the icon, the NACP and every file are the same, so it's in the tables or the padding: look before trusting it)")
    ok &= same
    print("OK: the tested build under another commit" if ok else "DIFFERENT (see above): test it on the console again")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
