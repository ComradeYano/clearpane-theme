"""Build the Phase 6 system font: Inter (Medium or Semi Bold) with vertical metrics matched to the stock font.

The Switch sizes text from the font's ascender + descender: a text pane of font size S draws a line
S px tall, so the glyphs' size depends on how much of that line the font's em fills. Measured on the
console with the stock font (UD Shin Go R, 2026-11-09): capital letters are 0.52 x the font size
(Settings title 22 px at 42, row text 17 px at 33) and the baseline sits 0.738 of the line below its
top (title box top y 30, baseline y 61 at 42). Inter's own metrics (ascender 0.97 em + descender
0.24 em) would draw its capitals at 0.60 x the font size, about 15% bigger than stock, and every
layout here is tuned to the stock size. So hhea, OS/2 typo and OS/2 win ascender/descender are set to
  ascender - descender = capHeight / 0.52   and   ascender / (ascender - descender) = 0.738,
leaving the glyphs untouched (SIL Open Font License: modified copies are allowed; this one stays local).

Also checked, since the installer is strict (SwitchThemesNX Fonts/TTF.cpp, FontEntry.cpp): TrueType
outlines (sfnt 1.0, not CFF), a readable name ID 1, size under 1.9 MB (PLAN.md), and a length that's a
multiple of 4 (its converter drops trailing bytes). Prints which UI characters the font lacks.

--name adds Mac-platform (1, 0, 0) name records ID 1 and 4 in ASCII: the installer's font list reads only
a platform-1 family name (TTF.cpp GetFontName); Inter has only Windows UTF-16 names, which it shows as
"<couldn't read font name>". The font is then re-laid out (tables 4-byte aligned, sorted directory,
checksums and head.checkSumAdjustment recomputed).

--hhea-cap R sets only hhea so capitals come out at R x the font size there, leaving OS/2 typo/win at the
stock match (test for Ultrahand, 2026-11-09): stb_truetype (libultrahand) scales by hhea ascender -
descender, while Inter sets USE_TYPO_METRICS, which FreeType honours; if the Switch's engine does too, the
HOME Menu keeps its size and only Ultrahand's text grows. If HOME Menu text grows as well, it reads hhea:
reinstall the normal file.

Usage: python -I scripts/make_font.py [src.ttf] [dst.ttf] [--name "Inter SemiBold Clearpane"] [--hhea-cap 0.70]
"""
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CAP_RATIO = 0.52       # stock capital height / font size, measured on the console
BASELINE_RATIO = 0.738  # stock baseline position in the line box, measured on the console
MAX_SIZE = 1_900_000

# characters the HOME Menu screens show in English (seen on the console), beyond A-Z a-z 0-9
UI_CHARS = "®©™·•◆…’‘“”–—°×÷%&@#()[]/:;!?,.'\"-+=*_<>|~^$€£¥"


def tables(d: bytes) -> dict[str, tuple[int, int]]:
    n = struct.unpack_from(">H", d, 4)[0]
    out = {}
    for i in range(n):
        tag, _, off, length = struct.unpack_from(">4sIII", d, 12 + 16 * i)
        out[tag.decode("latin-1")] = (off, length)
    return out


def checksum(b: bytes) -> int:
    b = b + b"\0" * (-len(b) % 4)
    return sum(struct.unpack(f">{len(b) // 4}I", b)) & 0xFFFFFFFF


def name_id1(d: bytes, t: dict) -> tuple[str, str]:
    """(installer view, readable name) of name ID 1, like TTF.cpp GetFontName: platform 1 preferred."""
    off = t["name"][0]
    _, count, storage = struct.unpack_from(">HHH", d, off)
    fallback = None
    for i in range(count):
        plat, enc, lang, nid, length, soff = struct.unpack_from(">6H", d, off + 6 + 12 * i)
        if nid != 1:
            continue
        raw = d[off + storage + soff:off + storage + soff + length]
        if plat == 1:
            return raw.decode("latin-1"), raw.decode("latin-1")
        fallback = fallback or raw
    if fallback is None:
        return "", ""
    shown = "<couldn't read font name>" if b"\0" in fallback else fallback.decode("latin-1")
    return shown, fallback.decode("utf-16-be", errors="replace")


def cmap_chars(d: bytes, t: dict) -> set[int]:
    """Code points of the Windows Unicode BMP (3,1) format 4 subtable."""
    off = t["cmap"][0]
    n = struct.unpack_from(">H", d, off + 2)[0]
    for i in range(n):
        plat, enc, soff = struct.unpack_from(">HHI", d, off + 4 + 8 * i)
        st = off + soff
        if plat == 3 and enc == 1 and struct.unpack_from(">H", d, st)[0] == 4:
            segx2 = struct.unpack_from(">H", d, st + 6)[0]
            ends = struct.unpack_from(f">{segx2 // 2}H", d, st + 14)
            starts = struct.unpack_from(f">{segx2 // 2}H", d, st + 16 + segx2)
            out = set()
            for a, b in zip(starts, ends):
                if a != 0xFFFF:
                    out.update(range(a, b + 1))
            return out
    return set()


def add_mac_names(name: bytes, family: str) -> bytes:
    """name table (format 0) with Mac Roman records ID 1 (family) and 4 (full name) = `family`."""
    fmt, count, storage = struct.unpack_from(">HHH", name, 0)
    if fmt != 0:
        raise SystemExit(f"name table format {fmt}: only format 0 handled")
    recs, strings = [], bytearray()
    for i in range(count):
        plat, enc, lang, nid, length, off = struct.unpack_from(">6H", name, 6 + 12 * i)
        if plat == 1:
            continue  # replaced below
        raw = name[storage + off:storage + off + length]
        recs.append((plat, enc, lang, nid, raw))
    ascii_name = family.encode("ascii")
    recs += [(1, 0, 0, 1, ascii_name), (1, 0, 0, 4, ascii_name)]
    recs.sort(key=lambda r: r[:4])
    head = bytearray(struct.pack(">HHH", 0, len(recs), 6 + 12 * len(recs)))
    for plat, enc, lang, nid, raw in recs:
        head += struct.pack(">6H", plat, enc, lang, nid, len(raw), len(strings))
        strings += raw
    return bytes(head + strings)


