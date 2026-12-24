"""Edit part instances (prt1) in an archive before NxThemeTool patches it.

Layout JSON can't reach a part instance's own overrides. A prt1 section can carry per-child user data (usd1)
that replaces the part layout's, palette slots included, so a patch to the part layout doesn't show on that
instance (Option.szs OptNav: every BtnNav_Root row overrides P_BtnBase / P_Active / T_00, and its separators
P_Line, with their stock palette slots: grey square fill, cyan text). This tool:
  - zeroes those user-data offsets (0 = "no override" in nn::ui2d), so the part layout's usd (ours) applies;
  - clears a basic-info override (size, position, ... per its flag byte) the same way (flag byte and offset 0),
    so the part layout's own values apply (PhotoViewer PvrVwrMain L_NavBg overrides P_NavBg's size to 440x562);
  - sets an instance's magnify (the factor its part's pane sizes are scaled by; positions aren't);
  - sets a picture pane's texture coordinates (pic1 TL/TR/BL/BR u,v): the console derives S_RoundRadius from
    them, so a pane whose coordinates don't run 0-1 (BgNav_Root P_NavBg: v -1..1) draws no or broken corners;
  - sets a pane's own alpha (the pane header's alpha byte, which layout JSON can't set): Quick Settings' panel
    MinBase P_Bg is 240 (94%) in stock, so its vertex colours can't make it more opaque than that;
  - renames a texture-list (txl1) entry in place (the new name must fit where the old one was, padding included),
    points a picture pane at another material of its layout, and sets a material texture reference's wrap modes:
    with NxThemeTool's `texrep` (src/patches/nxthemetool-texrep.patch) replacing a texture's image, that is how
    the Quick Settings overlay, which draws no S_RoundRadius, gets rounded shapes from mask textures;
  - renames a pane's user-data key in place (same length): the overlay lets the screen through any pane carrying
    S_Type whatever its alpha, so the pop-up frame's P_Base, which has to draw at 90%, gets "X_Type" instead;
  - sets a material's colour blend (op, source and destination factors; the logic op and a separate alpha blend
    stay): the overlay draws most of its texts additively, add(srcA, 1), which can only lighten what's behind, so a
    black text on the light style's white card drew nothing but its soft light edges (console 2026-11-22: the capture
    pop-up's "light text"); add(srcA, 1-srcA) is the ordinary blend the volume pop-up's text already had.
A longer texture name ("TexRename": the pop-up frame OvnBaseNml lists only White1x1^r, 12 bytes, and needs
Raund_32_00^d) changes the section size, so build_applets.py does it with NxThemeTool's `texname` (same local
patch) after `apply`; `check` verifies it like TexName.
All other edits are in-place byte edits (no size or offset changes); NxThemeTool keeps prt1 data as raw bytes
(SwitchThemesCommon Prt1Pane only parses it) and writes pic1 coordinates, pane alpha and user-data names back as
read, so they survive its rebuild.

prt1 (BFLYT v8): pane header to 0x54, u32 count, f32 magnify x/y, then count x 0x28-byte entries { name[24],
u8 x4 flags (usage, basic usage, material usage, reserved), u32 pane override offset, u32 user-data override
offset, u32 basic-info override offset } (offsets from the section start), then the part name[24].
pic1: pane header (0x08 + 0x4C), vertex colours 4 x u32, u16 material, u8 texture-coordinate count, u8 flags, then
per set 4 x (u, v) f32.

Spec (src/themes/<x>/parts.json):
  {"ClearUserData": [{"Layout": "OptNav", "Instances": ["L_Other", ...], "Panes": ["P_BtnBase", ...]}],
   "ClearBasicInfo": [{"Layout": "PvrVwrMain", "Instances": ["L_NavBg"], "Panes": ["P_NavBg"]}],
   "Magnify": [{"Layout": "OptNav", "Instances": ["L_Line_00", ...], "X": 0.352381, "Y": 1.0}],
   "PicCoords": [{"Layout": "BgNav_Root", "Pane": "P_NavBg", "Coords": [0, 0, 1, 0, 0, 1, 1, 1]}],
   "PaneAlpha": [{"Layout": "MinBase", "Pane": "P_Bg", "Alpha": 255}],
   "TexName": [{"Layout": "MinBase", "Index": 0, "Name": "Grd8x64^r"}],
   "PicMaterial": [{"Layout": "MinBase", "Pane": "P_Bg", "Material": "P_LineU"}],
   "TexWrap": [{"Layout": "MinBase", "Material": "P_LineU", "Ref": 0, "WrapS": 6, "WrapT": 6}],
   "TextFont": [{"Layout": "MinBtnCheck", "Pane": "T_CheckOff", "Font": "udsgr_40"}],
   "UsdRename": [{"Layout": "OvnBaseNml", "Pane": "P_Base", "Key": "S_Type", "NewKey": "X_Type"}],
   "TexRename": [{"Layout": "OvnBaseNml", "Index": 0, "Name": "Raund_32_00^d"}],
   "MaterialBlend": [{"Layout": "OvnCapture", "Materials": ["T_00", "T_01"], "Blend": ["add", "srcA", "1-srcA"]}]}
MaterialBlend changes every material of that name in the layout (same-named copies too); each must already have a
blend block (material flags bit 10), so the edit is in place. Ops: off add sub rsub min max; factors: 0 1 dstC 1-dstC
srcA 1-srcA dstA 1-dstA srcC 1-srcC (nn::ui2d's order).
TextFont points a text pane at another font of its layout's font list (fnl1): the HOME Menu apps rasterise each
udsgr_<n> font at base size n, so a pane drawn at 30 px from udsgr_20 is magnified 1.5x (soft, the glyph outline
fattens it), from udsgr_40 it's drawn smaller and sharp; the pane's own font size stays.
(wrap modes: 0-3 near clamp/repeat/mirror/mirror once, 4 clamp, 5 repeat, 6 mirror, 7 mirror once border)

Usage:
  python -I scripts/prt_patch.py apply <stock.szs> <parts.json> <out.szs>
  python -I scripts/prt_patch.py check <patched.szs> <stock.szs> <parts.json>
"""
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import style  # noqa: E402
from bflan_dump import yaz0  # noqa: E402

