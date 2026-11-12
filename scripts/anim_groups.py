"""Print a layout's groups and, for each of its animations, the pat1 group(s) and pai1 entries.

The menu binds an animation to the panes of the group(s) named in its pat1 section, so a track only
drives a pane that sits in that group. Used by the verify scripts to check retargeted animations
(src/themes/<part>/anims.json "Retarget").

Output lines:
  group <name>: <pane>,<pane>,...
  anim <file> groups=<g>,<g> entries=<name>:<kind>,...      (kind 0 pane, 1 material, 2 user data)

Usage: python -I scripts/anim_groups.py <file.szs> <Layout>
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bflan_dump import sarc, yaz0  # noqa: E402


def cstr(b: bytes) -> str:
    return b.split(b"\0")[0].decode()


def groups(f: bytes) -> list[tuple[str, list[str]]]:
    """grp1 sections of a BFLYT (>= v8: name[34], u16 count, pane names[24] each)."""
    out = []
    off = struct.unpack_from("<H", f, 6)[0]
    for _ in range(struct.unpack_from("<H", f, 0x10)[0]):
        magic, size = f[off:off + 4], struct.unpack_from("<I", f, off + 4)[0]
        if magic == b"grp1":
            n = struct.unpack_from("<H", f, off + 8 + 0x22)[0]
            base = off + 8 + 0x24
            out.append((cstr(f[off + 8:off + 8 + 0x22]), [cstr(f[base + 24 * i:base + 24 * (i + 1)]) for i in range(n)]))
        off += size
    return out


def anim(b: bytes) -> tuple[list[str], list[tuple[str, int]]]:
    hsize, nsec = struct.unpack_from("<H", b, 6)[0], struct.unpack_from("<H", b, 0x10)[0]
    pos, grps, ents = hsize, [], []
    for _ in range(nsec):
        magic, size = b[pos:pos + 4], struct.unpack_from("<I", b, pos + 4)[0]
        if magic == b"pat1":
            gnum, goff = struct.unpack_from("<H", b, pos + 10)[0], struct.unpack_from("<I", b, pos + 16)[0]
            grps = [cstr(b[pos + goff + i * 0x24:pos + goff + (i + 1) * 0x24]) for i in range(gnum)]
        if magic == b"pai1":
            n, eoff = struct.unpack_from("<H", b, pos + 0x0E)[0], struct.unpack_from("<I", b, pos + 0x10)[0]
            for i in range(n):
                o = pos + struct.unpack_from("<I", b, pos + eoff + 4 * i)[0]
                ents.append((cstr(b[o:o + 28]), b[o + 29]))
        pos += size
    return grps, ents


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    files = sarc(yaz0(Path(sys.argv[1]).read_bytes()))
    layout = sys.argv[2]
    for name, panes in groups(files[f"blyt/{layout}.bflyt"]):
        print(f"group {name}: {','.join(panes)}")
    for k in sorted(files):
        if k.startswith(f"anim/{layout}_") and k.endswith(".bflan"):
            g, e = anim(files[k])
            print(f"anim {k[5:-6]} groups={','.join(g)} entries={','.join(f'{n}:{t}' for n, t in e)}")


if __name__ == "__main__":
    main()
