"""Screen-change fade colour: Atmosphère exefs (IPS) patches that turn the system theme's fade colour into the
wallpaper's in the HOME Menu and every themed app (firmware 21.0.0): Midnight's navy under Basic Dark, Daylight's pale
blue under Basic Light.

Why (2026-11-11): the grey flash when changing screens survived every layout change. The apps' shared framework
("Ocean") draws a fader in code: ColorFader (strings "ColorFader::calc()" / "ColorFader::draw"), a flat full-screen
quad whose from / to colours are packed RGBA words (red in the high byte, alpha in the low byte). Its callers pick the
colour by fade type: 2 = the word at framework object +0x3E2C (the system theme's colour: grey under Basic Dark,
light under Basic Light), 3 = the word at +0x4C, 4 = black, 5 = white. The object is reached through a global
pointer, so every read is the same three instructions: `adrp xK, page; ldr xN, [xK, #g]; ldr wN, [xN, #field]` (the
colour load overwrites the pointer). The User page also byte-swaps +0x3E2C into an RGBA colour for its drawing
(`rev`), the same theme colour. No layout reaches any of this (notes/palette-and-flash.md, "Screen-change flash").

The patch, per program (light style stage 6, 2026-12-23; design/proposals/LightStyle.md 2.2). Up to Clearpane 1.0.0
the two loads became a constant, navy whatever the setting. Now the pointer is still loaded and the colour load
becomes a branch to a routine of 8 instructions, one per read, in the free room between the program's code and its
read-only data:

    site      adrp xK, page               unchanged
              ldr  xN, [xK, #g]           unchanged: the framework object
              b    routine                was: ldr wN, [xN, #field]
    routine   ldr  wN, [xN, #0x3E2C]      the system theme's fade colour
              tbnz wN, #31, light         red >= 0x80: Basic Light
              movz wN, #lo; movk wN, #hi, lsl 16; b site + 12      DARK, 1.0.0's word
    light     movz wN, #lo; movk wN, #hi, lsl 16; b site + 12      LIGHT

It touches wN alone (the stock load overwrites it anyway), no flags, no link register, and reads no data from code
(some programs' code is execute-only). The room is really there: Atmosphère's loader clears the gap after the code,
applies IPS patches to the whole module and only then makes the code executable, rounded up to its page
(stratosphere/loader/source/ldr_process_creation.cpp, LoadAutoLoadModule). Colours: design/roles.json "fade", dark and
light; alpha 0xFF (the fade code sets the alpha byte itself afterwards, as before). A colour not set yet (0) reads as
dark. The fade follows the setting at once, the theme's files at the next restart.

Fields: the HOME Menu only +0x3E2C (its transition code asks for types 2 and 4 only); the apps both +0x3E2C and +0x4C
(which types they ask for isn't pinned down; both decide on +0x3E2C, so every read follows the same value). Black and
white fades stay. The fader is a flat quad: a colour (the wallpaper's median), never the image.

Sites are found, not listed: `build` scans each program for the triples, requires one framework object pointer, the
expected count per field (APPS: what was checked by hand on 2026-11-11) and one register for pointer and colour, and
refuses otherwise (another firmware or another code shape: re-check with scripts/find_theme_reads.py / find_faders.py
first). `check` writes the finished file into a model of the loaded program and runs every read in a small emulator of
its own (Emulator: decoders written apart from the encoders here), stock and patched, with dark and light colours.
Atmosphère's loader applies /atmosphere/exefs_patches/<any name>/<build id>.ips to the program with that build ID (the
20-byte form); IPS offsets count from the NSO header (memory address + 0x100). The HOME Menu loads its patch at boot
(restart); the apps load theirs each time they open. Recovery if anything misbehaves: delete
SD:/atmosphere/exefs_patches/clearpane_fade/ (PC, or `remove`), then restart.

Usage:
  python -I scripts/fade_patch.py build <out dir>          find the sites in build/exefs/<tid>/main, write <build id>.ips
  python -I scripts/fade_patch.py check <out dir>          apply each file to its program and run every read, see above
  python -I scripts/fade_patch.py deploy <out dir> [--wait S] [--only tid,...]   FTP to the patch folder
  python -I scripts/fade_patch.py remove [--wait S]        delete every patch in that folder over FTP (recovery)
"""
import ftplib
import struct
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nso  # noqa: E402
import style  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
NSO_HEADER = 0x100                                     # IPS offsets = memory address + this
PAGE = 0x1000
ROUTINE = 32                                           # bytes per read: 8 instructions
REMOTE_DIR = "/atmosphere/exefs_patches/clearpane_fade"
REF = ROOT / "build" / "reference" / "dark-1.0.0" / "Clearpane-SD" / REMOTE_DIR.lstrip("/")    # 1.0.0's patches
OTHERS = ROOT / "build" / "bundle" / "Clearpane-SD" / "atmosphere" / "exefs_patches"    # NXThemes Installer's patch
THEME, SECOND = 0x3E2C, 0x4C


