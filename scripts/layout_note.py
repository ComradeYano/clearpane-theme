"""Add a note to a stock page that has no text of its own (Settings > Themes: the line under its two rows).

NxThemeTool and the app's layout engine only change panes a layout already has, and neither can set a text. So the note
goes in before the theme does: build_theme.py has this script write a copy of the stock archive with the note in it
(build/prep/<titleid>/, light build/light/prep/), and NxThemeTool applies the theme to that copy. The menu's program
doesn't know the pane; it draws the text stored in the layout, which Nintendo's own T_FontCash panes rely on too.

The built archives (build/out/apply) and the bundles carry the note, so the app's full install does. A .nxtheme, which is
what `make deploy PART=set` sends, and the app's parts-only install (other firmware) change the console's own archive,
and have no note.

src/themes/<part>/notes.json, "Notes", each:
  Layout          the page: a layout without fonts or materials
  Parent, Pane    the pane the note goes into (as its last child), and the new pane's name
  Like            "<layout>/<pane>" in the same archive: the stock note whose font, letter size, spacing, alignment
                  and material it copies
  Text            what it says, whatever the console's language
  Position, Size  the box: its top centre from the parent's centre (y up), and its width and height
  Color           the text's colour, by role. The palette is off, so Basic Light and Basic Dark don't tint it

Usage: python -I scripts/layout_note.py apply <stock.szs> <notes.json> <out.szs>
       python -I scripts/layout_note.py check <built.szs> <stock.szs> <notes.json>
         reads the note back from a built archive: the page is stock's apart from the note, the note's text, place and
         colour are what notes.json asks, and its font, letter size and alignment are those of the note it's like
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import style  # noqa: E402
from bflan_dump import yaz0  # noqa: E402
from prt_patch import sarc_files, yaz0_store  # noqa: E402

PANES = (b"pan1", b"pic1", b"txt1", b"wnd1", b"prt1", b"bnd1")
TEXT = 0xA8   # where a txt1's text starts when nothing else is stored with it
WHITE = 0x28  # a material's white point (name[28], flags, 4 bytes, black, white)


def sections(f: bytes) -> list[tuple[bytes, bytes]]:
    """(magic, bytes) of every section of a BFLYT."""
    magic, bom, pos, _, size, count = struct.unpack_from("<4sHHIIH", f, 0)
    if magic != b"FLYT" or bom != 0xFEFF or size != len(f):
        raise SystemExit("layout_note: not a whole little-endian BFLYT")
    out = []
    for _ in range(count):
        m, n = struct.unpack_from("<4sI", f, pos)
        out.append((m, f[pos:pos + n]))
        pos += n
    if pos != len(f):
        raise SystemExit("layout_note: the BFLYT's sections don't fill it")
    return out


def join(f: bytes, secs: list[tuple[bytes, bytes]]) -> bytes:
    """The BFLYT f with these sections instead of its own."""
    head = bytearray(f[:struct.unpack_from("<H", f, 6)[0]])
    body = b"".join(s for _, s in secs)
    struct.pack_into("<I", head, 0x0C, len(head) + len(body))
    struct.pack_into("<H", head, 0x10, len(secs))
    return bytes(head) + body


def cstr(b: bytes) -> str:
    return b.split(b"\0")[0].decode()


def index(secs: list[tuple[bytes, bytes]], pane: str, where: str) -> int:
    hits = [i for i, (m, s) in enumerate(secs) if m in PANES and cstr(s[0x0C:0x24]) == pane]
    if len(hits) != 1:
        raise SystemExit(f"layout_note: {where} has {len(hits)} panes named {pane}")
    return hits[0]


def only(secs: list[tuple[bytes, bytes]], magic: bytes, where: str) -> bytes:
    """The section holding a layout's fonts or materials, which must be just one."""
    found = [s for m, s in secs if m == magic]
    if len(found) != 1 or struct.unpack_from("<H", found[0], 8)[0] != 1:
        raise SystemExit(f"layout_note: {where} doesn't have exactly one entry in {magic.decode()}")
    return found[0]


def rgba(color: str) -> bytes:
    """Layout-JSON AABBGGRR text -> R, G, B, A."""
    return bytes.fromhex(color)[::-1]


def user_data(sec: bytes) -> dict[str, tuple[int, int, int]]:
    """usd1 keys: name -> (offset of its values, how many, type)."""
    out = {}
    for i in range(struct.unpack_from("<H", sec, 8)[0]):
        e = 12 + i * 12
        name, data, count, kind = struct.unpack_from("<IIHB", sec, e)
        out[cstr(sec[e + name:])] = (e + data, count, kind)
    return out


