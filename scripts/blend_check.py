"""Fail when a pane would draw a dark colour additively.

A material whose colour blend is additive (op add with destination factor 1, or op max) can only lighten what's
behind it, so a dark text or icon drawn with it shows nothing but its soft light edges. The overlay draws almost every
pop-up text that way in stock (white on its dark card); the light style's black texts on the white card came out as
"light text" on the console until prt_patch.py MaterialBlend gave them the ordinary blend (2026-11-22). Panes whose
blend adds no colour (source factor 0: the alpha-only masks under the HOME title and the reset panes) don't count.
Dark = the material's white point (the colour a text, or an icon on a white texture, draws) below luma 128. Hidden
panes count too: animations show them.

Usage: python -I scripts/blend_check.py <file.szs> [layout ...]
Prints one ok line, or a FAIL line per pane; exits 1 on any FAIL.
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bflan_dump import yaz0  # noqa: E402
from prt_patch import blend_name, sarc_files  # noqa: E402


def additive_panes(d: bytes, base: int, end: int):
    """Yield (pane, kind, material, white RRGGBBAA, blend bytes) for every pic1 / txt1 / wnd1 pane of the BFLYT at
    d[base:end] whose material blends additively and adds colour (source factor not 0)."""
    pos, mats = base + struct.unpack_from("<H", d, base + 6)[0], []
    for _ in range(struct.unpack_from("<H", d, base + 0x10)[0]):
        magic, size = d[pos:pos + 4], struct.unpack_from("<I", d, pos + 4)[0]
        if magic == b"mat1":
            n = struct.unpack_from("<H", d, pos + 8)[0]
            for mo in struct.unpack_from(f"<{n}I", d, pos + 12):
                m = pos + mo
                flags = struct.unpack_from("<I", d, m + 28)[0]
                p = m + 44 + 4 * (flags & 3) + 20 * ((flags >> 2) & 3) + 16 * ((flags >> 4) & 3) + 4 * ((flags >> 6) & 7)
                p += 8 if flags >> 9 & 1 else 0
                blend = d[p:p + 4] if flags >> 10 & 1 else None
                mats.append((d[m:m + 28].split(b"\0")[0].decode(), d[m + 40:m + 44].hex().upper(), blend))
        elif magic in (b"pic1", b"txt1", b"wnd1"):
            mi = None
            if magic == b"pic1":
                mi = struct.unpack_from("<H", d, pos + 0x64)[0]
            elif magic == b"txt1":
                mi = struct.unpack_from("<H", d, pos + 0x58)[0]
            else:  # window content: 4 vertex colours, then its material index
                c = pos + struct.unpack_from("<I", d, pos + 0x64)[0]
                if c + 18 <= pos + size:
                    mi = struct.unpack_from("<H", d, c + 16)[0]
            if mi is not None and mi < len(mats):
                name, white, blend = mats[mi]
                if blend and blend[1] != 0 and ((blend[0] == 1 and blend[2] == 1) or blend[0] == 5):
                    yield d[pos + 12:pos + 36].split(b"\0")[0].decode(), magic.decode(), name, white, blend
        pos += size
        if pos >= end:
            break


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    szs, only = Path(sys.argv[1]), set(sys.argv[2:])
    d = yaz0(szs.read_bytes())
    fails = additive = 0
    for fname, (base, end) in sorted(sarc_files(d).items()):
        layout = fname[5:-6]
        if not (fname.startswith("blyt/") and fname.endswith(".bflyt")) or (only and layout not in only):
            continue
        for pane, kind, mat, white, blend in additive_panes(d, base, end):
            additive += 1
            r, g, b = (int(white[i:i + 2], 16) for i in (0, 2, 4))
            if 0.2126 * r + 0.7152 * g + 0.0722 * b < 128:
                fails += 1
                print(f"  FAIL  {layout} {pane} ({kind[:3]}, material {mat}): #{white} drawn {blend_name(blend)}, "
                      f"which can only lighten: it shows as light edges")
    if not fails:
        print(f"  ok    {szs.name}: no dark text or icon drawn additively ({additive} additive panes, all light)")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