ENTRY = 0x28


def sarc_files(d: bytes) -> dict[str, tuple[int, int]]:
    """name -> (start, end) of each file inside a decompressed SARC."""
    start = struct.unpack_from("<I", d, 0x0C)[0]
    count = struct.unpack_from("<H", d, 0x14 + 6)[0]
    nodes = 0x14 + 0x0C
    names = nodes + count * 0x10 + 8
    out = {}
    for i in range(count):
        _, attr, a, b = struct.unpack_from("<IIII", d, nodes + i * 0x10)
        off = names + (attr & 0xFFFF) * 4
        out[d[off:d.index(b"\0", off)].decode()] = (start + a, start + b)
    return out


def instances(d: bytes, base: int, end: int) -> dict[str, int]:
    """prt1 instance name -> absolute offset of its section, for the BFLYT at d[base:end]."""
    pos, out = base + struct.unpack_from("<H", d, base + 6)[0], {}
    for _ in range(struct.unpack_from("<H", d, base + 0x10)[0]):
        magic, size = d[pos:pos + 4], struct.unpack_from("<I", d, pos + 4)[0]
        if magic == b"prt1":
            out[d[pos + 12:pos + 36].split(b"\0")[0].decode()] = pos
        pos += size
        if pos >= end:
            break
    return out


def entries(d: bytes, sec: int) -> dict[str, int]:
    """child name -> absolute offset of its override entry in the prt1 section at sec."""
    count = struct.unpack_from("<I", d, sec + 0x54)[0]
    out = {}
    for i in range(count):
        e = sec + 0x60 + i * ENTRY
        name = d[e:e + 24].split(b"\0")[0].decode(errors="replace")
        if name:
            out[name] = e
    return out


def spec_path(src: Path, archive: str) -> Path:
    """The part-instance spec build_applets.py applies for a layout JSON: <archive stem>.parts.json next to it (one
    layout JSON shared by several archives), else <stem>.parts.json, or parts.json next to a layout.json. The file
    may not exist (no edits)."""
    per_archive = src.parent / f"{Path(archive).stem}.parts.json"
    if per_archive.exists():
        return per_archive
    own = src.parent / f"{src.stem}.parts.json"
    return own if own.exists() or src.stem != "layout" else src.parent / "parts.json"


