"""Patch sets for the installer fork (installer/, Clearpane; design/proposals/Release.md).

A patch set turns Nintendo's original archives on the console into the theme's archives without carrying Nintendo's
bytes: per archive, a delta of COPY (from the original, decompressed), ADD (our bytes) and FILL (one byte repeated)
operations, plus the original's and the result's hashes. Everything is written into the fork's RomFS under
installer/SwitchThemesNX/romfs/clearpane/:
  <firmware>.json                 programs, build IDs, archives (original size + SHA-256, result size + SHA-256 of the
                                  decompressed archive, the Yaz0 alignment field, the delta's file), fade patches, font
  <firmware>/<title>/<name>.cpd   one delta per archive (see DELTA FORMAT)
  <firmware>/exefs/<build id>.ips the fade patches (our code, build/out/exefs/clearpane_fade)
  font/<file>.ttf                 the font (Inter, OFL), converted to the system format on the console
  parts/parts.json, parts/<part>/ the seven theme parts for the parts-only install on firmware without a patch set
                                  (stage 5): our layout JSON without whole animations, the backgrounds and icons, and
                                  the animation edit lists (anims.json) Clearpane applies to the console's own animations

Sources (on this PC only, never committed): the private bundle (`make bundle`: its manifest and its files are the
results), the originals extracted from the console's NCAs (build/applets/<title>/romfs/lyt/), the programs' ExeFS
`main` (build/exefs/<title>/main) for the build IDs.

DELTA FORMAT (.cpd): "CPDZ", u32 length of the raw delta, then the raw delta compressed with zlib. Raw delta: "CPD1",
u32 original size, u32 result size (both decompressed), then operations until 0x00:
  0x01 COPY  u32 offset in the original, u32 length
  0x02 ADD   u32 length, that many bytes
  0x03 FILL  u8 value, u32 length
All numbers little-endian. The result's Yaz0 header field at 8-11 is the archive's alignment (as SARC::Pack in the
installer computes it), so the console's compressor reproduces what the stock installer writes.

Commands:
  python -I scripts/patchset.py originals [--check]   stage 2's list only (format 1)
  python -I scripts/patchset.py build                  deltas + JSON (format 2), then `verify`
  python -I scripts/patchset.py verify                 re-applies every delta with an independent reader, checks the
                                                        results against the bundle and audits that inserted data holds
                                                        no stretch of Nintendo's bytes (40+ bytes found in the original);
                                                        checks the parts' index, hashes and that they carry no animation
  python -I scripts/patchset.py parts                  exports the parts from build/theme/ (`make bundle` builds them),
                                                        then `parts-check`
  python -I scripts/patchset.py parts-check            the parts-only install modelled on this PC: each part without
                                                        animations applied by NxThemeTool to build/sysdata, then the
                                                        edit lists applied in place (as Clearpane does on the console);
                                                        every archive must equal the bundle's, which has whole animations
"""
import hashlib
import json
import re
import shutil
import struct
import sys
import time
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nso  # noqa: E402
from anim_patch import sarc_ranges  # noqa: E402
from bflan_dump import yaz0  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FIRMWARE = "21.0.0"
BUNDLE = ROOT / "build" / "bundle" / "Clearpane-SD"
MANIFEST = BUNDLE / "themes" / "Clearpane" / "bundle" / "manifest.json"
ROMFS = ROOT / "installer" / "SwitchThemesNX" / "romfs" / "clearpane"
OUT = ROMFS / f"{FIRMWARE}.json"
FADE_DIR = ROOT / "build" / "out" / "exefs" / "clearpane_fade"
FADE_DEST = "atmosphere/exefs_patches/clearpane_fade"
FONT_SOURCE = "Inter-SemiBold-Clearpane.ttf"  # the font installed on the console (`make font`, the Makefile's FONT)
NAMES = {
    "0100000000001000": "HOME Menu", "0100000000001001": "Account sign-in", "0100000000001002": "amiibo settings",
    "0100000000001003": "Controllers", "0100000000001004": "Data management", "0100000000001005": "Error screens",
    "0100000000001006": "Network connection", "0100000000001007": "Player Select", "0100000000001008": "Keyboard",
    "010000000000100C": "Quick Settings, POWER menu, pop-ups", "010000000000100D": "Album",
    "0100000000001012": "First-time setup", "0100000000001013": "User page", "0100000000001015": "Maintenance",
    "0100000000001048": "GameShare",
}
PART = re.compile(r"^atmosphere/contents/([0-9A-F]{16})/romfs/(lyt/[^/]+\.szs)$")
# the parts-only install (stage 5): part -> (the name the app shows, title, archive, home's common.szs too)
PARTS = {
    "home": ("HOME Menu", "0100000000001000", "ResidentMenu.szs"),
    "lock": ("Lock screen", "0100000000001000", "Entrance.szs"),
    "apps": ("All Software", "0100000000001000", "Flaunch.szs"),
    "set": ("Settings", "0100000000001000", "Set.szs"),
    "news": ("News", "0100000000001000", "Notification.szs"),
    "user": ("User page", "0100000000001013", "MyPage.szs"),
    "psl": ("Player Select", "0100000000001007", "Psl.szs"),
}
PARTS_DIR = ROMFS / "parts"
PARTS_INDEX = PARTS_DIR / "parts.json"
PARTS_CHECK = ROOT / "build" / "parts-check"
K, STEP, MIN_COPY, CANDIDATES = 16, 4, 16, 8   # matcher: key length, index step, shortest copy, candidates per key
AUDIT_WINDOW, AUDIT_STEP = 32, 8                 # audit finds shared runs of 40+ bytes (window + step)


