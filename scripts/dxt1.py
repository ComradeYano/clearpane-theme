"""DXT1 (BC1) encode/decode for theme backgrounds and icons, in NumPy.

Pillow's DXT1 codec shifts dark images by several levels (on the Midnight wallpaper about
-3 in red), which shows up as banding in the glows. `encode` (the plain fit; the icons use
it for their colour) rounds endpoints to the nearest 5:6:5 value, fits them along each
block's principal axis and refines them once by least squares.

On near-flat blocks the plain fit still collapses to a single 5:6:5 colour, up to ~4 levels
off and tinted green or purple, which the console showed as steps in the gradients.
`encode_background` (the wallpapers) fixes that: per block it picks endpoints around the
block colour that can average to it exactly, then dithers the pixels between them with a
4x4 Bayer pattern. Blocks with real detail (text, glass edges) keep the plain fit.

Decoding follows the BC1 spec (bit-replicated 5:6:5, palette at 1/3 and 2/3), which is what
the console's GPU does: console screenshots match it within about 1 level.

Usage:
  python -I scripts/dxt1.py background <in.png> <out.dds>   wallpapers (`make wallpapers`)
  python -I scripts/dxt1.py encode <in.png> <out.dds>       plain fit only
  python -I scripts/dxt1.py decode <in.dds> <out.png>
"""
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

SCALE = np.array([31.0, 63.0, 31.0])


def _expand(q: np.ndarray) -> np.ndarray:
    """5:6:5 integer channels -> 0..255 floats, bit-replicated like the hardware."""
    r, g, b = q[..., 0], q[..., 1], q[..., 2]
    return np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)], -1).astype(np.float64)


def _quant(c: np.ndarray) -> np.ndarray:
    return np.clip(np.rint(c * SCALE / 255.0), 0, SCALE).astype(np.int64)


def _pack(q: np.ndarray) -> np.ndarray:
    return (q[..., 0] << 11) | (q[..., 1] << 5) | q[..., 2]


def _palette(q0: np.ndarray, q1: np.ndarray) -> np.ndarray:
    c0, c1 = _expand(q0), _expand(q1)
    return np.stack([c0, c1, (2 * c0 + c1) / 3, (c0 + 2 * c1) / 3], 1)  # (N, 4, 3)