def text_pane(like: bytes, parent: bytes, note: dict) -> bytes:
    """The stock note's txt1 with our name, place, size and text."""
    stored, ident = struct.unpack_from("<I", like, 0x64)[0], struct.unpack_from("<I", like, 0x80)[0]
    if stored != TEXT or struct.unpack_from("<2I", like, 0xA0) != (0, 0):
        raise SystemExit(f"layout_note: {note['Like']} stores more than a text")
    name = note["Pane"].encode("ascii")
    if len(name) > 23:
        raise SystemExit(f"layout_note: pane name {note['Pane']} is over 23 characters")
    text = note["Text"].encode("utf-16-le") + b"\0\0"
    out = bytearray(like[:TEXT])
    out[0x0B] = parent[0x0B]  # how it scales inside a part: as the page's own panes, not as a part's text
    struct.pack_into("<24s", out, 0x0C, name)
    struct.pack_into("<3f", out, 0x2C, *map(float, note["Position"]), 0.0)
    struct.pack_into("<2f", out, 0x4C, *map(float, note["Size"]))
    struct.pack_into("<2H", out, 0x54, len(text), len(text))
    out += text + bytes(-len(text) % 4)
    if ident:
        struct.pack_into("<I", out, 0x80, len(out))
        label = like[ident:].split(b"\0")[0] + b"\0"
        out += label + bytes(-len(label) % 4)
    struct.pack_into("<I", out, 4, len(out))
    return bytes(out)


def add(page: bytes, like: bytes, note: dict) -> bytes:
    """The page (a BFLYT) with the note; like: the layout that holds the stock note."""
    layout, (like_layout, like_pane) = note["Layout"], note["Like"].split("/")
    secs, donor = sections(page), sections(like)
    if any(m in (b"fnl1", b"mat1") for m, _ in secs):
        raise SystemExit(f"layout_note: {layout} has fonts or materials of its own; only pages without are handled")
    if any(m in PANES and cstr(s[0x0C:0x24]) == note["Pane"] for m, s in secs):
        raise SystemExit(f"layout_note: {layout} already has a pane {note['Pane']}")
    k = index(donor, like_pane, like_layout)
    if donor[k][0] != b"txt1" or donor[k + 1][0] != b"usd1":
        raise SystemExit(f"layout_note: {note['Like']} isn't a text pane with user data")

    fonts = only(donor, b"fnl1", like_layout)
    mats = bytearray(only(donor, b"mat1", like_layout))
    m = struct.unpack_from("<I", mats, 12)[0]
    struct.pack_into("<28s", mats, m, note["Pane"].encode("ascii"))
    mats[m + WHITE:m + WHITE + 4] = rgba(note["Color"])
    usd = bytearray(donor[k + 1][1])
    for key, (at, count, _) in user_data(usd).items():
        if key in ("C_W", "C_B"):
            usd[at:at + 4 * count] = bytes(4 * count)

    parent = index(secs, note["Parent"], layout)
    depth, end = 0, None
    for i in range(parent + 1, len(secs)):
        depth += (secs[i][0] == b"pas1") - (secs[i][0] == b"pae1")
        if depth == 0 and secs[i][0] == b"pae1":
            end = i
            break
        if depth == 0 and secs[i][0] != b"usd1":
            break
    if end is None:
        raise SystemExit(f"layout_note: {layout}/{note['Parent']} has no children to join")
    new = [(b"txt1", text_pane(donor[k][1], secs[parent][1], note)), (b"usd1", bytes(usd))]
    after = 2 if secs[1][0] == b"txl1" else 1  # lyt1, textures, fonts, materials, panes
    return join(page, secs[:after] + [(b"fnl1", fonts), (b"mat1", bytes(mats))] + secs[after:end] + new + secs[end:])


def put(d: bytes, key: str, new: bytes) -> bytes:
    """The SARC with a longer file: the new bytes go at the end and the file's entry points there."""
    start, count = struct.unpack_from("<I", d, 0x0C)[0], struct.unpack_from("<H", d, 0x1A)[0]
    names = 0x20 + count * 0x10 + 8
    for i in range(count):
        node = 0x20 + i * 0x10
        off = names + (struct.unpack_from("<I", d, node + 4)[0] & 0xFFFF) * 4
        if cstr(d[off:off + 256]) == key:
            out = bytearray(d) + bytes(-len(d) % 0x100)
            struct.pack_into("<2I", out, node + 8, len(out) - start, len(out) - start + len(new))
            out += new
            struct.pack_into("<I", out, 8, len(out))
            return bytes(out)
    raise SystemExit(f"layout_note: {key} not in the archive")


def layout(d: bytes, name: str) -> bytes:
    a, b = sarc_files(d)[f"blyt/{name}.bflyt"]
    return d[a:b]


