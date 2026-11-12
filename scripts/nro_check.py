"""Checks a built Clearpane .nro before it goes to the console: NACP title / author / version (against the fork's
Makefile APP_VERSION and APP_AUTHOR), the icon (against the fork's Clearpane.jpg), the RomFS (the update-check module's
THEME_SYMODULE tag, folders) and the SHA-256; and that every file of the fork's patch set and parts
(installer/SwitchThemesNX/romfs/clearpane/, stage 5: parts/ and the font's OFL.txt too) is byte-identical inside the
NRO's RomFS, and that upstream's part previews (screenshots with game box art) are gone.
Exit code 1 on a mismatch. Usage: python -I scripts/nro_check.py [file.nro]  (default build/installer/Clearpane.nro)"""
import hashlib
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORK = ROOT / "installer" / "SwitchThemesNX"


def romfs_files(romfs: bytes) -> dict[str, bytes]:
    h = struct.unpack_from("<10Q", romfs, 0)  # header size, dir hash, dir meta, file hash, file meta (off, size), data
    dm_off, dm_size, fm_off, fm_size, data_off = h[3], h[4], h[7], h[8], h[9]
    dirs = {}
    i = 0
    while i < dm_size:
        parent, _, _, _, _, nl = struct.unpack_from("<6I", romfs, dm_off + i)
        dirs[i] = (parent, romfs[dm_off + i + 24:dm_off + i + 24 + nl].decode())
        i += 24 + ((nl + 3) & ~3)

    def full(d: int) -> str:
        parts = []
        while d in dirs and d != 0:
            parts.append(dirs[d][1])
            d = dirs[d][0]
        return "/".join(reversed(parts))

    files = {}
    i = 0
    while i < fm_size:
        parent, _, doff, dsz, _, nl = struct.unpack_from("<IIQQII", romfs, fm_off + i)
        name = romfs[fm_off + i + 32:fm_off + i + 32 + nl].decode()
        p = full(parent)
        files[(p + "/" if p else "") + name] = romfs[data_off + doff:data_off + doff + dsz]
        i += 32 + ((nl + 3) & ~3)
    return files


def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build" / "installer" / "Clearpane.nro"
    nro = path.read_bytes()
    if nro[0x10:0x14] != b"NRO0":
        raise SystemExit(f"{path}: not an NRO")
    a = struct.unpack_from("<I", nro, 0x18)[0]
    if nro[a:a + 4] != b"ASET":
        raise SystemExit(f"{path}: no asset section")
    icon_off, icon_size, nacp_off, nacp_size, romfs_off, romfs_size = struct.unpack_from("<6Q", nro, a + 8)
    icon = nro[a + icon_off:a + icon_off + icon_size]
    nacp = nro[a + nacp_off:a + nacp_off + nacp_size]
    files = romfs_files(nro[a + romfs_off:a + romfs_off + romfs_size])
    ok = True

    print(f"{path.name}: {len(nro):,} bytes, sha256 {hashlib.sha256(nro).hexdigest()}")
    title = nacp[0:0x200].split(b"\0")[0].decode()
    author = nacp[0x200:0x300].split(b"\0")[0].decode()
    version = nacp[0x3060:0x3070].split(b"\0")[0].decode()
    makefile = (FORK / "Makefile").read_text(encoding="utf-8")
    m = re.search(r"^APP_VERSION\s*:=\s*(\S+)", makefile, re.M)
    want_version = m.group(1) if m else None
    m = re.search(r"^APP_AUTHOR\s*:=\s*(.+?)\s*$", makefile, re.M)
    want_author = m.group(1) if m else None
    print(f"NACP: title {title!r}, author {author!r}, version {version!r} (fork Makefile: {want_version!r}, "
          f"{want_author!r})")
    ok &= version == want_version and author == want_author
    same_icon = icon == (FORK / "Clearpane.jpg").read_bytes()
    print(f"icon: {icon_size:,} bytes, same as the fork's Clearpane.jpg: {same_icon}")
    ok &= same_icon

    print(f"RomFS: {len(files)} files; folders: {', '.join(sorted({p.rsplit('/', 1)[0] for p in files if '/' in p}))}")
    for p, data in sorted(files.items()):
        if p.endswith(".nsp"):
            tags = sorted({m.group(1).decode() for m in re.finditer(rb"THEME_SYMODULE:(\d+)", data)})
            guard = sorted({m.group(1).decode() for m in re.finditer(rb"CLEARPANE_GUARD:(\d+)", data)})
            print(f"  {p}: {len(data):,} bytes, version tag {', '.join(tags) or 'none'}, "
                  f"boot guard {', '.join(guard) or 'NONE'}")
            ok &= bool(tags) and bool(guard)
            built = ROOT / "build" / "installer" / "ThemeSysmodule.nsp"
            if p == "sysmodule/ThemeSysmodule.nsp" and built.exists():
                same = built.read_bytes() == data
                print(f"  same as build/installer/ThemeSysmodule.nsp (`make deploy-guard`): {same}")
                ok &= same

    set_dir = FORK / "romfs" / "clearpane"
    want = {q.relative_to(FORK / "romfs").as_posix(): q for q in set_dir.rglob("*") if q.is_file()}
    bad = sorted(k for k, q in want.items() if files.get(k) != q.read_bytes())
    extra = sorted(k for k in files if k.startswith("clearpane/") and k not in want)
    print(f"patch set and parts: {len(want)} files in the fork, {len(want) - len(bad)} identical inside the NRO; "
          f"different or missing: {bad[:5]}; only in the NRO: {extra[:5]}")
    ok &= not bad and not extra
    parts = sorted(k for k in files if k.startswith("clearpane/parts/"))
    previews = sorted(k for k in files if k.startswith("preview/"))
    print(f"parts: {len(parts)} files; upstream's part previews left in the NRO: {previews or 'none'}")
    ok &= bool(parts) and not previews
    print("OK" if ok else "MISMATCH (see above)")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