# ---------------------------------------------------------------- inputs

def archives() -> dict[str, list[str]]:
    if not MANIFEST.exists():
        raise SystemExit(f"{MANIFEST.relative_to(ROOT)} missing: run `make bundle`")
    files: dict[str, list[str]] = {}
    for f in json.loads(MANIFEST.read_text(encoding="utf-8"))["files"]:
        m = PART.match(f["path"])
        if m:
            files.setdefault(m.group(1), []).append(m.group(2))
    for tid in files:
        if tid not in NAMES:
            raise SystemExit(f"no name for title {tid}: add it to NAMES")
        files[tid].sort(key=str.lower)
    return dict(sorted(files.items()))


def original(tid: str, rel: str) -> bytes:
    src = ROOT / "build" / "applets" / tid / "romfs" / rel
    if not src.exists():
        raise SystemExit(f"{src.relative_to(ROOT)} missing: extract it from build/nca/{tid}.nca "
                         "(scripts/extract_romfs.ps1 -Files ...)")
    return src.read_bytes()


def build_id(tid: str) -> str:
    main = ROOT / "build" / "exefs" / tid / "main"
    if not main.exists():
        raise SystemExit(f"{main.relative_to(ROOT)} missing: extract the program's ExeFS (scripts/extract_exefs.ps1)")
    bid = nso.load(main)[1]
    if bid[40:].strip("0"):
        raise SystemExit(f"{tid}: build ID longer than 20 bytes ({bid})")
    return bid[:40]


# ---------------------------------------------------------------- the installer's Yaz0 alignment field

def file_alignment(f: bytes) -> int:
    """SwitchThemesNX SarcLib/Sarc.cpp GuessFileAlignment."""
    def m(s: bytes, at: int = 0) -> bool:
        return f[at:at + len(s)] == s
    if m(b"SARC"):
        return 0x2000
    if m(b"Yaz") or m(b"YB") or m(b"BY"):
        return 0x80
    if m(b"FRES") or m(b"Gfx2") or m(b"AAHS") or m(b"BAHS"):
        return 0x2000
    if m(b"BNTX") or m(b"BNSH") or m(b"FSHA"):
        return 0x1000
    if m(b"FFNT"):
        return 0x2000
    if m(b"CFNT"):
        return 0x80
    if m(b"STM", 1) or m(b"WAV", 1) or m(b"FSTP"):
        return 0x20
    if m(b"CTPK"):
        return 0x10
    if m(b"CGFX"):
        return 0x80
    if m(b"AAMP"):
        return 8
    if m(b"MsgStdBn") or m(b"MsgPrjBn"):
        return 0x80
    return 4


def sarc_alignment(sarc: bytes) -> int:
    """Sarc.cpp GuessAlignment: what SARC::Pack returns and NxEntry.cpp SarcPack passes to Yaz0::Compress."""
    return max([4] + [file_alignment(sarc[a:b]) for a, b in sarc_ranges(sarc).values()])


# ---------------------------------------------------------------- delta