def apply(stock: Path, spec: Path, out: Path, st: str | None = None) -> int:
    """Writes the stock archive with the notes of the spec, in the style's colours. Returns how many."""
    d = yaz0(stock.read_bytes())
    notes = style.load(spec, st)["Notes"]
    for n in notes:
        d = put(d, f"blyt/{n['Layout']}.bflyt", add(layout(d, n["Layout"]), layout(d, n["Like"].split("/")[0]), n))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(yaz0_store(d))
    return len(notes)


def read(secs: list[tuple[bytes, bytes]], pane: str, where: str) -> dict:
    """A text pane as the layout stores it: text, place, font, letter size, colours, palette slots."""
    k = index(secs, pane, where)
    s = secs[k][1]
    bufb, textb, mat, font = struct.unpack_from("<4H", s, 0x54)
    at = struct.unpack_from("<I", s, 0x64)[0]
    fonts, mats = (next(x for m, x in secs if m == magic) for magic in (b"fnl1", b"mat1"))
    fo = 12 + struct.unpack_from("<I", fonts, 12 + 4 * font)[0]
    mo = struct.unpack_from("<I", mats, 12 + 4 * mat)[0]
    usd = secs[k + 1][1] if secs[k + 1][0] == b"usd1" else None
    slots = [v for key, (o, n, _) in (user_data(usd) if usd else {}).items() if key in ("C_W", "C_B")
             for v in struct.unpack_from(f"<{n}i", usd, o)]
    return {"text": s[at:at + textb].decode("utf-16-le"), "room": bufb - textb, "visible": s[8] & 1, "alpha": s[0x0A],
            "position": list(struct.unpack_from("<2f", s, 0x2C)), "scale": struct.unpack_from("<2f", s, 0x44),
            "size": list(struct.unpack_from("<2f", s, 0x4C)), "origin": s[9], "font": cstr(fonts[fo:]),
            "letters": struct.unpack_from("<2f", s, 0x70), "line": struct.unpack_from("<f", s, 0x7C)[0],
            "align": s[0x5C:0x5E].hex(), "font colours": s[0x68:0x70].hex(), "material": cstr(mats[mo:mo + 28]),
            "black": mats[mo + WHITE - 4:mo + WHITE].hex(), "white": mats[mo + WHITE:mo + WHITE + 4].hex(),
            "palette": any(slots)}


SAME = ("visible", "alpha", "scale", "origin", "font", "letters", "line", "align", "font colours", "black", "palette")


def check(built: Path, stock: Path, spec: Path) -> int:
    """Prints ok / FAIL per note; returns the number of failures."""
    d, s, fails = yaz0(built.read_bytes()), yaz0(stock.read_bytes()), 0

    def say(ok: bool, what: str) -> None:
        nonlocal fails
        print(f"  {'ok  ' if ok else 'FAIL'}  {what}")
        fails += 0 if ok else 1
    for n in style.load(spec)["Notes"]:
        page, where = n["Layout"], f"{n['Layout']}/{n['Pane']}"
        secs, old = sections(layout(d, page)), sections(layout(s, page))
        if not any(m in PANES and cstr(x[0x0C:0x24]) == n["Pane"] for m, x in secs):
            say(False, f"{where}: not in the archive")
            continue
        k = index(secs, n["Pane"], page)
        rest = [x for i, x in enumerate(secs) if i not in (k, k + 1) and x[0] not in (b"fnl1", b"mat1")]
        say(rest == old and len(secs) == len(old) + 4, f"{page}: stock's {len(old)} sections, plus a font list, a material "
                                                       f"list, the note and its user data")
        got = read(secs, n["Pane"], page)
        say(got["text"] == n["Text"] + "\0" and got["room"] == 0, f"{where} says {got['text'].rstrip(chr(0))!r}")
        say(got["position"] == n["Position"] and got["size"] == n["Size"] and got["material"] == n["Pane"],
            f"{where} at {got['position']}, box {got['size']}, material {got['material']}")
        say(got["white"] == rgba(n["Color"]).hex() and not got["palette"] and got["visible"] == 1,
            f"{where} colour #{got['white'].upper()}, visible, palette off")
        like_layout, like_pane = n["Like"].split("/")
        like = read(sections(layout(d, like_layout)), like_pane, like_layout)
        off = [f"{key} {got[key]} / {like[key]}" for key in SAME if got[key] != like[key]]
        say(not off, f"{where} is set like the archive's {n['Like']}: {got['font']} {got['letters'][0]:g}x{got['letters'][1]:g}, "
                     f"same alignment and spacing{'; differs: ' + ', '.join(off) if off else ''}")
    return fails


def main() -> None:
    args = sys.argv[1:]
    if len(args) == 4 and args[0] == "apply":
        print(f"{apply(Path(args[1]), Path(args[2]), Path(args[3]))} note(s) -> {args[3]}")
    elif len(args) == 4 and args[0] == "check":
        sys.exit(1 if check(*map(Path, args[1:])) else 0)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