def cleared_user_data(spec: Path | None) -> set[tuple[str, str, str]]:
    """(layout, instance, pane) whose prt1 user-data override the spec's ClearUserData removes. The build applies the
    spec after the generators (palette_lock, copy_lock) read the stock archive, so they ask here which overrides the
    built archive won't have (light stage 5 on the console, 2026-11-16: Controllers' four main buttons kept Nintendo's
    white because copy_lock still saw their cleared overrides)."""
    if spec is None or not spec.exists():
        return set()
    return {(item["Layout"], inst, pane) for item in style.load(spec).get("ClearUserData", [])
            for inst in item["Instances"] for pane in item["Panes"]}


def targets(d: bytes, spec: dict):
    """Yield (kind, layout, instance, pane or None, absolute offset, wanted value) for every prt1 edit in spec.
    ClearUserData: offset of the user-data offset field; ClearBasicInfo: offset of the entry itself."""
    files = sarc_files(d)
    for kind in ("ClearUserData", "ClearBasicInfo", "Magnify"):
        for item in spec.get(kind, []):
            key = f"blyt/{item['Layout']}.bflyt"
            if key not in files:
                raise SystemExit(f"prt_patch: {key} not in the archive")
            secs = instances(d, *files[key])
            for inst in item["Instances"]:
                if inst not in secs:
                    raise SystemExit(f"prt_patch: {item['Layout']} has no part instance {inst}")
                if kind == "Magnify":
                    yield kind, item["Layout"], inst, None, secs[inst] + 0x58, (float(item["X"]), float(item["Y"]))
                    continue
                ents = entries(d, secs[inst])
                for pane in item["Panes"]:
                    if pane not in ents:
                        raise SystemExit(f"prt_patch: {item['Layout']}/{inst} has no override for {pane}")
                    yield kind, item["Layout"], inst, pane, ents[pane] + (32 if kind == "ClearUserData" else 0), 0


PANES = (b"pan1", b"pic1", b"txt1", b"wnd1", b"prt1", b"bnd1")


def pane_section(d: bytes, layout: str, pane: str, kinds: tuple = PANES) -> int:
    """Absolute offset of the section of pane `pane` (one of `kinds`) in `layout` (raises if missing)."""
    files = sarc_files(d)
    key = f"blyt/{layout}.bflyt"
    if key not in files:
        raise SystemExit(f"prt_patch: {key} not in the archive")
    base, end = files[key]
    pos = base + struct.unpack_from("<H", d, base + 6)[0]
    for _ in range(struct.unpack_from("<H", d, base + 0x10)[0]):
        magic, size = d[pos:pos + 4], struct.unpack_from("<I", d, pos + 4)[0]
        if magic in kinds and d[pos + 12:pos + 36].split(b"\0")[0].decode() == pane:
            return pos
        pos += size
        if pos >= end:
            break
    raise SystemExit(f"prt_patch: {layout} has no {'picture ' if kinds == (b'pic1',) else ''}pane {pane}")


def pic_coords(d: bytes, layout: str, pane: str) -> int:
    """Absolute offset of the texture-coordinate count byte of pic1 `pane` in `layout` (raises if missing)."""
    return pane_section(d, layout, pane, (b"pic1",)) + 0x08 + 0x4C + 0x12


def pane_alpha(d: bytes, layout: str, pane: str) -> int:
    """Absolute offset of the alpha byte in the header of pane `pane` in `layout` (raises if missing)."""
    return pane_section(d, layout, pane) + 0x0A


def section(d: bytes, layout: str, magic: bytes) -> tuple[int, int]:
    """(absolute offset, size) of the first `magic` section of `layout` (raises if missing)."""
    files = sarc_files(d)
    key = f"blyt/{layout}.bflyt"
    if key not in files:
        raise SystemExit(f"prt_patch: {key} not in the archive")
    base, end = files[key]
    pos = base + struct.unpack_from("<H", d, base + 6)[0]
    for _ in range(struct.unpack_from("<H", d, base + 0x10)[0]):
        m, size = d[pos:pos + 4], struct.unpack_from("<I", d, pos + 4)[0]
        if m == magic:
            return pos, size
        pos += size
        if pos >= end:
            break
    raise SystemExit(f"prt_patch: {layout} has no {magic.decode()} section")