def build_index(orig: bytes) -> dict[bytes, list[int]]:
    idx: dict[bytes, list[int]] = {}
    for q in range(0, len(orig) - K + 1, STEP):
        key = orig[q:q + K]
        lst = idx.get(key)
        if lst is None:
            idx[key] = [q]
        elif len(lst) < CANDIDATES:
            lst.append(q)
    return idx


def extend(a: bytes, ai: int, b: bytes, bi: int, limit: int) -> int:
    n = 0
    for step in (4096, 256, 16, 1):
        while n + step <= limit and a[ai + n:ai + n + step] == b[bi + n:bi + n + step]:
            n += step
    return n


RUNS = [bytes([v]) * 32 for v in range(256)]


def diff(orig: bytes, idx: dict, target: bytes, ops: list) -> None:
    """Greedy LZ-style match of target against the whole original; appends ops."""
    n, i, lit = len(target), 0, 0

    def flush(end: int) -> None:
        if end > lit:
            ops.append(("add", target[lit:end]))

    while i < n:
        v = target[i]
        if n - i >= 32 and target.startswith(RUNS[v], i):
            j = i + 32
            while j < n and target[j] == v:
                j += 1
            flush(i)
            ops.append(("fill", v, j - i))
            i = lit = j
            continue
        best_len, best_src, best_back = 0, 0, 0
        if n - i >= K:
            for q in idx.get(target[i:i + K], ()):
                fwd = K + extend(orig, q + K, target, i + K, min(len(orig) - q - K, n - i - K))
                back = 0
                while back < i - lit and q - back > 0 and target[i - back - 1] == orig[q - back - 1]:
                    back += 1
                if fwd + back > best_len:
                    best_len, best_src, best_back = fwd + back, q - back, back
        if best_len >= MIN_COPY:
            flush(i - best_back)
            ops.append(("copy", best_src, best_len))
            i = lit = i - best_back + best_len
        else:
            i += 1
    flush(n)


def make_ops(orig: bytes, res: bytes) -> list:
    """Whole-archive delta. Inner files identical to an original file of the same name are one COPY; the rest (the
    archive's tables, changed files, padding) go through the matcher against the whole original."""
    o, r = sarc_ranges(orig), sarc_ranges(res)
    idx = build_index(orig)
    ops: list = []
    pos = 0
    for name, (a, b) in sorted(r.items(), key=lambda kv: kv[1][0]):
        if a > pos:
            diff(orig, idx, res[pos:a], ops)
        if name in o and orig[o[name][0]:o[name][1]] == res[a:b]:
            ops.append(("copy", o[name][0], b - a))
        else:
            diff(orig, idx, res[a:b], ops)
        pos = b
    if pos < len(res):
        diff(orig, idx, res[pos:], ops)
    merged: list = []
    for op in ops:  # join neighbouring copies / adds
        if merged and op[0] == merged[-1][0] == "copy" and merged[-1][1] + merged[-1][2] == op[1]:
            merged[-1] = ("copy", merged[-1][1], merged[-1][2] + op[2])
        elif merged and op[0] == merged[-1][0] == "add":
            merged[-1] = ("add", merged[-1][1] + op[1])
        else:
            merged.append(op)
    return merged


def serialize(ops: list, orig_len: int, res_len: int) -> bytes:
    raw = bytearray(b"CPD1" + struct.pack("<II", orig_len, res_len))
    for op in ops:
        if op[0] == "copy":
            raw += b"\x01" + struct.pack("<II", op[1], op[2])
        elif op[0] == "add":
            raw += b"\x02" + struct.pack("<I", len(op[1])) + op[1]
        else:
            raw += b"\x03" + struct.pack("<BI", op[1], op[2])
    raw += b"\x00"
    return b"CPDZ" + struct.pack("<I", len(raw)) + zlib.compress(bytes(raw), 9)