def rgba(role: str) -> int:
    """design/roles.json's AABBGGRR as the fader's word: red in the high byte, alpha (opaque) in the low byte"""
    r, g, b = (int(role[k:k + 2], 16) for k in (6, 4, 2))
    return r << 24 | g << 16 | b << 8 | 0xFF


# one patch set serves both styles: each routine picks by the system setting
DARK, LIGHT = (rgba(style.value("fade", s)) for s in style.STYLES)
# title ID: (name, build ID, {field: expected number of reads}) -- counts checked by hand on 2026-11-11
APPS = {
    "0100000000001000": ("HOME Menu", "D2974F38DF43169A1CD61B774CCEC5C702D48072", {THEME: 2}),
    "0100000000001013": ("User page", "420A51207A06EBE7AA023E8B8F1D304D8B5AC903", {THEME: 4, SECOND: 3}),
    "0100000000001007": ("Player Select", "FF428ACC9DD0AAD1EE8BF414484C049A0EBDB7BF", {THEME: 1, SECOND: 1}),
    "0100000000001003": ("Controllers", "CF3F355D4604E1D5EA5AB64A84AE2272DA1BC9C5", {THEME: 1, SECOND: 1}),
    "010000000000100D": ("Album", "6F25005580E4AAFB024E8E79CC07A325F704A055", {THEME: 2, SECOND: 2}),
    "0100000000001008": ("Keyboard", "1024BFC052D0DA9C0E56A6AB68BB9993F2169EF2", {THEME: 1, SECOND: 1}),
    # the other system applets with the framework fader (2026-11-11, from a second DBI copy; scripts/collect_applets.ps1):
    # names after switchbrew's applet list; 1048 ships lyt/Splay.szs. In 1001-1006 and 1048 the type switch is inlined
    # into the fader's start (called indirectly), in 1012 / 1015 it sits in its callers: the same reads either way.
    # No fader: miiEdit (1009), the browser-based applets (100A web, 100B shop, 100F offline web, 1010 login share,
    # 1011 Wi-Fi web auth) and the overlay (100C).
    "0100000000001001": ("Account sign-in (auth)", "D8E2F8164CAF0F5B92FDE80AE1A1C8221AC7B071", {THEME: 1, SECOND: 1}),
    "0100000000001002": ("amiibo settings (cabinet)", "169A8E4E35986C3523E3955E11F80C862AF1D7B8", {THEME: 1, SECOND: 1}),
    "0100000000001004": ("Data management (dataErase)", "EA72EC7BEF79FD7015C4C80CD02B59C84504988D", {THEME: 1, SECOND: 1}),
    "0100000000001005": ("Error screens (error)", "5DB5A0D9060F4F9D990F2DB99EF1A9791AA499DA", {THEME: 1, SECOND: 1}),
    "0100000000001006": ("Network connection (netConnect)", "E568DE048D0B8AE27B7062C61AF7B592CE99EA7D", {THEME: 1, SECOND: 1}),
    "0100000000001012": ("First-time setup (starter)", "808315345F04914A5F40DB0B9E470435531E8E7D", {THEME: 2, SECOND: 2}),
    "0100000000001015": ("Maintenance (1015)", "0DB13331942AB27433171632D29B9AE058CD18DA", {THEME: 2, SECOND: 2}),
    "0100000000001048": ("GameShare (1048, Splay)", "7EB863CA0C03F83A8F7F719B72FCC385533252A7", {THEME: 1, SECOND: 1}),
}


