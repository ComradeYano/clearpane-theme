"""Decode textures from an .szs's timg/__Combined.bntx to PNGs (mip 0; block-linear Tegra layout).
Formats: R8, R8G8, R8G8B8A8, BC1, BC3, BC4, BC5. Single-channel and two-channel textures are written as grey
(R) / grey+alpha (RG -> L, A), so their shape shows.
Usage: python -I scripts/bntx_dump.py <szs> <out dir> [name substring ...]"""
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from anim_patch import sarc_ranges  # noqa: E402
from bflan_dump import yaz0  # noqa: E402

FORMATS = {0x02: ("R8", 1, 1), 0x09: ("RG8", 1, 2), 0x0B: ("RGBA8", 1, 4), 0x1A: ("BC1", 4, 8), 0x1C: ("BC3", 4, 16),
           0x1D: ("BC4", 4, 8), 0x1E: ("BC5", 4, 16)}


def deswizzle(data: bytes, w: int, h: int, bpp: int, bh_log2: int) -> bytes:
    """Block-linear (GOB 64x8 bytes, blockHeight GOBs tall) -> linear rows of w elements of bpp bytes."""
    bh = 1 << bh_log2
    gobs_w = -(-w * bpp // 64)
    out = bytearray(w * h * bpp)
    for y in range(h):
        for x in range(w):
            xb = x * bpp
            gob = ((y // (8 * bh)) * 512 * bh * gobs_w + (xb // 64) * 512 * bh + (y % (8 * bh) // 8) * 512)
            a = gob + ((xb % 64) // 32) * 256 + ((y % 8) // 2) * 64 + ((xb % 32) // 16) * 32 + (y % 2) * 16 + (xb % 16)
            if a + bpp <= len(data):
                out[(y * w + x) * bpp:(y * w + x + 1) * bpp] = data[a:a + bpp]
    return bytes(out)


def bc1_colors(c0: int, c1: int, alpha_mode: bool):
    def rgb(c):
        return ((c >> 11) & 31) * 255 // 31, ((c >> 5) & 63) * 255 // 63, (c & 31) * 255 // 31
    a, b = np.array(rgb(c0)), np.array(rgb(c1))
    if c0 > c1 or not alpha_mode:
        return [np.append(a, 255), np.append(b, 255), np.append((2 * a + b) // 3, 255), np.append((a + 2 * b) // 3, 255)]
    return [np.append(a, 255), np.append(b, 255), np.append((a + b) // 2, 255), np.array([0, 0, 0, 0])]


def bc_alpha(block: bytes) -> np.ndarray:
    a0, a1 = block[0], block[1]
    if a0 > a1:
        pal = [a0, a1] + [((6 - i) * a0 + (1 + i) * a1) // 7 for i in range(6)]
    else:
        pal = [a0, a1] + [((4 - i) * a0 + (1 + i) * a1) // 5 for i in range(4)] + [0, 255]
    bits = int.from_bytes(block[2:8], "little")
    return np.array([pal[(bits >> (3 * i)) & 7] for i in range(16)], dtype=np.uint8).reshape(4, 4)


def decode(fmt: str, data: bytes, w: int, h: int) -> np.ndarray:
    if fmt in ("R8", "RG8", "RGBA8"):
        n = {"R8": 1, "RG8": 2, "RGBA8": 4}[fmt]
        return np.frombuffer(data, np.uint8)[:w * h * n].reshape(h, w, n)
    bw, bhh = -(-w // 4), -(-h // 4)
    size = 8 if fmt in ("BC1", "BC4") else 16
    chans = {"BC1": 4, "BC3": 4, "BC4": 1, "BC5": 2}[fmt]
    img = np.zeros((bhh * 4, bw * 4, chans), np.uint8)
    for by in range(bhh):
        for bx in range(bw):
            blk = data[(by * bw + bx) * size:(by * bw + bx + 1) * size]
            if fmt == "BC4":
                img[by * 4:by * 4 + 4, bx * 4:bx * 4 + 4, 0] = bc_alpha(blk)
            elif fmt == "BC5":
                img[by * 4:by * 4 + 4, bx * 4:bx * 4 + 4, 0] = bc_alpha(blk[:8])
                img[by * 4:by * 4 + 4, bx * 4:bx * 4 + 4, 1] = bc_alpha(blk[8:])
            else:
                cb = blk if fmt == "BC1" else blk[8:]
                c0, c1, bits = struct.unpack("<HHI", cb)
                pal = bc1_colors(c0, c1, fmt == "BC1")
                for i in range(16):
                    img[by * 4 + i // 4, bx * 4 + i % 4] = pal[(bits >> (2 * i)) & 3]
                if fmt == "BC3":
                    img[by * 4:by * 4 + 4, bx * 4:bx * 4 + 4, 3] = bc_alpha(blk[:8])
    return img[:h, :w]


def textures(szs: Path, want: list[str] | None = None):
    """Yield (name, info line, decoded image or None) for the textures of an .szs's bntx (names containing any of
    `want`, or all). Images are (h, w, channels) uint8; None for formats this module doesn't decode."""
    d = yaz0(Path(szs).read_bytes())
    a, b = sarc_ranges(d)["timg/__Combined.bntx"]
    f = d[a:b]
    nx = f.index(b"NX  ")
    count = struct.unpack_from("<I", f, nx + 4)[0]
    arr = struct.unpack_from("<Q", f, nx + 8)[0]
    for i in range(count):
        p = struct.unpack_from("<Q", f, arr + 8 * i)[0]
        assert f[p:p + 4] == b"BRTI", f[p:p + 4]
        tile = struct.unpack_from("<H", f, p + 0x12)[0]
        mips = struct.unpack_from("<H", f, p + 0x16)[0]
        fmtc = struct.unpack_from("<I", f, p + 0x1C)[0]
        w, h = struct.unpack_from("<ii", f, p + 0x24)
        bhl = struct.unpack_from("<i", f, p + 0x34)[0]
        size = struct.unpack_from("<i", f, p + 0x50)[0]
        name_p, _, ptrs = struct.unpack_from("<QQQ", f, p + 0x60)
        nlen = struct.unpack_from("<H", f, name_p)[0]
        name = f[name_p + 2:name_p + 2 + nlen].decode()
        if want and not any(s in name for s in want):
            continue
        kind = FORMATS.get(fmtc >> 8)
        info = f"{name}: {w}x{h} format {fmtc:#06x} ({kind[0] if kind else '?'}) tile {tile} mips {mips} bhlog2 {bhl}"
        if not kind:
            yield name, info, None
            continue
        base = struct.unpack_from("<Q", f, ptrs)[0]
        name_, blk, bpp = kind
        ew, eh = -(-w // blk), -(-h // blk)
        lin = deswizzle(f[base:base + size], ew, eh, bpp, bhl) if tile == 0 else f[base:base + ew * eh * bpp]
        yield name, info, decode(name_, lin, w, h)


def main() -> None:
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    for name, info, img in textures(Path(sys.argv[1]), sys.argv[3:]):
        if img is None:
            print(info, "(skipped)")
            continue
        if img.shape[2] == 1:
            pil = Image.fromarray(img[:, :, 0], "L")
        elif img.shape[2] == 2:
            pil = Image.fromarray(img, "LA")
        else:
            pil = Image.fromarray(img, "RGBA")
        safe = name.replace("^", "_")
        pil.save(out / f"{safe}.png")
        # alpha/coverage summary for shape checks
        ch = img[:, :, -1] if img.shape[2] in (2, 4) else img[:, :, 0]
        ys, xs = np.nonzero(ch > 127)
        bbox = f"bbox(>127) x {xs.min()}-{xs.max()} y {ys.min()}-{ys.max()}" if len(xs) else "empty"
        print(info, bbox)


if __name__ == "__main__":
    main()