def apply_delta(orig: bytes, cpd: bytes) -> tuple[bytes, list[bytes]]:
    """Independent reader (the C++ one in the fork does the same): result, and the inserted chunks for the audit."""
    if cpd[:4] != b"CPDZ":
        raise ValueError("not a CPDZ file")
    raw = zlib.decompress(cpd[8:])
    if len(raw) != struct.unpack_from("<I", cpd, 4)[0] or raw[:4] != b"CPD1":
        raise ValueError("bad delta header")
    orig_len, res_len = struct.unpack_from("<II", raw, 4)
    if orig_len != len(orig):
        raise ValueError(f"original is {len(orig)} bytes, delta wants {orig_len}")
    out, adds, p = bytearray(), [], 12
    while True:
        op = raw[p]
        p += 1
        if op == 0:
            break
        if op == 1:
            src, ln = struct.unpack_from("<II", raw, p)
            p += 8
            if src + ln > len(orig):
                raise ValueError("copy past the original's end")
            out += orig[src:src + ln]
        elif op == 2:
            ln = struct.unpack_from("<I", raw, p)[0]
            p += 4
            adds.append(raw[p:p + ln])
            out += raw[p:p + ln]
            p += ln
        elif op == 3:
            v, ln = struct.unpack_from("<BI", raw, p)
            p += 5
            out += bytes([v]) * ln
        else:
            raise ValueError(f"unknown operation {op}")
    if len(out) != res_len or p != len(raw):
        raise ValueError("result size or trailing data mismatch")
    return bytes(out), adds


def audit(orig: bytes, adds: list[bytes]) -> list[tuple[int, int]]:
    """(chunk, offset) of inserted windows also found in the original (sampled every AUDIT_STEP: catches shared runs of
    AUDIT_WINDOW + AUDIT_STEP bytes and more). Windows that repeat with a period of 16 or less (padding, flat texture
    blocks) carry no content and are skipped."""
    w = AUDIT_WINDOW
    seen = {orig[q:q + w] for q in range(0, len(orig) - w + 1, AUDIT_STEP)}
    hits = []
    for c, chunk in enumerate(adds):
        p = 0
        while p + w <= len(chunk):
            win = chunk[p:p + w]
            if win in seen and win[:16] != win[16:]:
                hits.append((c, p))
                p += w
            else:
                p += 1
    return hits


# ---------------------------------------------------------------- commands

def originals_json() -> dict:
    titles = []
    for tid, rels in archives().items():
        entry = {"title": tid, "name": NAMES[tid], "build_id": build_id(tid), "files": []}
        for rel in rels:
            data = original(tid, rel)
            entry["files"].append({"path": "/" + rel, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()})
        titles.append(entry)
    return {"format": 1, "firmware": FIRMWARE, "titles": titles}


def build() -> None:
    t0 = time.monotonic()
    fw_dir = ROMFS / FIRMWARE
    if fw_dir.exists():
        shutil.rmtree(fw_dir)
    titles, total_add, total_cpd = [], 0, 0
    fades = {p.stem.upper(): p for p in FADE_DIR.glob("*.ips")}
    for tid, rels in archives().items():
        bid = build_id(tid)
        entry = {"title": tid, "name": NAMES[tid], "build_id": bid, "files": []}
        for rel in rels:
            orig_file = original(tid, rel)
            res_file = (BUNDLE / "atmosphere" / "contents" / tid / "romfs" / rel).read_bytes()
            orig, res = yaz0(orig_file), yaz0(res_file)
            ops = make_ops(orig, res)
            cpd = serialize(ops, len(orig), len(res))
            dest = fw_dir / tid / (Path(rel).name + ".cpd")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(cpd)
            add = sum(len(op[1]) for op in ops if op[0] == "add")
            total_add += add
            total_cpd += len(cpd)
            entry["files"].append({
                "path": "/" + rel, "size": len(orig_file), "sha256": hashlib.sha256(orig_file).hexdigest(),
                "result_size": len(res), "result_sha256": hashlib.sha256(res).hexdigest(),
                "align": sarc_alignment(res), "delta": f"{FIRMWARE}/{tid}/{dest.name}"})
            print(f"  {tid} {rel:28} {len(orig):>9,} -> {len(res):>9,}  ops {len(ops):>5}  inserted {add:>9,}  "
                  f"delta {len(cpd):>8,}", flush=True)
        if bid in fades:
            ips = fw_dir / "exefs" / f"{bid}.ips"
            ips.parent.mkdir(parents=True, exist_ok=True)
            ips.write_bytes(fades[bid].read_bytes())
            entry["fade"] = {"file": f"{FIRMWARE}/exefs/{bid}.ips", "dest": f"{FADE_DEST}/{bid}.ips"}
        titles.append(entry)
    unused = sorted(set(fades) - {t["build_id"] for t in titles})
    if unused:
        raise SystemExit(f"fade patches for programs without archives: {unused}")
    font_src = ROOT / "build" / "font" / FONT_SOURCE
    if not font_src.exists():
        raise SystemExit(f"{font_src.relative_to(ROOT)} missing")
    (ROMFS / "font").mkdir(parents=True, exist_ok=True)
    for old in (ROMFS / "font").glob("*.ttf"):
        if old.name != FONT_SOURCE:
            old.unlink()
    shutil.copyfile(font_src, ROMFS / "font" / FONT_SOURCE)
    # the SIL Open Font License travels with every copy of the font (the app shows where it is: Credits page)
    shutil.copyfile(ROOT / "fonts" / "OFL.txt", ROMFS / "font" / "OFL.txt")
    data = {"format": 2, "firmware": FIRMWARE, "titles": titles,
            "font": {"file": f"font/{FONT_SOURCE}", "sha256": hashlib.sha256(font_src.read_bytes()).hexdigest()}}
    OUT.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8", newline="\n")
    n = sum(len(t["files"]) for t in titles)
    print(f"{OUT.relative_to(ROOT)}: {len(titles)} programs, {n} archives, {len(fades)} fade patches, font; "
          f"inserted {total_add:,} bytes, deltas {total_cpd:,} bytes ({time.monotonic() - t0:.0f} s)")
    verify()


