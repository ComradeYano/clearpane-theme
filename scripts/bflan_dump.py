"""Print the animated tracks of a .bflan inside an .szs: pane/material, tag, target and keyframes.

Usage: python -I scripts/bflan_dump.py <file.szs> <anim/Name.bflan>
Tags: FLPA pane SRT, FLVI visibility, FLVC vertex colour (targets 0-15 = TL/TR/BL/BR RGBA,
16 = pane alpha), FLMC material colour, FLTS texture SRT, FLTP texture pattern.
"""
import struct
import sys
from pathlib import Path

VC = ["TL.r", "TL.g", "TL.b", "TL.a", "TR.r", "TR.g", "TR.b", "TR.a",
      "BL.r", "BL.g", "BL.b", "BL.a", "BR.r", "BR.g", "BR.b", "BR.a", "alpha"]


def yaz0(src: bytes) -> bytes:
    if src[:4] != b"Yaz0":
        return src
    size = struct.unpack(">I", src[4:8])[0]
    dst = bytearray(size)
    s, d = 16, 0
    while d < size:
        code = src[s]; s += 1
        for _ in range(8):
            if d >= size:
                break
            if code & 0x80:
                dst[d] = src[s]; s += 1; d += 1
            else:
                b1, b2 = src[s], src[s + 1]; s += 2
                dist = ((b1 & 0xF) << 8 | b2) + 1
                n = b1 >> 4
                if n == 0:
                    n = src[s] + 0x12; s += 1
                else:
                    n += 2
                for _ in range(n):
                    dst[d] = dst[d - dist]; d += 1
            code <<= 1
    return bytes(dst)


def sarc(d: bytes) -> dict[str, bytes]:
    start = struct.unpack_from("<I", d, 0x0C)[0]
    count = struct.unpack_from("<H", d, 0x14 + 6)[0]
    nodes = 0x14 + 0x0C
    names = nodes + count * 0x10 + 8
    out = {}
    for i in range(count):
        _, attr, a, b = struct.unpack_from("<IIII", d, nodes + i * 0x10)
        off = names + (attr & 0xFFFF) * 4
        name = d[off:d.index(b"\0", off)].decode()
        out[name] = d[start + a:start + b]
    return out


def dump(b: bytes) -> None:
    assert b[:4] == b"FLAN"
    hsize = struct.unpack_from("<H", b, 6)[0]
    pos = hsize
    nsec = struct.unpack_from("<H", b, 0x10)[0]
    for _ in range(nsec):
        magic, size = b[pos:pos + 4], struct.unpack_from("<I", b, pos + 4)[0]
        if magic == b"pat1":
            name_off = struct.unpack_from("<I", b, pos + 0x0C)[0]
            print("pat1:", b[pos + name_off:b.index(b"\0", pos + name_off)].decode())
        if magic == b"pai1":
            frames, flags = struct.unpack_from("<HB", b, pos + 8)
            ntex, nent, ent_off = struct.unpack_from("<HHI", b, pos + 0x0C)
            print(f"pai1: {frames} frames, loop={bool(flags & 1)}")
            for e in range(nent):
                eo = pos + struct.unpack_from("<I", b, pos + ent_off + e * 4)[0]
                name = b[eo:eo + 28].split(b"\0")[0].decode()
                ntags, kind = b[eo + 28], b[eo + 29]
                for t in range(ntags):
                    to = eo + struct.unpack_from("<I", b, eo + 32 + t * 4)[0]
                    tag = b[to:to + 4].decode(errors="replace")
                    if to + 8 > len(b) or to + 8 + b[to + 4] * 4 > len(b):
                        print(f"  {'mat ' if kind else 'pane'} {name:16} tag {t}: unreadable (entry kind {kind})")
                        continue
                    ntrk = b[to + 4]
                    for k in range(ntrk):
                        ko = to + struct.unpack_from("<I", b, to + 8 + k * 4)[0]
                        if ko + 12 > len(b):  # tag layouts this dumper doesn't know (e.g. user data)
                            print(f"  {'mat ' if kind else 'pane'} {name:16} {tag} track {k}: unreadable (entry kind {kind})")
                            continue
                        idx, target, curve = b[ko], b[ko + 1], b[ko + 2]
                        nkeys = struct.unpack_from("<H", b, ko + 4)[0]
                        koff = struct.unpack_from("<I", b, ko + 8)[0]
                        keys = []
                        if ko + koff + nkeys * (12 if curve == 2 else 8) > len(b):
                            print(f"  {'mat ' if kind else 'pane'} {name:16} {tag} [{idx}] {target}: unreadable keys (curve {curve})")
                            continue
                        for j in range(nkeys):
                            if curve == 2:  # hermite: frame, value, slope
                                f, v, _ = struct.unpack_from("<fff", b, ko + koff + j * 12)
                            else:          # step: frame, u16 value
                                f, v = struct.unpack_from("<fH", b, ko + koff + j * 8)
                            keys.append(f"{f:g}:{v:g}")
                        tname = VC[target] if tag == "FLVC" and target < len(VC) else str(target)
                        print(f"  {'mat ' if kind else 'pane'} {name:16} {tag} [{idx}] {tname:6} {' '.join(keys)}")
        pos += size


def main() -> None:
    szs, anim = sys.argv[1], sys.argv[2]
    files = sarc(yaz0(Path(szs).read_bytes()))
    dump(files[anim])


if __name__ == "__main__":
    main()
