"""Screen-change fade colour: Atmosphère exefs (IPS) patches that turn the system theme's fade colour into the
wallpaper's navy in the HOME Menu and every themed app (firmware 21.0.0).

Why (2026-11-11): the grey flash when changing screens survived every layout change. The apps' shared framework
("Ocean") draws a fader in code: ColorFader (strings "ColorFader::calc()" / "ColorFader::draw"), a flat full-screen
quad whose from / to colours are packed RGBA words (red in the high byte, alpha in the low byte). Its callers pick the
colour by fade type: 2 = the word at framework object +0x3E2C (the system theme's colour: grey under Basic Black,
light under Basic White), 3 = the word at +0x4C, 4 = black, 5 = white. The object is reached through a global
pointer, so every read is the same three instructions: `adrp xK, page; ldr xM, [xK, #g]; ldr wN, [xM, #field]`, with
N == M (the colour load overwrites the pointer). The User page also byte-swaps +0x3E2C into an RGBA colour for its
drawing (`rev`), the same theme colour. No layout reaches any of this (see notes/palette-and-flash.md, "Screen-change flash").

The patch, per program: every such read becomes `adrp` (kept) + `movz wN, #lo` + `movk wN, #hi, lsl 16`, the constant
COLOUR with alpha 0xFF (the fade code sets the alpha byte itself afterwards, as before). Fields: the HOME Menu only
+0x3E2C (its transition code asks for types 2 and 4 only; its patch, user-confirmed 2026-11-11, stays byte-identical);
the apps both +0x3E2C and +0x4C (which types they ask for isn't pinned down, and navy is the theme either way). Black
and white fades stay. COLOUR is the wallpaper's median navy #101B48 (the fader is a flat quad; it can't draw the image).

Sites are found, not listed: `build` scans each program for the triples, requires one framework object pointer, the
expected count per field (APPS: what was checked by hand on 2026-11-11) and N == M, and refuses otherwise (another
firmware or another code shape: re-check with scripts/find_theme_reads.py / find_faders.py first). Atmosphère's loader
applies /atmosphere/exefs_patches/<any name>/<build id>.ips to the program with that build ID (the 20-byte form);
IPS offsets count from the NSO header (memory address + 0x100). The HOME Menu loads its patch at boot (restart); the
apps load theirs each time they open. Recovery if anything misbehaves: delete SD:/atmosphere/exefs_patches/
clearpane_fade/ (PC, or `remove`), then restart.

Usage:
  python -I scripts/fade_patch.py build <out dir>          find the sites in build/exefs/<tid>/main, write <build id>.ips
  python -I scripts/fade_patch.py check <out dir>          apply each IPS to its program's text, decode, compare
  python -I scripts/fade_patch.py deploy <out dir> [--wait S] [--only tid,...]   FTP to the patch folder
  python -I scripts/fade_patch.py remove [--wait S]        delete every patch in that folder over FTP (recovery)
"""
import ftplib
import struct
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nso  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
COLOUR = (0x10, 0x1B, 0x48)                            # the wallpaper's navy #101B48
NSO_HEADER = 0x100                                     # IPS offsets = memory address + this
REMOTE_DIR = "/atmosphere/exefs_patches/clearpane_fade"
THEME, SECOND = 0x3E2C, 0x4C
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


def colour_word() -> int:
    r, g, b = COLOUR
    return (r << 24) | (g << 16) | (b << 8) | 0xFF


def new_words(reg: int) -> tuple[int, int]:
    w = colour_word()
    return (0x52800000 | ((w & 0xFFFF) << 5) | reg,                    # movz wN, #lo
            0x72800000 | (1 << 21) | (((w >> 16) & 0xFFFF) << 5) | reg)  # movk wN, #hi, lsl 16


def decode(w: int) -> str:
    if (w & 0xFF800000) == 0x52800000:
        return f"movz w{w & 31}, #0x{(w >> 5) & 0xFFFF:X}, lsl {16 * ((w >> 21) & 3)}"
    if (w & 0xFF800000) == 0x72800000:
        return f"movk w{w & 31}, #0x{(w >> 5) & 0xFFFF:X}, lsl {16 * ((w >> 21) & 3)}"
    return f"{w:08X}"


def sx(v: int, bits: int) -> int:
    return v - (1 << bits) if v >> (bits - 1) else v