def verify() -> None:
    data = json.loads(OUT.read_text(encoding="utf-8"))
    if data.get("format") != 2:
        raise SystemExit(f"{OUT.relative_to(ROOT)} is format {data.get('format')}: run `build`")
    bad, checked, hits_total = [], 0, 0
    for t in data["titles"]:
        for f in t["files"]:
            rel = f["path"].lstrip("/")
            orig_file = original(t["title"], rel)
            if hashlib.sha256(orig_file).hexdigest() != f["sha256"]:
                bad.append(f"{t['title']}{f['path']}: original hash")
                continue
            orig = yaz0(orig_file)
            res, adds = apply_delta(orig, (ROMFS / f["delta"]).read_bytes())
            want = yaz0((BUNDLE / "atmosphere" / "contents" / t["title"] / "romfs" / rel).read_bytes())
            if res != want or hashlib.sha256(res).hexdigest() != f["result_sha256"] or len(res) != f["result_size"]:
                bad.append(f"{t['title']}{f['path']}: result differs from the bundle")
            if f["align"] != sarc_alignment(res):
                bad.append(f"{t['title']}{f['path']}: alignment")
            hits = audit(orig, adds)
            if hits:
                hits_total += len(hits)
                bad.append(f"{t['title']}{f['path']}: {len(hits)} inserted windows found in the original")
            checked += 1
        if "fade" in t:
            if (ROMFS / t["fade"]["file"]).read_bytes() != (FADE_DIR / f"{t['build_id']}.ips").read_bytes():
                bad.append(f"{t['title']}: fade patch differs")
    font = ROMFS / data["font"]["file"]
    if hashlib.sha256(font.read_bytes()).hexdigest() != data["font"]["sha256"]:
        bad.append("font hash")
    ofl = ROMFS / "font" / "OFL.txt"
    if not ofl.exists() or ofl.read_bytes() != (ROOT / "fonts" / "OFL.txt").read_bytes():
        bad.append("font/OFL.txt missing or not fonts/OFL.txt: the font's licence must ship with it")
    print(f"verify: {checked} archives rebuilt from original + delta and compared with the bundle; audit hits "
          f"{hits_total}")
    bad += verify_parts_index()
    if bad:
        print("FAIL:\n  " + "\n  ".join(bad))
        sys.exit(1)
    print("OK: every delta rebuilds the bundle's archive exactly, and inserted data holds no stretch of the originals; "
          "the parts carry no animation data")


# ---------------------------------------------------------------- the parts-only install (stage 5)

def strip_notes(obj):
    """Our notes ("_about", "_retarget", ...) out of a JSON value, at every level: the installer's JSON readers don't
    expect them."""
    if isinstance(obj, dict):
        return {k: strip_notes(v) for k, v in obj.items() if not k.startswith("_")}
    if isinstance(obj, list):
        return [strip_notes(v) for v in obj]
    return obj


def has_notes(obj) -> bool:
    if isinstance(obj, dict):
        return any(k.startswith("_") or has_notes(v) for k, v in obj.items())
    if isinstance(obj, list):
        return any(has_notes(v) for v in obj)
    return False


def json_bytes(obj) -> bytes:
    return (json.dumps(obj, indent=1, ensure_ascii=True) + "\n").encode("ascii")