def tex_names(d: bytes, layout: str) -> list[tuple[str, int, int]]:
    """txl1 entries of `layout`: (name, absolute start, bytes available up to the next name or the section end)."""
    pos, size = section(d, layout, b"txl1")
    n = struct.unpack_from("<H", d, pos + 8)[0]
    starts = [pos + 12 + struct.unpack_from("<I", d, pos + 12 + 4 * i)[0] for i in range(n)]
    ends = starts[1:] + [pos + size]
    return [(d[s:d.index(b"\0", s)].decode(), s, e - s) for s, e in zip(starts, ends)]


def materials(d: bytes, layout: str) -> list[tuple[str, int]]:
    """mat1 materials of `layout`: (name, absolute offset)."""
    pos, _ = section(d, layout, b"mat1")
    n = struct.unpack_from("<H", d, pos + 8)[0]
    out = []
    for mo in struct.unpack_from(f"<{n}I", d, pos + 12):
        m = pos + mo
        out.append((d[m:m + 28].split(b"\0")[0].decode(), m))
    return out


def tex_ref(d: bytes, layout: str, material: str, ref: int) -> int:
    """Absolute offset of texture reference `ref` (u16 index, u8 wrap S, u8 wrap T) of `material` (BFLYT v8)."""
    for name, m in materials(d, layout):
        if name == material:
            count = struct.unpack_from("<I", d, m + 28)[0] & 3
            if ref >= count:
                raise SystemExit(f"prt_patch: {layout}/{material} has {count} texture reference(s), no #{ref}")
            return m + 44 + 4 * ref
    raise SystemExit(f"prt_patch: {layout} has no material {material}")


def font_names(d: bytes, layout: str) -> list[str]:
    """fnl1 font names of `layout`."""
    pos, _ = section(d, layout, b"fnl1")
    n = struct.unpack_from("<H", d, pos + 8)[0]
    out = []
    for i in range(n):
        s = pos + 12 + struct.unpack_from("<I", d, pos + 12 + 4 * i)[0]
        out.append(d[s:d.index(b"\0", s)].decode())
    return out


def text_font(d: bytes, layout: str, pane: str) -> int:
    """Absolute offset of the u16 font index of text pane `pane` (txt1 +0x5A)."""
    return pane_section(d, layout, pane, (b"txt1",)) + 0x5A


def usd_keys(d: bytes, layout: str, pane: str) -> list[tuple[str, int]]:
    """User-data (usd1) keys of pane `pane`: (name, absolute offset of the name string). The usd1 section follows
    its pane's section; entries { u32 name offset, u32 data offset (both from the entry), u16 count, u8 type, pad }."""
    sec = pane_section(d, layout, pane)
    usd = sec + struct.unpack_from("<I", d, sec + 4)[0]
    if d[usd:usd + 4] != b"usd1":
        raise SystemExit(f"prt_patch: {layout}/{pane} has no user data")
    out = []
    for i in range(struct.unpack_from("<H", d, usd + 8)[0]):
        e = usd + 12 + 12 * i
        s = e + struct.unpack_from("<I", d, e)[0]
        out.append((d[s:d.index(b"\0", s)].decode(), s))
    return out


BLEND_OPS = ["off", "add", "sub", "rsub", "min", "max"]
BLEND_FACTORS = ["0", "1", "dstC", "1-dstC", "srcA", "1-srcA", "dstA", "1-dstA", "srcC", "1-srcC"]


def blend_bytes(blend: list[str]) -> tuple[int, int, int]:
    """["add", "srcA", "1-srcA"] -> (op, source factor, destination factor) as the material stores them."""
    op, src, dst = blend
    if op not in BLEND_OPS or src not in BLEND_FACTORS or dst not in BLEND_FACTORS:
        raise SystemExit(f"prt_patch: blend {blend}: ops {BLEND_OPS}, factors {BLEND_FACTORS}")
    return BLEND_OPS.index(op), BLEND_FACTORS.index(src), BLEND_FACTORS.index(dst)


def blend_name(b: bytes) -> str:
    name = lambda t, v: t[v] if v < len(t) else str(v)  # noqa: E731
    return f"{name(BLEND_OPS, b[0])}({name(BLEND_FACTORS, b[1])}, {name(BLEND_FACTORS, b[2])})"