def nso_path(tid: str) -> Path:
    return ROOT / "build" / "exefs" / tid / "main"


def hex_colour(w: int) -> str:
    return f"#{w >> 8:06X}"


# ---------------------------------------------------------------- the program

def sx(v: int, bits: int) -> int:
    return v - (1 << bits) if v >> (bits - 1) else v


def load_program(tid: str) -> tuple[str, bytes, int]:
    """(build ID, code, address of the read-only data)"""
    _, bid, segs = nso.load(nso_path(tid), want=("text",))
    (name, moff, size, _, text), (ro_name, ro, _, _, _) = segs[0], segs[1]
    assert name == "text" and moff == 0 and size == len(text) and ro_name == "ro" and ro >= size
    # the module ID is 0x20 bytes; GNU build IDs fill 0x14 and the rest is zero (Atmosphère matches the short name)
    return (bid[:40] if bid[40:] == "0" * 24 else bid), text, ro


def triples(text: bytes) -> list[tuple[int, int, int, int, int]]:
    """(address of the adrp, object pointer address, field, M (ldr x dest = ldr w base), N (ldr w dest)) for every
    `adrp xK; ldr xM, [xK, #g]; ldr wN, [xM, #field]` reading THEME or SECOND."""
    words = struct.unpack_from(f"<{len(text) // 4}I", text, 0)
    out = []
    for i in range(len(words) - 2):
        w = words[i]
        if (w & 0x9F000000) != 0x90000000:
            continue
        a, b = words[i + 1], words[i + 2]
        if (a & 0xFFC00000) != 0xF9400000 or ((a >> 5) & 31) != (w & 31):
            continue
        if (b & 0xFFC00000) != 0xB9400000 or ((b >> 5) & 31) != (a & 31):
            continue
        field = ((b >> 10) & 0xFFF) * 4
        if field not in (THEME, SECOND):
            continue
        imm = ((w >> 29) & 3) | (((w >> 5) & 0x7FFFF) << 2)
        page = ((i * 4) & ~0xFFF) + (sx(imm, 21) << 12)
        out.append((i * 4, page + ((a >> 10) & 0xFFF) * 8, field, a & 31, b & 31))
    return out


def sites(tid: str, text: bytes) -> tuple[int, list[tuple[int, int, int]]]:
    """(address of the framework object's pointer, [(address of the colour load, register N, field)]) for the patch,
    after the checks; raises SystemExit otherwise."""
    name, _, want = APPS[tid]
    found = triples(text)
    objs = {obj for _, obj, field, _, _ in found if field == THEME}
    if len(objs) != 1:
        raise SystemExit(f"{name}: theme colour read through {len(objs)} object pointers {sorted(hex(o) for o in objs)}, want 1")
    obj = objs.pop()
    found = [t for t in found if t[1] == obj]
    out = []
    for field, n in want.items():
        got = [t for t in found if t[2] == field]
        if len(got) != n:
            raise SystemExit(f"{name}: {len(got)} reads of +0x{field:X}, expected {n}: re-check this program before patching")
        for adrp, _, f, m, reg in got:
            if m != reg:
                raise SystemExit(f"{name}: 0x{adrp:X} loads +0x{f:X} into w{reg} but the pointer lives in x{m}: not patchable as is")
            out.append((adrp + 8, reg, f))
    return obj, sorted(out)


def room(text: bytes, ro: int) -> tuple[int, int]:
    """(first free address after the code, 16-byte aligned; the end of the code's last page)"""
    return (len(text) + 15) & ~15, min((len(text) + PAGE - 1) & ~(PAGE - 1), ro)


# ---------------------------------------------------------------- the patch

def enc_b(pc: int, to: int) -> int:
    d = to - pc
    if d % 4 or not -(1 << 27) <= d < 1 << 27:
        raise SystemExit(f"branch 0x{pc:X} -> 0x{to:X} out of range")
    return 0x14000000 | (d >> 2) & 0x3FFFFFF


def enc_tbnz31(reg: int, pc: int, to: int) -> int:
    d = to - pc
    if d % 4 or not -(1 << 15) <= d < 1 << 15:
        raise SystemExit(f"test branch 0x{pc:X} -> 0x{to:X} out of range")
    return 0x37000000 | 31 << 19 | ((d >> 2) & 0x3FFF) << 5 | reg