def export_parts() -> None:
    """romfs:/clearpane/parts/: per part the files of build/theme/<part>/ (info.json, layout.json and home's
    common.json without "Anims", image.dds, the applet icons) and the edit lists from src/themes/<part>/."""
    if PARTS_DIR.exists():
        shutil.rmtree(PARTS_DIR)
    index = {"format": 1, "parts": []}
    for part, (name, tid, archive) in PARTS.items():
        theme = ROOT / "build" / "theme" / part
        if not (theme / "info.json").exists():
            raise SystemExit(f"{theme.relative_to(ROOT)} missing: run `make bundle` (it builds every part)")
        out = PARTS_DIR / part
        out.mkdir(parents=True)
        files, dropped = {}, 0
        for f in sorted(theme.iterdir()):
            if f.suffix == ".json":
                data = json.loads(f.read_text(encoding="utf-8"))
                if f.name in ("layout.json", "common.json"):
                    dropped += len(data.pop("Anims", None) or [])  # whole animations: Nintendo's keyframes
                raw = json_bytes(strip_notes(data))
            elif f.suffix == ".dds":
                raw = f.read_bytes()
            else:
                raise SystemExit(f"{f.relative_to(ROOT)}: a file a theme part doesn't have")
            (out / f.name).write_bytes(raw)
            files[f.name] = hashlib.sha256(raw).hexdigest()
        entry = {"part": part, "name": name, "title": tid, "archive": archive, "files": files}
        for key, src_name in (("anims", "anims.json"), ("common_anims", "common.anims.json")):
            src = ROOT / "src" / "themes" / part / src_name
            if src.exists():
                raw = json_bytes(strip_notes(json.loads(src.read_text(encoding="utf-8"))))
                (out / src_name).write_bytes(raw)
                entry[key] = {"file": src_name, "sha256": hashlib.sha256(raw).hexdigest()}
        index["parts"].append(entry)
        size = sum((out / n).stat().st_size for n in files)
        index["font"] = {"file": f"font/{FONT_SOURCE}", "sha256": hashlib.sha256((ROMFS / "font" / FONT_SOURCE).read_bytes()).hexdigest()}
        print(f"  {part:5} {name:14} {len(files):2} files, {size:>9,} bytes; {dropped} whole animations left out"
              f"{'; edit lists: ' + ', '.join(entry[k]['file'] for k in ('anims', 'common_anims') if k in entry) if 'anims' in entry else ''}")
    PARTS_INDEX.write_bytes(json_bytes(index))
    total = sum(p.stat().st_size for p in PARTS_DIR.rglob("*") if p.is_file())
    print(f"{PARTS_DIR.relative_to(ROOT)}: {len(index['parts'])} parts, {total:,} bytes")


def verify_parts_index() -> list[str]:
    """The parts in the fork: every listed file there with its hash, nothing unlisted, no animation data (no "Anims"
    and no FLAN bytes), no notes."""
    bad = []
    if not PARTS_INDEX.exists():
        return [f"{PARTS_INDEX.relative_to(ROOT)} missing: run `patchset.py parts`"]
    index = json.loads(PARTS_INDEX.read_text(encoding="utf-8"))
    listed = {PARTS_INDEX}
    for e in index["parts"]:
        names = dict(e["files"])
        for key in ("anims", "common_anims"):
            if key in e:
                names[e[key]["file"]] = e[key]["sha256"]
        for n, want in names.items():
            p = PARTS_DIR / e["part"] / n
            listed.add(p)
            raw = p.read_bytes() if p.exists() else b""
            if hashlib.sha256(raw).hexdigest() != want:
                bad.append(f"parts/{e['part']}/{n}: missing or not the listed file")
            elif n.endswith(".json") and (b"FLAN" in raw or b'"Anims"' in raw or has_notes(json.loads(raw))):
                bad.append(f"parts/{e['part']}/{n}: carries animation data or notes")
            elif n.endswith(".dds") and raw[:4] != b"DDS ":
                bad.append(f"parts/{e['part']}/{n}: not a DDS image")
    extra = sorted(str(p.relative_to(PARTS_DIR)) for p in PARTS_DIR.rglob("*") if p.is_file() and p not in listed)
    if extra:
        bad.append(f"files in parts/ that the index doesn't list: {extra}")
    font = ROMFS / index.get("font", {}).get("file", "missing")
    if not font.is_file() or hashlib.sha256(font.read_bytes()).hexdigest() != index["font"]["sha256"]:
        bad.append("parts.json: the font entry doesn't match the font in the RomFS")
    print(f"parts: {len(index['parts'])} parts, {len(listed) - 1} files checked against parts.json")
    return bad


