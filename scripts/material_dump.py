"""Print every material of some layouts in an .szs: name, black and white colour (#RRGGBBAA, as PaneDump shows them).

Same-named materials are listed one by one. A part instance that overrides a child with its own pane copy (prt1) draws
that copy with a material of the parent layout, often one of several copies with the part's material name
(HudBatteryNum: three P_GTNum_00, one per digit), so a check of a pane's material misses them; a material patch by
name reaches every copy.

Usage: python -I scripts/material_dump.py <file.szs> <blyt/A.bflyt> [<blyt/B.bflyt> ...]
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bflan_dump as bd  # noqa: E402


def materials(d: bytes) -> list[tuple[str, str, str]]:
    """(name, black, white) of each material in a BFLYT, colours '#RRGGBBAA'."""
    out = []
    pos = struct.unpack_from("<H", d, 6)[0]
    for _ in range(struct.unpack_from("<H", d, 0x10)[0]):
        magic, size = d[pos:pos + 4], struct.unpack_from("<I", d, pos + 4)[0]
        if magic == b"mat1":
            n = struct.unpack_from("<H", d, pos + 8)[0]
            for mo in struct.unpack_from(f"<{n}I", d, pos + 12):
                m = pos + mo  # name[28], flags, u32, black RGBA, white RGBA
                out.append((d[m:m + 28].split(b"\0")[0].decode(), "#" + d[m + 36:m + 40].hex().upper(),
                            "#" + d[m + 40:m + 44].hex().upper()))
        pos += size
    return out


def main() -> None:
    files = bd.sarc(bd.yaz0(Path(sys.argv[1]).read_bytes()))
    for lyt in sys.argv[2:]:
        print("==", lyt)
        for name, black, white in materials(files[lyt]):
            print(f"  {name}: black={black} white={white}")


if __name__ == "__main__":
    main()