def enc_ldr_w(reg: int, base: int, offset: int) -> int:
    return 0xB9400000 | (offset >> 2) << 10 | base << 5 | reg


def enc_const(reg: int, v: int) -> tuple[int, int]:
    return 0x52800000 | (v & 0xFFFF) << 5 | reg, 0x72A00000 | (v >> 16) << 5 | reg    # movz #lo; movk #hi, lsl 16


def routine(reg: int, at: int, back: int) -> bytes:
    """the 8 instructions at address `at`: the setting's colour in w<reg>, then on to `back`"""
    return struct.pack("<8I", enc_ldr_w(reg, reg, THEME), enc_tbnz31(reg, at + 4, at + 0x14),
                       *enc_const(reg, DARK), enc_b(at + 0x10, back),
                       *enc_const(reg, LIGHT), enc_b(at + 0x1C, back))


def patch(tid: str, text: bytes, ro: int) -> list[tuple[int, bytes]]:
    """[(address, bytes)]: a branch over each colour load, then the block of routines"""
    _, reads = sites(tid, text)
    start, end = room(text, ro)
    if start + ROUTINE * len(reads) > end:
        raise SystemExit(f"{APPS[tid][0]}: {end - start} bytes free after the code, {ROUTINE * len(reads)} needed")
    recs, block = [], b""
    for k, (addr, reg, _) in enumerate(reads):
        at = start + ROUTINE * k
        recs.append((addr, struct.pack("<I", enc_b(addr, at))))
        block += routine(reg, at, addr + 4)
    return recs + [(start, block)]


def ips(records: list[tuple[int, bytes]]) -> bytes:
    out = bytearray(b"PATCH")
    for off, data in records:
        if off >= 0x1000000 or off == 0x454F46:
            raise SystemExit(f"offset 0x{off:X} doesn't fit a plain IPS record")
        out += off.to_bytes(3, "big") + len(data).to_bytes(2, "big") + data
    return bytes(out + b"EOF")


def read_ips(data: bytes) -> list[tuple[int, bytes]]:
    """the records of an IPS or IPS32 file"""
    n, end = {b"PATCH": (3, b"EOF"), b"IPS32": (4, b"EEOF")}.get(data[:5], (0, b""))
    if not n or not data.endswith(end):
        raise SystemExit("not an IPS file")
    i, out = 5, []
    while data[i:i + n] != end:
        off = int.from_bytes(data[i:i + n], "big"); size = int.from_bytes(data[i + n:i + n + 2], "big"); i += n + 2
        if size == 0:
            raise SystemExit("RLE records not expected")
        out.append((off, data[i:i + size])); i += size
    if i != len(data) - n:
        raise SystemExit("the end marker isn't at the end of the file")
    return out


def build_one(tid: str) -> tuple[bytes, str]:
    name, want_bid, fields = APPS[tid]
    bid, text, ro = load_program(tid)
    if bid != want_bid:
        raise SystemExit(f"{name}: build ID {bid} isn't {want_bid} (another firmware?): re-find the fade code first")
    recs = patch(tid, text, ro)
    start, end = room(text, ro)
    data = ips([(addr + NSO_HEADER, d) for addr, d in recs])
    return data, (f"{name} ({tid}): {len(recs) - 1} reads ({', '.join(f'+0x{f:X} x{n}' for f, n in fields.items())}), "
                  f"{len(recs[-1][1])} of {end - start} free bytes after the code; {bid}.ips ({len(data)} bytes)")