def load_text(tid: str) -> tuple[str, bytes]:
    _, bid, segs = nso.load(nso_path(tid))
    name, moff, _, _, seg = segs[0]
    assert name == "text" and moff == 0
    # the module ID is 0x20 bytes; GNU build IDs fill 0x14 and the rest is zero (Atmosphère matches the short name)
    return (bid[:40] if bid[40:] == "0" * 24 else bid), seg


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


def sites(tid: str, text: bytes) -> list[tuple[int, int, int]]:
    """(address of the ldr x, register N, field) for the patch, after the checks; raises SystemExit otherwise."""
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
            out.append((adrp + 4, reg, f))
    return sorted(out)


def ips(records: list[tuple[int, bytes]]) -> bytes:
    out = bytearray(b"PATCH")
    for off, data in records:
        if off >= 0x1000000 or off == 0x454F46:
            raise SystemExit(f"offset 0x{off:X} doesn't fit a plain IPS record")
        out += off.to_bytes(3, "big") + len(data).to_bytes(2, "big") + data
    return bytes(out + b"EOF")


def read_ips(data: bytes) -> list[tuple[int, bytes]]:
    if data[:5] != b"PATCH" or data[-3:] != b"EOF":
        raise SystemExit("not an IPS file")
    i, out = 5, []
    while i < len(data) - 3:
        off = int.from_bytes(data[i:i + 3], "big"); size = int.from_bytes(data[i + 3:i + 5], "big"); i += 5
        if size == 0:
            raise SystemExit("RLE records not expected")
        out.append((off, data[i:i + size])); i += size
    return out


def build(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    r, g, b = COLOUR
    for tid, (name, want_bid, _) in APPS.items():
        bid, text = load_text(tid)
        if bid != want_bid:
            raise SystemExit(f"{name}: build ID {bid} isn't {want_bid} (another firmware?): re-find the fade code first")
        recs = [(addr + NSO_HEADER, struct.pack("<II", *new_words(reg))) for addr, reg, _ in sites(tid, text)]
        out = out_dir / f"{bid}.ips"
        out.write_bytes(ips(recs))
        fields = ", ".join(f"+0x{f:X} x{n}" for f, n in APPS[tid][2].items())
        print(f"{name} ({tid}): {len(recs)} sites ({fields}) -> #{r:02X}{g:02X}{b:02X}; {out.name} ({out.stat().st_size} bytes)")


def check(out_dir: Path) -> int:
    fails = 0

    def ok(label, cond, detail=""):
        nonlocal fails
        print(f"  {'ok  ' if cond else 'FAIL'}  {label}  {detail}")
        fails += 0 if cond else 1

    for tid, (name, want_bid, want) in APPS.items():
        print(f"== {name} ({tid})")
        bid, text = load_text(tid)
        path = out_dir / f"{want_bid}.ips"
        ok("program build ID = patch file name", bid == want_bid and path.exists(), f"{bid} / {path.name}")
        if not path.exists():
            continue
        recs = read_ips(path.read_bytes())
        expect = sites(tid, text)
        ok(f"{len(expect)} records, one per colour read (+0x{NSO_HEADER:X})",
           sorted(o for o, _ in recs) == [a + NSO_HEADER for a, _, _ in expect], ", ".join(f"0x{o:X}" for o, _ in recs))
        patched = bytearray(text)
        for off, data in recs:
            patched[off - NSO_HEADER:off - NSO_HEADER + len(data)] = data
        for addr, reg, field in expect:
            a, b = struct.unpack_from("<II", patched, addr)
            before = struct.unpack_from("<I", patched, addr - 4)[0]
            after = struct.unpack_from("<I", patched, addr + 8)[0]
            same = before == struct.unpack_from("<I", text, addr - 4)[0] and after == struct.unpack_from("<I", text, addr + 8)[0]
            ok(f"0x{addr:X} (+0x{field:X}): {decode(a)}; {decode(b)}, adrp and next instruction unchanged",
               (a, b) == new_words(reg) and same and (before & 0x9F000000) == 0x90000000)
        changed = sum(1 for k in range(len(text)) if text[k] != patched[k])
        ok("only the replaced instructions differ", 0 < changed <= 8 * len(expect), f"{changed} bytes")
    w = colour_word()
    print(f"colour word 0x{w:08X}; {'all checks passed' if not fails else f'{fails} check(s) failed'}")
    return 1 if fails else 0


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