def material_blends(d: bytes, layout: str, material: str) -> list[int]:
    """Absolute offsets of the colour blend block (u8 op, source, destination, logic op) of every material named
    `material` in `layout`. BFLYT v8 material: name[28], flags, u32, black, white, then texture references (4 bytes x
    flags & 3), texture SRTs (20 x (flags >> 2) & 3), texture-coordinate generators (16 x (flags >> 4) & 3), TEV stages
    (4 x (flags >> 6) & 7), alpha compare (8 if bit 9), blend (4 if bit 10). Raises if there's no such material or one
    has no blend block (adding one would change the material's size)."""
    out = []
    for name, m in materials(d, layout):
        if name != material:
            continue
        flags = struct.unpack_from("<I", d, m + 28)[0]
        if not flags >> 10 & 1:
            raise SystemExit(f"prt_patch: {layout}/{material} has no blend block to edit (flags {flags:#x})")
        p = m + 44 + 4 * (flags & 3) + 20 * ((flags >> 2) & 3) + 16 * ((flags >> 4) & 3) + 4 * ((flags >> 6) & 7)
        out.append(p + (8 if flags >> 9 & 1 else 0))
    if not out:
        raise SystemExit(f"prt_patch: {layout} has no material {material}")
    return out


def material_index(d: bytes, layout: str, material: str) -> int:
    names = [n for n, _ in materials(d, layout)]
    if material not in names:
        raise SystemExit(f"prt_patch: {layout} has no material {material}")
    return names.index(material)


def yaz0_store(data: bytes) -> bytes:
    """Yaz0 with every byte a literal (NxThemeTool reads it like any Yaz0; its own output is compressed)."""
    out = bytearray(b"Yaz0" + struct.pack(">III", len(data), 0, 0))
    for i in range(0, len(data), 8):
        out.append(0xFF)
        out += data[i:i + 8]
    return bytes(out)


def apply(stock: Path, spec_path: Path, out: Path) -> int:
    d = bytearray(yaz0(stock.read_bytes()))
    spec = style.load(spec_path)  # roles resolved for STYLE (scripts/style.py)
    n = 0
    for kind, layout, inst, pane, off, val in list(targets(bytes(d), spec)):
        if kind == "ClearUserData":
            old = struct.unpack_from("<I", d, off)[0]
            if old in (0, 1):
                raise SystemExit(f"prt_patch: {layout}/{inst}/{pane} has no user-data override (offset {old})")
            struct.pack_into("<I", d, off, 0)
        elif kind == "ClearBasicInfo":
            old = struct.unpack_from("<I", d, off + 36)[0]
            if old == 0:
                raise SystemExit(f"prt_patch: {layout}/{inst}/{pane} has no basic-info override")
            d[off + 25] = 0
            struct.pack_into("<I", d, off + 36, 0)
        else:
            struct.pack_into("<2f", d, off, *val)
        n += 1
    for item in spec.get("PicCoords", []):
        at = pic_coords(bytes(d), item["Layout"], item["Pane"])
        if d[at] < 1:
            raise SystemExit(f"prt_patch: {item['Layout']}/{item['Pane']} has no texture coordinates")
        struct.pack_into("<8f", d, at + 2, *map(float, item["Coords"]))
        n += 1
    for item in spec.get("PaneAlpha", []):
        a = int(item["Alpha"])
        if not 0 <= a <= 255:
            raise SystemExit(f"prt_patch: {item['Layout']}/{item['Pane']} alpha {a} out of range")
        d[pane_alpha(bytes(d), item["Layout"], item["Pane"])] = a
        n += 1
    for item in spec.get("TexName", []):
        entries = tex_names(bytes(d), item["Layout"])
        i, new = int(item["Index"]), item["Name"].encode()
        if i >= len(entries):
            raise SystemExit(f"prt_patch: {item['Layout']} lists {len(entries)} texture(s), no #{i}")
        _, start, room = entries[i]
        if len(new) + 1 > room:
            raise SystemExit(f"prt_patch: {item['Layout']} texture #{i}: '{item['Name']}' needs {len(new) + 1} bytes, {room} free")
        d[start:start + room] = new.ljust(room, b"\0")
        n += 1
    for item in spec.get("PicMaterial", []):
        sec = pane_section(bytes(d), item["Layout"], item["Pane"], (b"pic1",))
        struct.pack_into("<H", d, sec + 0x64, material_index(bytes(d), item["Layout"], item["Material"]))
        n += 1
    for item in spec.get("TexWrap", []):
        at = tex_ref(bytes(d), item["Layout"], item["Material"], int(item.get("Ref", 0)))
        d[at + 2], d[at + 3] = int(item["WrapS"]), int(item["WrapT"])
        n += 1
    for item in spec.get("TextFont", []):
        fonts = font_names(bytes(d), item["Layout"])
        if item["Font"] not in fonts:
            raise SystemExit(f"prt_patch: {item['Layout']} has no font {item['Font']} (fonts: {fonts})")
        struct.pack_into("<H", d, text_font(bytes(d), item["Layout"], item["Pane"]), fonts.index(item["Font"]))
        n += 1
    for item in spec.get("UsdRename", []):
        old, new = item["Key"].encode(), item["NewKey"].encode()
        if len(old) != len(new):
            raise SystemExit(f"prt_patch: user-data key {item['Key']} -> {item['NewKey']}: names must be the same length")
        keys = dict(usd_keys(bytes(d), item["Layout"], item["Pane"]))
        if item["Key"] not in keys or item["NewKey"] in keys:
            raise SystemExit(f"prt_patch: {item['Layout']}/{item['Pane']} user data {sorted(keys)}: can't rename {item['Key']}")
        d[keys[item["Key"]]:keys[item["Key"]] + len(new)] = new
        n += 1
    for item in spec.get("MaterialBlend", []):
        want = blend_bytes(item["Blend"])
        for mat in item["Materials"]:
            for at in material_blends(bytes(d), item["Layout"], mat):
                d[at:at + 3] = bytes(want)
                n += 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(yaz0_store(bytes(d)))
    return n