def check_parts() -> None:
    """Models Clearpane's parts-only install on this PC and compares the result with the bundle."""
    from anim_patch import KINDS, freeze, retarget
    from build_theme import SYSDATA, nx, stage_sysdata
    stage_sysdata()
    index = json.loads(PARTS_INDEX.read_text(encoding="utf-8"))
    if PARTS_CHECK.exists():
        shutil.rmtree(PARTS_CHECK)
    bad, same = [], 0
    for e in index["parts"]:
        part, src = e["part"], PARTS_DIR / e["part"]
        work = PARTS_CHECK / part
        theme = work / "theme"
        theme.mkdir(parents=True)
        for n in e["files"]:
            shutil.copyfile(src / n, theme / n)
        nxtheme, applied = work / f"{part}.nxtheme", work / "apply"
        nx("pack", str(theme), str(nxtheme))
        nx("apply", str(nxtheme), str(SYSDATA), str(applied))
        targets = [(e["archive"], e.get("anims"))]
        if "common.json" in e["files"]:
            targets.append(("common.szs", e.get("common_anims")))
        for archive, edits in targets:
            built = applied / e["title"] / archive
            if not built.exists():
                bad.append(f"{part}: NxThemeTool made no {archive}")
                continue
            d = bytearray(yaz0(built.read_bytes()))
            ranges = sarc_ranges(bytes(d))
            if edits:
                spec = json.loads((src / edits["file"]).read_text(encoding="utf-8"))
                for t in spec.get("Tracks", []):
                    value = [float(v) for v in t["value"]] if isinstance(t["value"], list) else float(t["value"])
                    n = freeze(d, ranges[t["anim"]][0], t["pane"], t["tag"], t["target"], value,
                               KINDS[t.get("kind", "pane")])
                    if not n:
                        bad.append(f"{part} {archive}: {t['anim']} has no {t['pane']} {t['tag']} [{t['target']}]")
                for m in spec.get("Retarget", []):
                    done = retarget(d, ranges[m["anim"]][0], m.get("rename", {}), m.get("group"))
                    if len(done) != len(m.get("rename", {})) + (1 if m.get("group") else 0):
                        bad.append(f"{part} {archive}: {m['anim']} retarget incomplete ({done})")
            want = yaz0((BUNDLE / "atmosphere" / "contents" / e["title"] / "romfs" / "lyt" / archive).read_bytes())
            if bytes(d) == want:
                same += 1
                print(f"  {part:5} {archive:18} the same as the bundle's ({len(want):,} bytes decompressed)")
                continue
            a, b = sarc_ranges(bytes(d)), sarc_ranges(want)
            inner = sorted(n for n in set(a) | set(b)
                           if n not in a or n not in b or d[a[n][0]:a[n][1]] != want[b[n][0]:b[n][1]])
            bad.append(f"{part} {archive}: differs from the bundle's in {len(inner)} files: {inner[:10]}")
    print(f"parts-check: {same} archives the same as the bundle's")
    if bad:
        print("FAIL:\n  " + "\n  ".join(bad))
        sys.exit(1)
    print("OK: the parts without animations plus the edit lists rebuild the bundle's theme-part archives exactly")


def main() -> None:
    args = sys.argv[1:]
    if args[:1] == ["originals"]:
        data = originals_json()
        text = json.dumps(data, indent=1) + "\n"
        if "--check" in args:
            same = OUT.exists() and OUT.read_text(encoding="utf-8") == text
            print(f"{OUT.relative_to(ROOT)}: {'up to date' if same else 'DIFFERENT from this PC'}")
            sys.exit(0 if same else 1)
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(text, encoding="utf-8", newline="\n")
        print(f"{OUT.relative_to(ROOT)}: {len(data['titles'])} programs, "
              f"{sum(len(t['files']) for t in data['titles'])} files")
    elif args[:1] == ["build"]:
        build()
    elif args[:1] == ["verify"]:
        verify()
    elif args[:1] == ["parts"]:
        export_parts()
        bad = verify_parts_index()
        if bad:
            raise SystemExit("FAIL:\n  " + "\n  ".join(bad))
        check_parts()
    elif args[:1] == ["parts-check"]:
        check_parts()
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