def build(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor() as pool:
        for tid, (data, line) in zip(APPS, pool.map(build_one, APPS)):
            (out_dir / f"{APPS[tid][1]}.ips").write_bytes(data)
            print(line)
    print(f"fade: {hex_colour(DARK)} under Basic Dark, {hex_colour(LIGHT)} under Basic Light")


# ---------------------------------------------------------------- the check

class Emulator:
    """Runs the few AArch64 instructions these reads use, from the raw words (field layouts from the Arm manual,
    written apart from the encoders above). Any other instruction, or a load the read shouldn't make, raises. None of
    these instructions writes flags or memory, and there is no call, so what comes back is the whole effect."""

    def __init__(self, code: bytes, memory: dict[int, tuple[int, int]]):
        self.code, self.memory = code, memory      # memory: address -> (size, value)
        self.x = [0xC0DE0000BEEF0000 | n for n in range(31)]
        self.loads: list[int] = []

    def load(self, address: int, size: int) -> int:
        if address not in self.memory or self.memory[address][0] != size:
            raise ValueError(f"reads {size} bytes at 0x{address:X}")
        self.loads.append(address)
        return self.memory[address][1]

    def run(self, pc: int, stop: int) -> int:
        """from pc until `stop`; the number of instructions"""
        def bits(hi: int, lo: int) -> int:
            return w >> lo & (1 << hi - lo + 1) - 1

        def signed(hi: int, lo: int) -> int:
            return bits(hi, lo) - (bits(hi, hi) << hi - lo + 1)

        steps = 0
        while pc != stop:
            steps += 1
            if steps > 16:
                raise ValueError("doesn't come back")
            w = int.from_bytes(self.code[pc:pc + 4], "little")
            rd, rn, then = bits(4, 0), bits(9, 5), pc + 4    # x has 31 entries: register 31 (zero / sp) raises
            if bits(31, 31) == 1 and bits(28, 24) == 0b10000:                          # ADRP
                self.x[rd] = (pc >> 12 << 12) + (signed(23, 5) * 4 + bits(30, 29)) * 4096
            elif bits(31, 22) == 0b1111100101:                                         # LDR Xt, [Xn, #imm12 * 8]
                self.x[rd] = self.load(self.x[rn] + bits(21, 10) * 8, 8)
            elif bits(31, 22) == 0b1011100101:                                         # LDR Wt, [Xn, #imm12 * 4]
                self.x[rd] = self.load(self.x[rn] + bits(21, 10) * 4, 4)
            elif bits(31, 23) == 0b010100101 and bits(22, 22) == 0:                    # MOVZ Wd, #imm16, LSL #0 / 16
                self.x[rd] = bits(20, 5) << 16 * bits(21, 21)
            elif bits(31, 23) == 0b011100101 and bits(22, 22) == 0:                    # MOVK Wd, #imm16, LSL #0 / 16
                shift = 16 * bits(21, 21)
                self.x[rd] = self.x[rd] & 0xFFFFFFFF & ~(0xFFFF << shift) | bits(20, 5) << shift
            elif bits(30, 25) == 0b011011:                                             # TBZ / TBNZ Rt, #bit, label
                bit = bits(31, 31) << 5 | bits(23, 19)
                if self.x[rd] >> bit & 1 == bits(24, 24):
                    then = pc + signed(18, 5) * 4
            elif bits(31, 26) == 0b000101:                                             # B label
                then = pc + signed(25, 0) * 4
            else:
                raise ValueError(f"0x{pc:X}: unexpected instruction {w:08X}")
            pc = then
        return steps


# what the framework's colour can hold -> the fade. Basic Dark's and Basic Light's greys (backgrounds #2D2D2D / #EBEBEB,
# sheets #464646 / #F0F0F0), the ends of each half, and a colour that isn't set yet
CASES = [(0x2D2D2DFF, "dark"), (0x464646FF, "dark"), (0x000000FF, "dark"), (0x7FFFFFFF, "dark"), (0, "dark"),
         (0xEBEBEBFF, "light"), (0xF0F0F0FF, "light"), (0xFFFFFFFF, "light"), (0x80000000, "light")]
OBJECT, OTHER = 0x7100ABC000, 0x5EC0DDFF    # a made-up address for the framework object, a value for its +0x4C


def loaded(text: bytes, ro: int, recs: list[tuple[int, bytes]]) -> bytes:
    """the program's code pages as Atmosphère's loader leaves them: the gap after the code cleared, the records written"""
    mem = bytearray(text) + bytes(ro - len(text))
    for off, data in recs:
        a = off - NSO_HEADER
        if not 0 <= a <= a + len(data) <= ro:
            raise SystemExit(f"record at 0x{off:X} lies outside the code pages")
        mem[a:a + len(data)] = data
    return bytes(mem)


def read_colour(code: bytes, pointer: int, addr: int, word: int) -> tuple[list[int], list[int], int]:
    """runs one read (adrp ... colour load) with `word` as the theme's colour: registers, loads, instructions"""
    cpu = Emulator(code, {pointer: (8, OBJECT), OBJECT + THEME: (4, word), OBJECT + SECOND: (4, OTHER)})
    steps = cpu.run(addr - 8, addr + 4)
    return cpu.x, cpu.loads, steps


def check_one(tid: str, out_dir: Path) -> list[tuple[bool, str, str]]:
    name, want_bid, _ = APPS[tid]
    out: list[tuple[bool, str, str]] = []
    bid, text, ro = load_program(tid)
    path = out_dir / f"{want_bid}.ips"
    out.append((bid == want_bid and path.exists(), "program build ID = patch file name", f"{bid} / {path.name}"))
    if not path.exists():
        return out
    recs = read_ips(path.read_bytes())
    pointer, reads = sites(tid, text)
    start, end = room(text, ro)
    size = ROUTINE * len(reads)
    out.append(([(o - NSO_HEADER, len(d)) for o, d in recs] == [(a, 4) for a, _, _ in reads] + [(start, size)],
                f"{len(reads)} colour loads replaced, one block of routines", ", ".join(f"0x{o - NSO_HEADER:X}" for o, _ in recs)))
    out.append((len(text) <= start and start + size <= end <= ro and end - len(text) < PAGE,
                "the block lies in the free room of the code's last page",
                f"code ends 0x{len(text):X}, block 0x{start:X}-0x{start + size:X}, page ends 0x{end:X}"))
    stock, code = loaded(text, ro, []), loaded(text, ro, recs)
    back = bytearray(code)
    for a, n in [(a, 4) for a, _, _ in reads] + [(start, size)]:
        back[a:a + n] = stock[a:a + n]
    out.append((bytes(back) == stock, "nothing else in the program changes", f"{len(reads)} instructions of {len(text) // 4:,}"))
    colour = {"dark": DARK, "light": LIGHT}
    for addr, reg, field in reads:
        wrong, steps = [], 0
        for word, kind in CASES:
            try:
                x0, loads0, _ = read_colour(stock, pointer, addr, word)
                x1, loads1, steps = read_colour(code, pointer, addr, word)
            except (ValueError, IndexError) as e:
                wrong.append(f"0x{word:08X}: {e}")
                continue
            if x0[reg] != (word if field == THEME else OTHER) or loads0 != [pointer, OBJECT + field]:
                wrong.append(f"0x{word:08X}: the stock read gives 0x{x0[reg]:X}, not the program's own colour")
            if x1[reg] != colour[kind]:
                wrong.append(f"0x{word:08X}: 0x{x1[reg]:X}, want {kind} 0x{colour[kind]:08X}")
            if [v for n, v in enumerate(x1) if n != reg] != [v for n, v in enumerate(x0) if n != reg]:
                wrong.append(f"0x{word:08X}: another register changes")
            if loads1 != [pointer, OBJECT + THEME]:
                wrong.append(f"0x{word:08X}: loads {[hex(a) for a in loads1]}")
            if steps != 8:    # adrp, ldr, b; ldr, tbnz, movz, movk, b: straight there and back
                wrong.append(f"0x{word:08X}: {steps} instructions, want 8")
        out.append((not wrong, f"0x{addr:X} (+0x{field:X}, w{reg}) run with {len(CASES)} colours: "
                    f"{hex_colour(DARK)} for dark, {hex_colour(LIGHT)} for light, back after {steps} instructions", "; ".join(wrong)))
    if (REF / path.name).exists():
        old = read_ips((REF / path.name).read_bytes())
        was = loaded(text, ro, old)
        same = len(old) == len(reads) and all(read_colour(was, pointer, a, w)[0][r] == DARK for a, r, _ in reads for w, _ in CASES)
        out.append((same, "dark is 1.0.0's colour, at the same reads", f"1.0.0's own patch run the same way: {hex_colour(DARK)}"))
    ours = [(o, o + len(d)) for o, d in recs]
    for p in sorted(OTHERS.glob("*/*.ips")):
        if p.parent.name != Path(REMOTE_DIR).name and p.stem.upper().rstrip("0") == bid.rstrip("0"):
            theirs = [(o, o + len(d)) for o, d in read_ips(p.read_bytes())]
            out.append((all(b <= c or d <= a for a, b in ours for c, d in theirs), f"no overlap with {p.parent.name}'s patch",
                        ", ".join(f"0x{o - NSO_HEADER:X}" for o, _ in theirs)))
    return out


def check(out_dir: Path) -> int:
    fails = 0
    with ProcessPoolExecutor() as pool:
        for tid, results in zip(APPS, pool.map(check_one, APPS, [out_dir] * len(APPS))):
            print(f"== {APPS[tid][0]} ({tid})")
            for good, label, detail in results:
                print(f"  {'ok  ' if good else 'FAIL'}  {label}  {detail}")
                fails += 0 if good else 1
    print(f"colour words: dark 0x{DARK:08X}, light 0x{LIGHT:08X}; {'all checks passed' if not fails else f'{fails} check(s) failed'}")
    return 1 if fails else 0


# ---------------------------------------------------------------- the console

def ftp_session(wait: float):
    from deploy import settings  # noqa: E402
    from deploy_font import connect  # noqa: E402
    cfg = settings()
    if not cfg["user"]:
        raise SystemExit("no FTP credentials: create tools/deploy.json (see scripts/deploy.py)")
    return connect(cfg, wait)


def deploy(out_dir: Path, wait: float, only: set[str]) -> None:
    from deploy import ensure_dirs  # noqa: E402
    todo = [(tid, name, out_dir / f"{bid}.ips") for tid, (name, bid, _) in APPS.items() if not only or tid in only]
    for _, name, p in todo:
        if not p.exists():
            raise SystemExit(f"{p} missing: run `make fade-patch`")
    ftp = ftp_session(wait)
    try:
        for tid, name, p in todo:
            remote = f"{REMOTE_DIR}/{p.name}"
            size = p.stat().st_size
            ensure_dirs(ftp, remote)
            tmp = remote + ".part"
            with p.open("rb") as fh:
                ftp.storbinary(f"STOR {tmp}", fh)
            if ftp.size(tmp) != size:
                raise SystemExit(f"{name}: uploaded size differs; left as {tmp}")
            try:
                ftp.delete(remote)
            except ftplib.error_perm:
                pass
            ftp.rename(tmp, remote)
            if ftp.size(remote) != size:
                raise SystemExit(f"{name}: size check after rename failed")
            print(f"uploaded {time.strftime('%H:%M:%S')}: {name} {remote} ({size} bytes)")
        print("the HOME Menu loads its patch after a restart, the apps the next time they open")
        print(f"recovery if anything misbehaves: delete SD:{REMOTE_DIR}/ (PC or `make remove-fade-patch`), restart")
    finally:
        try:
            ftp.quit()
        except (ftplib.Error, OSError, EOFError):
            ftp.close()


def remove(wait: float) -> None:
    ftp = ftp_session(wait)
    try:
        try:
            names = [n for n in ftp.nlst(REMOTE_DIR) if n.endswith(".ips")]
        except ftplib.error_perm:
            names = []
        for n in names:
            ftp.delete(n if n.startswith("/") else f"{REMOTE_DIR}/{n}")
            print(f"deleted {n}")
        print("no patch on the SD card" if not names else "restart the Switch to load the stock programs")
    finally:
        try:
            ftp.quit()
        except (ftplib.Error, OSError, EOFError):
            ftp.close()


def main() -> None:
    args = sys.argv[1:]
    wait, only = 60.0, set()
    if "--wait" in args:
        k = args.index("--wait"); wait = float(args[k + 1]); del args[k:k + 2]
    if "--only" in args:
        k = args.index("--only"); only = {t.strip().upper() for t in args[k + 1].split(",") if t.strip()}; del args[k:k + 2]
        if only - set(APPS):
            raise SystemExit(f"--only: unknown title IDs {sorted(only - set(APPS))}")
    if args[:1] == ["build"] and len(args) == 2:
        build(Path(args[1]))
    elif args[:1] == ["check"] and len(args) == 2:
        raise SystemExit(check(Path(args[1])))
    elif args[:1] == ["deploy"] and len(args) == 2:
        deploy(Path(args[1]), wait, only)
    elif args[:1] == ["remove"] and len(args) == 1:
        remove(wait)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
