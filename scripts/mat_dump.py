"""Print materials of a BFLYT inside an .szs: colours, texture names (with wrap), texture SRT.

Layout per BFLYT >= 8 (SwitchThemesCommon BflytMaterial.cs): name[28], flags u32, u32,
black colour RGBA, white colour RGBA, texture refs (u16 index, u8 wrapS, u8 wrapT) x (flags & 3),
texture SRT (5 floats) x ((flags >> 2) & 3). Colours print as #RRGGBBAA.

Usage: python -I scripts/mat_dump.py <file.szs> <blyt/Layout.bflyt> [material ...]
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from anim_patch import sarc_ranges  # noqa: E402
from bflan_dump import yaz0  # noqa: E402


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    d = yaz0(Path(sys.argv[1]).read_bytes())
    a, b = sarc_ranges(d)[sys.argv[2]]
    f = d[a:b]
    want = set(sys.argv[3:])
    version = struct.unpack_from("<I", f, 8)[0]
    off = struct.unpack_from("<H", f, 6)[0]
    textures = []
    for _ in range(struct.unpack_from("<H", f, 0x10)[0]):
        magic, size = f[off:off + 4], struct.unpack_from("<I", f, off + 4)[0]
        if magic == b"txl1":
            n = struct.unpack_from("<H", f, off + 8)[0]
            base = off + 12
            for i in range(n):
                o = base + struct.unpack_from("<I", f, base + 4 * i)[0]
                textures.append(f[o:f.index(b"\0", o)].decode())
        if magic == b"mat1":
            n = struct.unpack_from("<H", f, off + 8)[0]
            for mo in struct.unpack_from(f"<{n}I", f, off + 12):
                m = off + mo
                name = f[m:m + 28].split(b"\0")[0].decode()
                if want and name not in want:
                    continue
                if version >= 0x08000000:
                    flags = struct.unpack_from("<I", f, m + 28)[0]
                    black, white, p = f[m + 36:m + 40], f[m + 40:m + 44], m + 44
                else:
                    black, white, flags, p = f[m + 28:m + 32], f[m + 32:m + 36], struct.unpack_from("<I", f, m + 36)[0], m + 40
                maps = []
                for _ in range(flags & 3):
                    idx, ws, wt = struct.unpack_from("<HBB", f, p)
                    maps.append(f"{textures[idx] if idx < len(textures) else idx}(wrap {ws},{wt})")
                    p += 4
                srts = []
                for _ in range((flags >> 2) & 3):
                    srts.append(tuple(round(v, 3) for v in struct.unpack_from("<5f", f, p)))
                    p += 20
                print(f"{name:18} black #{black.hex().upper()} white #{white.hex().upper()} flags 0x{flags:08x} "
                      f"textures {maps} srt {srts}")
        off += size


if __name__ == "__main__":
    main()