def rebuild(d: bytes, replace: dict[str, bytes]) -> bytearray:
    """Re-lay out an sfnt with some tables replaced: sorted directory, 4-byte aligned data, checksums."""
    t = tables(d)
    data = {tag: replace.get(tag, d[off:off + length]) for tag, (off, length) in t.items()}
    n = len(data)
    sr = 2 ** (n.bit_length() - 1) * 16
    out = bytearray(struct.pack(">IHHHH", 0x00010000, n, sr, (sr // 16).bit_length() - 1, n * 16 - sr))
    pos = 12 + 16 * n
    body = bytearray()
    for tag in sorted(data):
        b = bytes(data[tag])
        if tag == "head":
            b = b[:8] + b"\0\0\0\0" + b[12:]  # checkSumAdjustment 0 while summing
        out += struct.pack(">4sIII", tag.encode("latin-1"), checksum(b), pos + len(body), len(b))
        body += b + b"\0" * (-len(b) % 4)
    out += body
    head = tables(bytes(out))["head"][0]
    struct.pack_into(">I", out, head + 8, (0xB1B0AFBA - checksum(bytes(out))) & 0xFFFFFFFF)
    return out


def main() -> None:
    args = sys.argv[1:]
    family = None
    if "--name" in args:
        i = args.index("--name")
        family = args[i + 1]
        del args[i:i + 2]
    hhea_cap = None
    if "--hhea-cap" in args:
        i = args.index("--hhea-cap")
        hhea_cap = float(args[i + 1])
        del args[i:i + 2]
    src = Path(args[0]).resolve() if len(args) > 0 else ROOT / "fonts/Inter-SemiBold.ttf"
    dst = Path(args[1]).resolve() if len(args) > 1 else ROOT / "build/font/Inter-SemiBold-Clearpane.ttf"
    d = bytearray(src.read_bytes())
    if struct.unpack_from(">I", d, 0)[0] != 0x00010000:
        raise SystemExit(f"{src.name}: not TrueType outlines (sfnt 1.0); the installer can't read it")
    t = tables(d)
    upm = struct.unpack_from(">H", d, t["head"][0] + 18)[0]
    h = t["hhea"][0]
    asc, desc, gap = struct.unpack_from(">hhh", d, h + 4)
    o = t["OS/2"][0]
    ver = struct.unpack_from(">H", d, o)[0]
    tasc, tdesc, tgap, wasc, wdesc = struct.unpack_from(">hhhHH", d, o + 68)
    cap = struct.unpack_from(">h", d, o + 88)[0] if ver >= 2 else round(0.7275 * upm)
    print(f"{src.name}: {len(d)} bytes, unitsPerEm {upm}, capHeight {cap} ({cap / upm:.4f} em)")
    print(f"  stock metrics: hhea {asc}/{desc}/{gap}  typo {tasc}/{tdesc}/{tgap}  win {wasc}/{wdesc}")
    print(f"  as shipped it would draw capitals at {cap / (asc - desc):.3f} x the font size (stock font: {CAP_RATIO})")

    total = round(cap / CAP_RATIO)
    new_asc = round(total * BASELINE_RATIO)
    new_desc = new_asc - total
    struct.pack_into(">hhh", d, h + 4, new_asc, new_desc, 0)
    struct.pack_into(">hhhHH", d, o + 68, new_asc, new_desc, 0, new_asc, -new_desc)
    print(f"  new metrics:   ascender {new_asc}, descender {new_desc}, line gap 0 (hhea, typo, win) -> "
          f"capitals {cap / total:.3f} x font size, baseline at {new_asc / total:.3f} of the line")
    if hhea_cap:
        h_total = round(cap / hhea_cap)
        h_asc = round(h_total * BASELINE_RATIO)
        struct.pack_into(">hhh", d, h + 4, h_asc, h_asc - h_total, 0)
        print(f"  hhea only:     ascender {h_asc}, descender {h_asc - h_total} -> capitals {cap / h_total:.3f} x font "
              f"size where hhea is used (stb_truetype); typo/win unchanged")

    # re-lay out (with a readable Mac family name if asked): checksums and head.checkSumAdjustment included
    replace = {}
    if family:
        replace["name"] = add_mac_names(bytes(d[t["name"][0]:t["name"][0] + t["name"][1]]), family)
    d = rebuild(bytes(d), replace)
    t = tables(bytes(d))

    shown, real = name_id1(bytes(d), t)
    if not shown:
        raise SystemExit("no name ID 1: the installer would reject the font")
    if len(d) >= MAX_SIZE or len(d) % 4:
        raise SystemExit(f"size {len(d)}: must be under {MAX_SIZE} and a multiple of 4")
    have = cmap_chars(bytes(d), t)
    missing = [c for c in UI_CHARS if ord(c) not in have]
    basic = [chr(c) for c in range(0x20, 0x7F) if c not in have]
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(bytes(d))
    print(f"  name ID 1 '{real}' (installer shows: {shown}); {len(have)} characters mapped")
    print(f"  missing UI characters: {''.join(missing) or 'none'}; missing ASCII: {''.join(basic) or 'none'}")
    print(f"-> {dst.relative_to(ROOT)}  {len(d)} bytes")


if __name__ == "__main__":
    main()
