"""Read a Switch NSO (an ExeFS module such as main): header, build ID and its text / ro / data segments, LZ4-decompressed
into a memory image (each segment at its memory offset).
Usage: python -I scripts/nso.py <main> [<out image.bin>]"""
import struct
import sys
from pathlib import Path


def lz4_block(src: bytes, size: int) -> bytes:
    """Decode one raw LZ4 block (no frame) of known decompressed size."""
    dst = bytearray()
    i, n = 0, len(src)
    while i < n:
        token = src[i]; i += 1
        lit = token >> 4
        if lit == 15:
            while True:
                b = src[i]; i += 1; lit += b
                if b != 255:
                    break
        dst += src[i:i + lit]; i += lit
        if i >= n:
            break
        off = src[i] | (src[i + 1] << 8); i += 2
        ml = token & 15
        if ml == 15:
            while True:
                b = src[i]; i += 1; ml += b
                if b != 255:
                    break
        ml += 4
        start = len(dst) - off
        if off >= ml:
            dst += dst[start:start + ml]
        else:
            for k in range(ml):
                dst.append(dst[start + k])
    if len(dst) != size:
        raise SystemExit(f"lz4: got {len(dst)} bytes, expected {size}")
    return bytes(dst)


def load(path: Path, want: tuple[str, ...] = ("text", "ro", "data")):
    """(flags, build id hex (32 bytes), [(name, memory offset, size, extra, decompressed bytes)]); a segment not in
    `want` keeps its header values with no bytes (decompressing is the slow part)"""
    d = Path(path).read_bytes()
    if d[:4] != b"NSO0":
        raise SystemExit(f"{path}: not an NSO (magic {d[:4]!r})")
    flags = struct.unpack_from("<I", d, 0x0C)[0]
    csizes = struct.unpack_from("<3I", d, 0x60)
    segs = []
    for k, name in enumerate(("text", "ro", "data")):
        foff, moff, size, extra = struct.unpack_from("<4I", d, 0x10 + 0x10 * k)
        if name not in want:
            segs.append((name, moff, size, extra, b""))
            continue
        raw = d[foff:foff + csizes[k]]
        seg = lz4_block(raw, size) if flags & (1 << k) else raw[:size]
        segs.append((name, moff, size, extra, seg))
    return flags, d[0x40:0x60].hex().upper(), segs


def image(path: Path) -> bytes:
    _, _, segs = load(path)
    end = max(m + s for _, m, s, _, _ in segs)
    img = bytearray(end)
    for _, moff, size, _, seg in segs:
        img[moff:moff + size] = seg
    return bytes(img)


if __name__ == "__main__":
    flags, bid, segs = load(Path(sys.argv[1]))
    print("flags", hex(flags), "build id", bid)
    for name, moff, size, extra, _ in segs:
        print(f"  {name}: memory 0x{moff:X} size 0x{size:X} (extra 0x{extra:X})")
    if len(sys.argv) > 2:
        img = image(Path(sys.argv[1]))
        Path(sys.argv[2]).write_bytes(img)
        print("image", len(img), "bytes ->", sys.argv[2])