def _nearest(blocks: np.ndarray, pal: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    d = ((blocks[:, :, None, :] - pal[:, None, :, :]) ** 2).sum(-1)  # (N, 16, 4)
    idx = d.argmin(-1)
    return idx, np.take_along_axis(d, idx[..., None], -1)[..., 0].sum(-1)


def _blocks(img: np.ndarray) -> np.ndarray:
    """(H, W, 3) image -> (N, 16, 3) floats: 4x4 blocks in raster order, pixels in raster order."""
    h, w, _ = img.shape
    return img.astype(np.float64).reshape(h // 4, 4, w // 4, 4, 3).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 3)


def encode(rgb: np.ndarray) -> bytes:
    h, w, _ = rgb.shape
    assert h % 4 == 0 and w % 4 == 0, "size must be a multiple of 4"
    blocks = _blocks(rgb)

    # principal axis per block (power iteration on the covariance)
    mean = blocks.mean(1, keepdims=True)
    cen = blocks - mean
    cov = np.einsum("nki,nkj->nij", cen, cen)
    axis = np.ones((len(blocks), 3))
    for _ in range(8):
        axis = np.einsum("nij,nj->ni", cov, axis)
        axis /= np.linalg.norm(axis, axis=1, keepdims=True) + 1e-12
    t = np.einsum("nki,ni->nk", cen, axis)
    e0 = mean[:, 0] + axis * t.max(1, keepdims=True)
    e1 = mean[:, 0] + axis * t.min(1, keepdims=True)

    q0, q1 = _quant(e0), _quant(e1)
    idx, err = _nearest(blocks, _palette(q0, q1))

    # one least-squares refinement of the endpoints given the chosen weights
    wts = np.array([1.0, 0.0, 2 / 3, 1 / 3])[idx]  # weight of endpoint 0 per pixel
    a, b = wts, 1 - wts
    aa, bb, ab = (a * a).sum(1), (b * b).sum(1), (a * b).sum(1)
    ax, bx = np.einsum("nk,nkc->nc", a, blocks), np.einsum("nk,nkc->nc", b, blocks)
    det = aa * bb - ab * ab
    ok = np.abs(det) > 1e-9
    safe = np.where(ok, det, 1.0)[:, None]
    r0 = np.where(ok[:, None], (ax * bb[:, None] - bx * ab[:, None]) / safe, e0)
    r1 = np.where(ok[:, None], (bx * aa[:, None] - ax * ab[:, None]) / safe, e1)
    rq0, rq1 = _quant(np.clip(r0, 0, 255)), _quant(np.clip(r1, 0, 255))
    ridx, rerr = _nearest(blocks, _palette(rq0, rq1))
    better = rerr < err
    q0 = np.where(better[:, None], rq0, q0)
    q1 = np.where(better[:, None], rq1, q1)
    idx = np.where(better[:, None], ridx, idx)

    # 4-colour mode needs color0 > color1; swap (and remap indices) where needed
    p0, p1 = _pack(q0), _pack(q1)
    swap = p0 < p1
    p0, p1 = np.where(swap, p1, p0), np.where(swap, p0, p1)
    idx = np.where(swap[:, None], np.array([1, 0, 3, 2])[idx], idx)
    same = p0 == p1  # 3-colour mode: indices 0 and 1 are both the colour, 2 is the midpoint
    idx = np.where(same[:, None], 0, idx)

    bits = (idx.astype(np.uint32) << (2 * np.arange(16, dtype=np.uint32))).sum(1).astype(np.uint32)
    out = np.empty(len(blocks), dtype=[("c0", "<u2"), ("c1", "<u2"), ("i", "<u4")])
    out["c0"], out["c1"], out["i"] = p0, p1, bits
    return _dds_header(w, h, len(blocks) * 8) + out.tobytes()


# Wallpapers: dithered fit for smooth blocks (encode_background)
BITS = (5, 6, 5)
BAYER = (np.array([0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5]) + 0.5) / 16  # per-pixel thresholds
STEP_TO_INDEX = np.array([0, 2, 3, 1])  # palette step 0..3 from color0 toward color1 -> BC1 index
SPAN_COST = 0.03  # per level of endpoint spread: closer endpoints give finer dither
REACH = 2         # endpoints are searched within +-2 5:6:5 steps of the block mean
GUARD = 8.0       # levels: no pixel may end up further off than this, unless the plain fit is worse


def _expand_ch(q: np.ndarray, bits: int) -> np.ndarray:
    """One 5- or 6-bit channel -> 0..255 floats, bit-replicated like _expand."""
    return ((q << (8 - bits)) | (q >> (2 * bits - 8))).astype(np.float64)


def _flat_fit(blk: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Endpoints a, b (N, 3 ints) and k (N,) so that a + k/48 * (b - a) is the block mean.

    16 pixels x 4 palette steps can average to any multiple of 1/48 of the way from a to b,
    and the weight is shared by all three channels (one index per pixel), so each channel
    picks its own endpoint pair for the best common k, with a small cost for spread."""
    v = blk.mean(1)
    n = len(v)
    rows = np.arange(n)
    m = 2 * REACH + 1
    cands = []
    for c, bits in enumerate(BITS):
        top = (1 << bits) - 1
        q = np.rint(v[:, c] * top / 255).astype(np.int64)
        cand = np.clip(q[:, None] + np.arange(-REACH, REACH + 1)[None, :], 0, top)
        a, b = np.repeat(cand, m, 1), np.tile(cand, (1, m))  # all m x m pairs
        cands.append((a, b, _expand_ch(a, bits), _expand_ch(b, bits)))
    best = np.full(n, np.inf)
    bk = np.zeros(n, np.int64)
    ba, bb = np.zeros((n, 3), np.int64), np.zeros((n, 3), np.int64)
    for k in range(49):
        w = k / 48
        cost = np.zeros(n)
        picks = []
        for c, (a, b, ea, eb) in enumerate(cands):
            err = np.abs(ea + w * (eb - ea) - v[:, c:c + 1]) + SPAN_COST * np.abs(eb - ea)
            j = err.argmin(1)
            cost += err[rows, j]
            picks.append(j)
        better = cost < best
        best = np.where(better, cost, best)
        bk = np.where(better, k, bk)
        for c, (a, b, _, _) in enumerate(cands):
            ba[:, c] = np.where(better, a[rows, picks[c]], ba[:, c])
            bb[:, c] = np.where(better, b[rows, picks[c]], bb[:, c])
    return ba, bb, bk


def _dither_fit(blk: np.ndarray) -> np.ndarray:
    """(N, 16, 3) blocks -> (N, 8) BC1 blocks: _flat_fit endpoints, pixels Bayer-dithered
    between them so each block averages to its colour and follows any gradient inside it."""
    a, b, k = _flat_fit(blk)
    ea = np.stack([_expand_ch(a[:, c], bits) for c, bits in enumerate(BITS)], 1)
    eb = np.stack([_expand_ch(b[:, c], bits) for c, bits in enumerate(BITS)], 1)
    span = eb - ea
    den = (span ** 2).sum(1)
    t = np.einsum("nc,npc->np", span, blk - ea[:, None, :]) / np.where(den > 0, den, 1)[:, None]
    t = t - t.mean(1, keepdims=True) + (k / 48)[:, None]  # position a -> b; block mean exactly k/48
    step = np.clip(np.floor(3 * t + BAYER[None, :]), 0, 3).astype(np.int64)
    pa, pb = _pack(a), _pack(b)
    swap = pa < pb  # 4-colour mode needs color0 > color1
    p0, p1 = np.where(swap, pb, pa), np.where(swap, pa, pb)
    idx = STEP_TO_INDEX[np.where(swap[:, None], 3 - step, step)]
    idx = np.where((p0 == p1)[:, None], 0, idx)  # one colour: index 0 everywhere
    bits = (idx.astype(np.uint32) << (2 * np.arange(16, dtype=np.uint32))).sum(1).astype(np.uint32)
    out = np.empty(len(blk), dtype=[("c0", "<u2"), ("c1", "<u2"), ("i", "<u4")])
    out["c0"], out["c1"], out["i"] = p0, p1, bits
    return np.frombuffer(out.tobytes(), np.uint8).reshape(-1, 8)


def encode_background(rgb: np.ndarray) -> bytes:
    """DXT1 for wallpapers. Per block the dithered fit replaces the plain fit where it scores
    better (3 x block-mean error + pixel RMS error) and leaves no pixel more than GUARD levels
    off (or no worse than the plain fit does). About 7 s for 1280x720."""
    h, w, _ = rgb.shape
    assert h % 4 == 0 and w % 4 == 0, "size must be a multiple of 4"
    blk = _blocks(rgb)
    plain = np.frombuffer(encode(rgb)[128:], np.uint8).reshape(-1, 8)
    dither = _dither_fit(blk)

    def score(data: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        dec = _blocks(decode_blocks(data.tobytes(), w, h))
        mean_err = np.abs(dec.mean(1) - blk.mean(1)).max(1)
        rms = np.sqrt(((dec - blk) ** 2).mean((1, 2)))
        return 3 * mean_err + rms, np.abs(dec - blk).max((1, 2))

    (s_d, worst_d), (s_p, worst_p) = score(dither), score(plain)
    use = (s_d < s_p) & (worst_d <= np.maximum(worst_p, GUARD))
    data = np.where(use[:, None], dither, plain)
    return _dds_header(w, h, data.size) + data.tobytes()


def _alpha_palette(a0: np.ndarray, a1: np.ndarray) -> np.ndarray:
    """BC3 alpha palette (..., 8): 8-value mode if a0 > a1, else 6 values plus exact 0 and 255."""
    eight = np.stack([a0, a1] + [((7 - i) * a0 + i * a1) / 7 for i in range(1, 7)], -1)
    six = np.stack([a0, a1] + [((5 - i) * a0 + i * a1) / 5 for i in range(1, 5)]
                   + [np.zeros_like(a0), np.full_like(a0, 255.0)], -1)
    return np.where((a0 > a1)[..., None], eight, six)


def _alpha_blocks(alpha: np.ndarray) -> np.ndarray:
    """BC3 alpha blocks (8 bytes each) for an (N, 16) alpha array.

    Per block, tries endpoints around the full range in 8-value mode and around the range of
    the values strictly between 0 and 255 in 6-value mode (which has exact 0 and 255, good
    for antialiased glyph edges), within +-2, and keeps the lowest squared error among the
    candidates whose worst pixel is no worse than plain max/min endpoints give."""
    a = alpha.astype(np.float64)
    hi, lo = a.max(1), a.min(1)
    inner = (a > 0) & (a < 255)
    ilo = np.where(inner, a, 255.0).min(1)
    ihi = np.where(inner, a, 0.0).max(1)
    none = ~inner.any(1)
    ilo, ihi = np.where(none, 0.0, ilo), np.where(none, 0.0, ihi)
    d = np.arange(-2, 3, dtype=np.float64)
    c8 = (np.clip(hi[:, None, None] + d[None, :, None], 0, 255), np.clip(lo[:, None, None] + d[None, None, :], 0, 255))
    c6 = (np.clip(ilo[:, None, None] + d[None, :, None], 0, 255), np.clip(ihi[:, None, None] + d[None, None, :], 0, 255))
    a0 = np.concatenate([np.broadcast_to(c8[0], (len(a), 5, 5)).reshape(len(a), -1),
                         np.broadcast_to(c6[0], (len(a), 5, 5)).reshape(len(a), -1)], 1)
    a1 = np.concatenate([np.broadcast_to(c8[1], (len(a), 5, 5)).reshape(len(a), -1),
                         np.broadcast_to(c6[1], (len(a), 5, 5)).reshape(len(a), -1)], 1)
    mode8 = np.arange(50) < 25
    # 8-value candidates need a0 > a1 and 6-value ones a0 <= a1, or the mode flips; drop the rest
    valid = np.where(mode8[None, :], a0 > a1, a0 <= a1)
    pal = _alpha_palette(a0, a1)                                     # (N, 50, 8)
    err = (a[:, None, :, None] - pal[:, :, None, :]) ** 2            # (N, 50, 16, 8)
    idx = err.argmin(-1)                                             # (N, 50, 16)
    picked = np.take_along_axis(err, idx[..., None], -1)[..., 0]     # (N, 50, 16) squared errors
    sse, worst = picked.sum(-1), picked.max(-1)
    base = 12                                                        # 8-value mode, d = (0, 0): max/min
    cap = np.where(valid[:, base], worst[:, base], np.inf)[:, None]
    sse = np.where(valid & (worst <= cap + 1e-9), sse, np.inf)
    best = sse.argmin(1)
    rows = np.arange(len(a))
    b0, b1, bidx = a0[rows, best], a1[rows, best], idx[rows, best].astype(np.uint64)
    bits = (bidx << (3 * np.arange(16, dtype=np.uint64))).sum(1)
    out = np.zeros((len(a), 8), dtype=np.uint8)
    out[:, 0], out[:, 1] = b0.astype(np.uint8), b1.astype(np.uint8)
    for k in range(6):
        out[:, 2 + k] = ((bits >> np.uint64(8 * k)) & np.uint64(0xFF)).astype(np.uint8)
    return out


def encode_dxt5(rgba: np.ndarray) -> bytes:
    """DXT5 (BC3): our DXT1 colour blocks plus 8-value alpha blocks."""
    h, w, _ = rgba.shape
    colour = np.frombuffer(encode(rgba[..., :3])[128:], dtype=np.uint8).reshape(-1, 8)
    alpha = rgba[..., 3].reshape(h // 4, 4, w // 4, 4).transpose(0, 2, 1, 3).reshape(-1, 16)
    blocks = np.concatenate([_alpha_blocks(alpha), colour], 1)
    hdr = bytearray(_dds_header(w, h, len(blocks) * 16))
    hdr[84:88] = b"DXT5"
    return bytes(hdr) + blocks.tobytes()


def decode_blocks(data: bytes, w: int, h: int) -> np.ndarray:
    blk = np.frombuffer(data, dtype=[("c0", "<u2"), ("c1", "<u2"), ("i", "<u4")], count=(w // 4) * (h // 4))
    p0, p1 = blk["c0"].astype(np.int64), blk["c1"].astype(np.int64)
    unpack = lambda p: np.stack([p >> 11, (p >> 5) & 63, p & 31], -1)
    c0, c1 = _expand(unpack(p0)), _expand(unpack(p1))
    four = (p0 > p1)[:, None]
    pal = np.stack([c0, c1,
                    np.where(four, (2 * c0 + c1) / 3, (c0 + c1) / 2),
                    np.where(four, (c0 + 2 * c1) / 3, 0)], 1)
    idx = (blk["i"][:, None] >> (2 * np.arange(16, dtype=np.uint32))) & 3
    px = np.take_along_axis(pal, idx[..., None].astype(np.int64).repeat(3, -1), 1)
    img = px.reshape(h // 4, w // 4, 4, 4, 3).transpose(0, 2, 1, 3, 4).reshape(h, w, 3)
    return np.clip(np.rint(img), 0, 255).astype(np.uint8)


def decode(dds: bytes) -> np.ndarray:
    assert dds[:4] == b"DDS " and dds[84:88] == b"DXT1", "not a DXT1 DDS"
    h, w = struct.unpack_from("<II", dds, 12)
    return decode_blocks(dds[128:], w, h)


def _dds_header(w: int, h: int, size: int) -> bytes:
    flags = 0x1 | 0x2 | 0x4 | 0x1000 | 0x80000  # caps, height, width, pixelformat, linearsize
    pf = struct.pack("<II4sIIIII", 32, 0x4, b"DXT1", 0, 0, 0, 0, 0)
    hdr = struct.pack("<4sIIIIIII", b"DDS ", 124, flags, h, w, size, 0, 1) + b"\0" * 44 + pf
    hdr += struct.pack("<IIIII", 0x1000, 0, 0, 0, 0)
    assert len(hdr) == 128
    return hdr


def main(argv: list[str]) -> None:
    encoders = {"background": encode_background, "encode": encode}
    if len(argv) != 3 or argv[0] not in (*encoders, "decode"):
        raise SystemExit(__doc__)
    src, dst = Path(argv[1]), Path(argv[2])
    if argv[0] == "decode":
        Image.fromarray(decode(src.read_bytes())).save(dst)
    else:
        dst.write_bytes(encoders[argv[0]](np.asarray(Image.open(src).convert("RGB"))))
    print(dst)


if __name__ == "__main__":
    main(sys.argv[1:])