def check(patched: Path, stock: Path, spec_path: Path) -> int:
    """Print ok/FAIL per edit; every other prt1 byte must match stock. Returns the number of failures."""
    new, old = yaz0(patched.read_bytes()), yaz0(stock.read_bytes())
    spec = style.load(spec_path)  # roles resolved for STYLE (scripts/style.py)
    fails = 0
    want = {}
    for kind, layout, inst, pane, off, val in targets(old, spec):
        want.setdefault((layout, inst), []).append((kind, pane, off, val))
    nf, of = sarc_files(new), sarc_files(old)
    for (layout, inst), edits in want.items():
        key = f"blyt/{layout}.bflyt"
        ns, os_ = instances(new, *nf[key])[inst], instances(old, *of[key])[inst]
        size = struct.unpack_from("<I", old, os_ + 4)[0]
        a, b = bytearray(old[os_:os_ + size]), new[ns:ns + struct.unpack_from("<I", new, ns + 4)[0]]
        got, good = [], True
        for kind, pane, off, val in edits:
            rel = off - os_
            if kind == "ClearUserData":
                v = struct.unpack_from("<I", b, rel)[0]
                ok = v == 0
                got.append(f"{pane} usd {'cleared' if ok else f'still at offset {v}'}")
                struct.pack_into("<I", a, rel, 0)
            elif kind == "ClearBasicInfo":
                flag, v = b[rel + 25], struct.unpack_from("<I", b, rel + 36)[0]
                ok = flag == 0 and v == 0
                got.append(f"{pane} basic info {'cleared' if ok else f'still set (flag {flag:#x}, offset {v})'}")
                a[rel + 25] = 0
                struct.pack_into("<I", a, rel + 36, 0)
            else:
                v = struct.unpack_from("<2f", b, rel)
                ok = all(abs(x - y) < 1e-5 for x, y in zip(v, val))
                got.append(f"magnify {v[0]:.6g},{v[1]:.6g}")
                struct.pack_into("<2f", a, rel, *val)
            good &= ok
        # the pane header (to 0x54) may carry layout patches; everything after it must be stock but for the edits
        same = bytes(a[0x54:]) == bytes(b[0x54:])
        fails += (not good) + (not same)
        print(f"  {'ok  ' if good and same else 'FAIL'}  {layout} {inst}: {', '.join(got)}"
              f"{'' if same else ' (other override bytes differ from stock)'}")
    for item in spec.get("PicCoords", []):
        at = pic_coords(new, item["Layout"], item["Pane"])
        v = struct.unpack_from("<8f", new, at + 2)
        ok = new[at] >= 1 and all(abs(x - float(y)) < 1e-5 for x, y in zip(v, item["Coords"]))
        fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {item['Layout']} {item['Pane']}: texture coordinates "
              f"{', '.join(f'{x:g}' for x in v)}")
    for item in spec.get("PaneAlpha", []):
        got, was = new[pane_alpha(new, item["Layout"], item["Pane"])], old[pane_alpha(old, item["Layout"], item["Pane"])]
        ok = got == int(item["Alpha"])
        fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {item['Layout']} {item['Pane']}: pane alpha {got} (stock {was})")
    for item in spec.get("TexName", []):
        got = [e[0] for e in tex_names(new, item["Layout"])]
        was = [e[0] for e in tex_names(old, item["Layout"])]
        i = int(item["Index"])
        want = was[:i] + [item["Name"]] + was[i + 1:]
        ok = got == want
        fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {item['Layout']} texture list {got} (stock {was})")
    for item in spec.get("PicMaterial", []):
        got = struct.unpack_from("<H", new, pane_section(new, item["Layout"], item["Pane"], (b"pic1",)) + 0x64)[0]
        names = [m for m, _ in materials(new, item["Layout"])]
        ok = got < len(names) and names[got] == item["Material"]
        fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {item['Layout']} {item['Pane']}: material #{got} "
              f"{names[got] if got < len(names) else '?'} (want {item['Material']})")
    for item in spec.get("TexWrap", []):
        at = tex_ref(new, item["Layout"], item["Material"], int(item.get("Ref", 0)))
        idx, ws, wt = struct.unpack_from("<HBB", new, at)
        ok = (ws, wt) == (int(item["WrapS"]), int(item["WrapT"]))
        fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {item['Layout']} {item['Material']}: texture #{idx} wrap {ws},{wt}")
    for item in spec.get("TextFont", []):
        fonts = font_names(new, item["Layout"])
        got = struct.unpack_from("<H", new, text_font(new, item["Layout"], item["Pane"]))[0]
        was = struct.unpack_from("<H", old, text_font(old, item["Layout"], item["Pane"]))[0]
        name = fonts[got] if got < len(fonts) else f"#{got}"
        ok = name == item["Font"]
        fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {item['Layout']} {item['Pane']}: font {name} "
              f"(stock {font_names(old, item['Layout'])[was]})")
    for item in spec.get("UsdRename", []):
        got = [k for k, _ in usd_keys(new, item["Layout"], item["Pane"])]
        was = [k for k, _ in usd_keys(old, item["Layout"], item["Pane"])]
        want = [item["NewKey"] if k == item["Key"] else k for k in was]
        ok = got == want
        fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {item['Layout']} {item['Pane']}: user-data keys {got} (stock {was})")
    for item in spec.get("TexRename", []):
        got = [e[0] for e in tex_names(new, item["Layout"])]
        was = [e[0] for e in tex_names(old, item["Layout"])]
        i = int(item["Index"])
        want = was[:i] + [item["Name"]] + was[i + 1:]
        ok = got == want
        fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {item['Layout']} texture list {got} (stock {was})")
    for item in spec.get("MaterialBlend", []):
        want = blend_bytes(item["Blend"])
        for mat in item["Materials"]:
            got_at, was_at = material_blends(new, item["Layout"], mat), material_blends(old, item["Layout"], mat)
            for k, (g, w) in enumerate(zip(got_at, was_at)):
                got, was = new[g:g + 4], old[w:w + 4]
                # the three edited bytes as asked; the logic op as stock
                ok = len(got_at) == len(was_at) and tuple(got[:3]) == want and got[3] == was[3]
                fails += not ok
                copy = f" (copy {k + 1} of {len(got_at)})" if len(got_at) > 1 else ""
                print(f"  {'ok  ' if ok else 'FAIL'}  {item['Layout']} {mat}{copy}: blend {blend_name(got)} "
                      f"(stock {blend_name(was)})")
    return fails


def main() -> None:
    if len(sys.argv) == 5 and sys.argv[1] == "apply":
        n = apply(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
        print(f"    part instances: {n} edits -> {sys.argv[4]}")
    elif len(sys.argv) == 5 and sys.argv[1] == "check":
        sys.exit(1 if check(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])) else 0)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
