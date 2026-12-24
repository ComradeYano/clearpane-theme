"""Print materials of a BFLYT inside an .szs: colours, texture names (with wrap), texture SRT.

Layout per BFLYT >= 8 (SwitchThemesCommon BflytMaterial.cs): name[28], flags u32, u32,
black colour RGBA, white colour RGBA, texture refs (u16 index, u8 wrapS, u8 wrapT) x (flags & 3),
texture SRT (5 floats) x ((flags >> 2) & 3). Colours print as #RRGGBBAA.

--blend adds the blend modes (nn::ui2d order after the SRTs, as Switch Toolbox reads it: tex coord gens 0x10 bytes x
((flags >> 4) & 3), TEV stages 4 x ((flags >> 6) & 7), alpha compare 8 bytes if bit 9, blend 4 if bit 10 (op, src,
dst, logic), a separate alpha blend 4 if bit 12). Factors: 0, 1, dstC, 1-dstC, srcA, 1-srcA, dstA, 1-dstA, srcC,
1-srcC. A text pane with "blend add(0, 1) alpha add(1, 0)" writes only alpha; a later picture with "blend add(dstA,
1-dstA)" (usually P_Color) paints its colour through it: that picture's colour is the one on screen (the HOME title,
2026-11-15).

Usage: python -I scripts/mat_dump.py <file.szs> <blyt/Layout.bflyt> [--blend] [material ...]
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from anim_patch import sarc_ranges  # noqa: E402
from bflan_dump import yaz0  # noqa: E402


OPS = ["off", "add", "sub", "rsub", "min", "max"]
FACTORS = ["0", "1", "dstC", "1-dstC", "srcA", "1-srcA", "dstA", "1-dstA", "srcC", "1-srcC"]


def _blend(b: bytes) -> str:
    op, src, dst, logic = b
    name = lambda t, v: t[v] if v < len(t) else str(v)  # noqa: E731
    return f"{name(OPS, op)}({name(FACTORS, src)}, {name(FACTORS, dst)})" + (f" logic {logic}" if logic else "")


def blend_text(f: bytes, flags: int, p: int) -> str:
    """The blend modes of a v8+ material, p just after its texture SRTs."""
    p += 0x10 * ((flags >> 4) & 3) + 4 * ((flags >> 6) & 7)
    out = []
    if flags >> 9 & 1:
        out.append(f"alphacmp {f[p]} {struct.unpack_from('<f', f, p + 4)[0]:.3f}")
        p += 8
    if flags >> 10 & 1:
        out.append("blend " + _blend(f[p:p + 4]))
        p += 4
    if flags >> 12 & 1:
        out.append("alpha " + _blend(f[p:p + 4]))
    return " ".join(out) or "blend default"


def main() -> None:
    args = sys.argv[1:]
    blend = "--blend" in args
    args = [x for x in args if x != "--blend"]
    if len(args) < 2:
        raise SystemExit(__doc__)
    d = yaz0(Path(args[0]).read_bytes())
    a, b = sarc_ranges(d)[args[1]]
    f = d[a:b]
    want = set(args[2:])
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
                extra = f" {blend_text(f, flags, p)}" if blend and version >= 0x08000000 else ""
                print(f"{name:18} black #{black.hex().upper()} white #{white.hex().upper()} flags 0x{flags:08x} "
                      f"textures {maps} srt {srts}{extra}")
        off += size


if __name__ == "__main__":
    main()
