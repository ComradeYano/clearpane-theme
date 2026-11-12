"""Print the user data (usd1) of every pane in some layouts of an .szs.

The HOME Menu reads these to colour panes at runtime: C_W / C_B pick the white / black
material colour from the system theme's palette (100 = keep the material's own colour);
S_Border* and S_DropShadow* drive the ring outline and glow drawn around a pane.

Usage: python -I scripts/usd_dump.py <file.szs> <blyt/A.bflyt> [<blyt/B.bflyt> ...]
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bflan_dump as bd  # noqa: E402


def usd(d: bytes) -> list[tuple[str, dict]]:
    out = []
    pos = struct.unpack_from("<H", d, 6)[0]
    last = None
    for _ in range(struct.unpack_from("<H", d, 0x10)[0]):
        magic, size = d[pos:pos + 4], struct.unpack_from("<I", d, pos + 4)[0]
        if magic in (b"pan1", b"pic1", b"txt1", b"wnd1", b"prt1", b"bnd1"):
            last = d[pos + 12:pos + 36].split(b"\0")[0].decode()
        if magic == b"usd1":
            props = {}
            for i in range(struct.unpack_from("<H", d, pos + 8)[0]):
                e = pos + 12 + i * 12
                name_off, data_off, count, typ = struct.unpack_from("<IIHB", d, e)
                name = d[e + name_off:d.index(b"\0", e + name_off)].decode()
                if typ == 1:
                    props[name] = list(struct.unpack_from(f"<{count}i", d, e + data_off))
                elif typ == 2:
                    props[name] = [round(v, 3) for v in struct.unpack_from(f"<{count}f", d, e + data_off)]
                else:
                    props[name] = f"type {typ}"
            out.append((last, props))
        pos += size
    return out


def main() -> None:
    files = bd.sarc(bd.yaz0(Path(sys.argv[1]).read_bytes()))
    for lyt in sys.argv[2:]:
        print("==", lyt)
        for pane, props in usd(files[lyt]):
            print(f"  {pane}: " + "; ".join(f"{k}={v}" for k, v in props.items()))


if __name__ == "__main__":
    main()
