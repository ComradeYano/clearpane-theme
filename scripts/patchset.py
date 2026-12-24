"""Patch sets for the installer fork (installer/, Clearpane; design/proposals/Release.md).

A patch set turns Nintendo's original archives on the console into the theme's archives without carrying Nintendo's
bytes: per archive and style (dark, light), a delta of COPY (from the original, decompressed), ADD (our bytes) and FILL
(one byte repeated) operations, plus the original's and the result's hashes. Everything is written into the fork's RomFS
under installer/SwitchThemesNX/romfs/clearpane/:
  <firmware>.json                 programs, build IDs, archives (original size + SHA-256; for each style the size +
                                  SHA-256 of the decompressed result, the Yaz0 alignment field, the delta's file), fade
                                  patches, font
  <firmware>/<title>/<name>.cpd   one delta per archive (see DELTA FORMAT): the dark style's
  <firmware>/light/<title>/<name>.cpd   the light style's
  <firmware>/exefs/<build id>.ips the fade patches (our code, build/out/exefs/clearpane_fade; one set for both styles)
  font/<file>.ttf                 the font (Inter, OFL), converted to the system format on the console
  parts/parts.json, parts/<part>/, parts/light/<part>/   the seven theme parts for the parts-only install on firmware
                                  without a patch set (stage 5), in both styles: our layout JSON without whole
                                  animations, the backgrounds and icons, and the animation edit lists (anims.json)
                                  Clearpane applies to the console's own animations

Sources (on this PC only, never committed): the private bundles (`make bundles`: their manifests and files are the
results, one bundle per style), the originals extracted from the console's NCAs (build/applets/<title>/romfs/lyt/), the
programs' ExeFS `main` (build/exefs/<title>/main) for the build IDs.

DELTA FORMAT (.cpd): "CPDZ", u32 length of the raw delta, then the raw delta compressed with zlib. Raw delta: "CPD1",
u32 original size, u32 result size (both decompressed), then operations until 0x00:
  0x01 COPY  u32 offset in the original, u32 length
  0x02 ADD   u32 length, that many bytes
  0x03 FILL  u8 value, u32 length
All numbers little-endian. The result's Yaz0 header field at 8-11 is the archive's alignment (as SARC::Pack in the
installer computes it), so the console's compressor reproduces what the stock installer writes.

The archives are worked on side by side (WORKERS processes); every command covers both styles, whatever STYLE says.

Commands:
  python -I scripts/patchset.py build                  deltas + JSON (format 3), `verify` without the parts, `expected`.
                                                        Both bundles must be made from the sources as they are now
  python -I scripts/patchset.py verify                 re-applies every delta with an independent reader, checks the
                                                        results against the bundles and audits that inserted data holds
                                                        no stretch of Nintendo's bytes (40+ bytes found in the original);
                                                        checks the parts' index, hashes and that they carry no animation
  python -I scripts/patchset.py expected               build/bundle/expected-szs.json: size and SHA-256 of every archive
                                                        as Clearpane compresses it on the console, for
                                                        clearpane_check.py (private: not part of the RomFS)
  python -I scripts/patchset.py parts                  exports the parts from build/theme/ and build/light/theme/ (`make
                                                        bundle` builds them), then `parts-check`
  python -I scripts/patchset.py parts-check            the parts-only install modelled on this PC: each part without
                                                        animations applied by NxThemeTool to build/sysdata, then the
                                                        edit lists applied in place (as Clearpane does on the console);
                                                        every archive must equal the bundle's, which has whole animations
                                                        (Settings' restart note, notes.json, is put in first: only the
                                                        full install has it)
"""
import contextlib
import hashlib
import io
import json
import re
import shutil
import struct
import subprocess
import sys
import time
import traceback
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bundle  # noqa: E402
import nso  # noqa: E402
import style  # noqa: E402
from anim_patch import sarc_ranges  # noqa: E402
from bflan_dump import yaz0  # noqa: E402
ROOT = Path(__file__).resolve().parent.parent
FIRMWARE = "21.0.0"
STYLES = style.STYLES  # dark, light: what the app reads
WORKERS = 8            # archives or parts worked on at the same time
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
EXPECTED = ROOT / "build" / "bundle" / "expected-szs.json"
K, STEP, MIN_COPY, CANDIDATES = 16, 4, 16, 8   # matcher: key length, index step, shortest copy, candidates per key
AUDIT_WINDOW, AUDIT_STEP = 32, 8                 # audit finds shared runs of 40+ bytes (window + step)


# ---------------------------------------------------------------- inputs

def style_dir(st: str) -> str:
    """Where a style's files are under the firmware's folder and under parts/: dark at the top, as before 1.1.0"""
    return "" if st == "dark" else f"{st}/"


def archives() -> dict[str, list[str]]:
    """{title: its archives}, which both styles' bundles must agree on"""
    found = {}
    for st in STYLES:
        files: dict[str, list[str]] = {}
        for f in bundle.manifest(st)["files"]:
            m = PART.match(f["path"])
            if m:
                files.setdefault(m.group(1), []).append(m.group(2))
        for tid in files:
            if tid not in NAMES:
                raise SystemExit(f"no name for title {tid}: add it to NAMES")
            files[tid].sort(key=str.lower)
        found[st] = dict(sorted(files.items()))
    first = found[STYLES[0]]
    for st in STYLES[1:]:
        if found[st] != first:
            odd = sorted({(t, r) for t, rs in first.items() for r in rs} ^ {(t, r) for t, rs in found[st].items() for r in rs})
            raise SystemExit(f"the styles' bundles hold different archives: {odd[:8]}")
    return first


def check_bundles() -> None:
    """Both bundles are for this firmware and made from the theme's files as they are now"""
    now = bundle.sources()
    for st in STYLES:
        m = bundle.manifest(st)
        if m["firmware"] != FIRMWARE or m.get("style") != st or m.get("sources") != now:
            raise SystemExit(f"the {st} bundle ({m['firmware']}, built {m['built']}) isn't made from the theme as it is now: "
                             f"run `make bundle STYLE={st}`")


def result(st: str, tid: str, rel: str) -> bytes:
    """A style's finished archive, from its bundle"""
    return (bundle.tree(st) / "atmosphere" / "contents" / tid / "romfs" / rel).read_bytes()


def logged(work, *args):
    """work(*args) in a worker process: (what it returned, what it printed, its error or an empty string)"""
    log = io.StringIO()
    try:
        with contextlib.redirect_stdout(log):
            return work(*args), log.getvalue(), ""
    except SystemExit as e:
        return None, log.getvalue(), str(e.code or "stopped")
    except Exception:
        return None, log.getvalue(), traceback.format_exc()


def side_by_side(work, jobs: list[tuple], size=None) -> list:
    """work(*job) for every job, WORKERS at a time (the largest first, by size(*job)); prints each one's log in the
    jobs' order and stops if any failed. Returns their results in that order."""
    order = sorted(range(len(jobs)), key=lambda k: -size(*jobs[k])) if size else range(len(jobs))
    out, failed = [], []
    with ProcessPoolExecutor(min(WORKERS, len(jobs))) as pool:
        running = {k: pool.submit(logged, work, *jobs[k]) for k in order}
        for k, job in enumerate(jobs):
            value, log, error = running[k].result()
            print(log, end="", flush=True)
            if error:
                failed.append(f"{' '.join(str(j) for j in job)}: {error}")
            out.append(value)
    if failed:
        raise SystemExit("\n".join(failed))
    return out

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


def make_ops(orig: bytes, res: bytes, idx: dict) -> list:
    """Whole-archive delta. Inner files identical to an original file of the same name are one COPY; the rest (the
    archive's tables, changed files, padding) go through the matcher against the whole original."""
    o, r = sarc_ranges(orig), sarc_ranges(res)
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


def windows(orig: bytes) -> set[bytes]:
    return {orig[q:q + AUDIT_WINDOW] for q in range(0, len(orig) - AUDIT_WINDOW + 1, AUDIT_STEP)}


def audit(seen: set[bytes], adds: list[bytes]) -> list[tuple[int, int]]:
    """(chunk, offset) of inserted windows also found in the original (seen: its windows(), sampled every AUDIT_STEP:
    catches shared runs of AUDIT_WINDOW + AUDIT_STEP bytes and more). Windows that repeat with a period of 16 or less
    (padding, flat texture blocks) carry no content and are skipped."""
    w = AUDIT_WINDOW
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

def delta_one(tid: str, rel: str) -> tuple[dict, dict[str, bytes], int]:
    """One archive in every style: its entry in the set, the deltas by their path in the RomFS, the bytes inserted"""
    orig_file = original(tid, rel)
    orig = yaz0(orig_file)
    idx = build_index(orig)
    entry = {"path": "/" + rel, "size": len(orig_file), "sha256": bundle.sha(orig_file)}
    deltas, inserted, line = {}, 0, f"  {tid} {rel:24} {len(orig):>9,}"
    for st in STYLES:
        res = yaz0(result(st, tid, rel))
        ops = make_ops(orig, res, idx)
        where = f"{FIRMWARE}/{style_dir(st)}{tid}/{Path(rel).name}.cpd"
        deltas[where] = serialize(ops, len(orig), len(res))
        entry[st] = {"result_size": len(res), "result_sha256": bundle.sha(res), "align": sarc_alignment(res), "delta": where}
        add = sum(len(op[1]) for op in ops if op[0] == "add")
        inserted += add
        line += f"  {st}: ops {len(ops):>5}, inserted {add:>9,}, delta {len(deltas[where]):>8,}"
    print(line)
    return entry, deltas, inserted


def original_size(tid: str, rel: str) -> int:
    return len(original(tid, rel))


def build() -> None:
    t0 = time.monotonic()
    check_bundles()
    listed = archives()
    jobs = [(tid, rel) for tid, rels in listed.items() for rel in rels]
    done = dict(zip(jobs, side_by_side(delta_one, jobs, original_size)))
    fw_dir = ROMFS / FIRMWARE
    if fw_dir.exists():
        shutil.rmtree(fw_dir)
    titles, total_add, total_cpd = [], 0, 0
    fades = {p.stem.upper(): p for p in FADE_DIR.glob("*.ips")}
    for tid, rels in listed.items():
        bid = build_id(tid)
        entry = {"title": tid, "name": NAMES[tid], "build_id": bid, "files": []}
        for rel in rels:
            f, deltas, inserted = done[(tid, rel)]
            for where, cpd in deltas.items():
                dest = ROMFS / where
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(cpd)
                total_cpd += len(cpd)
            total_add += inserted
            entry["files"].append(f)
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
    data = {"format": 3, "firmware": FIRMWARE, "titles": titles,
            "font": {"file": f"font/{FONT_SOURCE}", "sha256": bundle.sha(font_src.read_bytes())}}
    OUT.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{OUT.relative_to(ROOT)}: {len(titles)} programs, {len(jobs)} archives in {len(STYLES)} styles, {len(fades)} fade "
          f"patches, font; inserted {total_add:,} bytes, deltas {total_cpd:,} bytes ({time.monotonic() - t0:.0f} s)")
    verify(parts=False)  # `parts` writes and checks those next
    expected()


def load_set() -> dict:
    data = json.loads(OUT.read_text(encoding="utf-8"))
    if data.get("format") != 3:
        raise SystemExit(f"{OUT.relative_to(ROOT)} is format {data.get('format')}: run `build`")
    return data


def verify_one(tid: str, f: dict) -> tuple[int, int, list[str]]:
    """One archive in every style, rebuilt from the original by an independent reader and compared with the bundle's:
    (rebuilt, audit hits, findings)"""
    rel, name, rebuilt, hits, bad = f["path"].lstrip("/"), f"{tid}{f['path']}", 0, 0, []
    orig_file = original(tid, rel)
    if bundle.sha(orig_file) != f["sha256"] or len(orig_file) != f["size"]:
        return 0, 0, [f"{name}: the original isn't the one the set names"]
    orig = yaz0(orig_file)
    seen = windows(orig)
    for st in STYLES:
        s = f[st]
        res, adds = apply_delta(orig, (ROMFS / s["delta"]).read_bytes())
        if res != yaz0(result(st, tid, rel)) or bundle.sha(res) != s["result_sha256"] or len(res) != s["result_size"]:
            bad.append(f"{name} ({st}): result differs from the bundle")
        if s["align"] != sarc_alignment(res):
            bad.append(f"{name} ({st}): alignment")
        found = audit(seen, adds)
        if found:
            hits += len(found)
            bad.append(f"{name} ({st}): {len(found)} inserted windows found in the original")
        rebuilt += 1
    return rebuilt, hits, bad


def verify(parts: bool = True) -> None:
    data = load_set()
    jobs = [(t["title"], f) for t in data["titles"] for f in t["files"]]
    done = side_by_side(verify_one, jobs, lambda tid, f: f["size"])
    bad = [b for _, _, found in done for b in found]
    # the whole theme is in the set, and nothing else is in its folder
    in_set = {t["title"]: [f["path"].lstrip("/") for f in t["files"]] for t in data["titles"]}
    if in_set != archives():
        bad.append("the set's archives aren't the bundles'")
    used = {f[st]["delta"] for _, f in jobs for st in STYLES} | {t["fade"]["file"] for t in data["titles"] if "fade" in t}
    there = {p.relative_to(ROMFS).as_posix() for p in (ROMFS / FIRMWARE).rglob("*") if p.is_file()}
    if used != there:
        bad.append(f"files in {FIRMWARE}/ the set doesn't name, or missing ones: {sorted(used ^ there)[:8]}")
    fades = {t["build_id"] for t in data["titles"] if "fade" in t}
    if fades != {p.stem.upper() for p in FADE_DIR.glob("*.ips")}:
        bad.append("the set's fade patches aren't the built ones")
    for t in data["titles"]:
        if "fade" in t and (ROMFS / t["fade"]["file"]).read_bytes() != (FADE_DIR / f"{t['build_id']}.ips").read_bytes():
            bad.append(f"{t['title']}: fade patch differs")
    font = ROMFS / data["font"]["file"]
    if bundle.sha(font.read_bytes()) != data["font"]["sha256"]:
        bad.append("font hash")
    ofl = ROMFS / "font" / "OFL.txt"
    if not ofl.exists() or ofl.read_bytes() != (ROOT / "fonts" / "OFL.txt").read_bytes():
        bad.append("font/OFL.txt missing or not fonts/OFL.txt: the font's licence must ship with it")
    same = sum(1 for _, f in jobs if len({f[st]["result_sha256"] for st in STYLES}) == 1)
    print(f"verify: {sum(n for n, _, _ in done)} archives ({len(jobs)} in each style) rebuilt from original + delta and "
          f"compared with the bundles; audit hits {sum(h for _, h, _ in done)}; {same} the same in both styles")
    if parts:
        bad += verify_parts_index()
    if bad:
        print("FAIL:\n  " + "\n  ".join(bad))
        sys.exit(1)
    print("OK: every delta rebuilds its bundle's archive exactly, and inserted data holds no stretch of the originals"
          + ("; the parts carry no animation data" if parts else ""))


def expected() -> None:
    """build/bundle/expected-szs.json, {style: {SD path: {"size", "sha256"}}}: every archive as the app compresses it
    (scripts/installer_yaz0_size.ps1 holds the compressor). The console's install record must name the same."""
    data = load_set()
    listed = [{"key": f"{st}/{t['title']}{f['path']}", "align": f[st]["align"],
               "file": str(bundle.tree(st) / "atmosphere" / "contents" / t["title"] / "romfs" / f["path"].lstrip("/"))}
              for t in data["titles"] for f in t["files"] for st in STYLES]
    work = EXPECTED.with_suffix(".work.json")
    work.write_text(json.dumps(listed), encoding="utf-8")
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                        str(ROOT / "scripts" / "installer_yaz0_size.ps1"), "-List", str(work)], capture_output=True, text=True)
    work.unlink()
    sizes = {}
    for line in r.stdout.splitlines():
        size, digest, key = line.split(" ", 2)
        sizes[key] = {"size": int(size), "sha256": digest}
    if r.returncode or set(sizes) != {e["key"] for e in listed}:
        raise SystemExit(f"installer_yaz0_size.ps1 gave {len(sizes)} of {len(listed)} archives: {r.stderr.strip()[-400:]}")
    out = {st: {} for st in STYLES}
    for key, v in sizes.items():
        st, tid, rel = key.split("/", 2)
        out[st][f"atmosphere/contents/{tid}/romfs/{rel}"] = v
    EXPECTED.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(f"{EXPECTED.relative_to(ROOT)}: {len(sizes)} archives, {sum(v['size'] for v in sizes.values()):,} bytes as the "
          "app writes them")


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
    """romfs:/clearpane/parts/: per part and style the files of build/theme/<part>/ (build/light/theme/<part>/ for light:
    info.json, layout.json and home's common.json without "Anims", image.dds, the applet icons) and the edit lists from
    src/themes/<part>/, resolved for the style. Dark is in parts/<part>/, light in parts/light/<part>/."""
    check_bundles()
    if PARTS_DIR.exists():
        shutil.rmtree(PARTS_DIR)
    index = {"format": 2, "parts": []}
    for part, (name, tid, archive) in PARTS.items():
        entry = {"part": part, "name": name, "title": tid, "archive": archive, "styles": {}}
        for st in STYLES:
            theme = style.out("theme", part, style=st)
            if not (theme / "info.json").exists():
                raise SystemExit(f"{theme.relative_to(ROOT)} missing: run `make bundle STYLE={st}` (it builds every part)")
            where = f"{style_dir(st)}{part}"
            out = PARTS_DIR / where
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
                files[f.name] = bundle.sha(raw)
            js = {"dir": where, "files": files}
            for key, src_name in (("anims", "anims.json"), ("common_anims", "common.anims.json")):
                src = ROOT / "src" / "themes" / part / src_name
                if src.exists():
                    raw = json_bytes(strip_notes(style.load(src, st)))  # the style's colours
                    (out / src_name).write_bytes(raw)
                    js[key] = {"file": src_name, "sha256": bundle.sha(raw)}
            entry["styles"][st] = js
            lists = ", ".join(js[k]["file"] for k in ("anims", "common_anims") if k in js)
            print(f"  {part:5} {name:14} {st:5} {len(files):2} files, {sum((out / n).stat().st_size for n in files):>9,} bytes; "
                  f"{dropped} whole animations left out{f'; edit lists: {lists}' if lists else ''}")
        index["parts"].append(entry)
    index["font"] = {"file": f"font/{FONT_SOURCE}", "sha256": bundle.sha((ROMFS / "font" / FONT_SOURCE).read_bytes())}
    PARTS_INDEX.write_bytes(json_bytes(index))
    total = sum(p.stat().st_size for p in PARTS_DIR.rglob("*") if p.is_file())
    print(f"{PARTS_DIR.relative_to(ROOT)}: {len(index['parts'])} parts in {len(STYLES)} styles, {total:,} bytes")


def verify_parts_index() -> list[str]:
    """The parts in the fork: every listed file there with its hash, nothing unlisted, the same files in both styles, no
    animation data (no "Anims" and no FLAN bytes), no notes."""
    bad = []
    if not PARTS_INDEX.exists():
        return [f"{PARTS_INDEX.relative_to(ROOT)} missing: run `patchset.py parts`"]
    index = json.loads(PARTS_INDEX.read_text(encoding="utf-8"))
    if index.get("format") != 2:
        return [f"{PARTS_INDEX.relative_to(ROOT)} is format {index.get('format')}: run `patchset.py parts`"]
    if [e["part"] for e in index["parts"]] != list(PARTS):
        bad.append("parts.json doesn't list the seven parts")
    listed = {PARTS_INDEX}
    for e in index["parts"]:
        names = {}
        for st in STYLES:
            js = e["styles"][st]
            names[st] = dict(js["files"])
            for key in ("anims", "common_anims"):
                if key in js:
                    names[st][js[key]["file"]] = js[key]["sha256"]
            for n, want in names[st].items():
                p = PARTS_DIR / js["dir"] / n
                listed.add(p)
                raw = p.read_bytes() if p.exists() else b""
                if bundle.sha(raw) != want:
                    bad.append(f"parts/{js['dir']}/{n}: missing or not the listed file")
                elif n.endswith(".json") and (b"FLAN" in raw or b'"Anims"' in raw or has_notes(json.loads(raw))):
                    bad.append(f"parts/{js['dir']}/{n}: carries animation data or notes")
                elif n.endswith(".dds") and raw[:4] != b"DDS ":
                    bad.append(f"parts/{js['dir']}/{n}: not a DDS image")
        if len({frozenset(n) for n in names.values()}) != 1:
            bad.append(f"parts.json: {e['part']} hasn't the same files in both styles")
        if len({n.get("layout.json") for n in names.values()}) != len(STYLES):
            bad.append(f"parts.json: {e['part']} has the same layout in both styles")
    extra = sorted(str(p.relative_to(PARTS_DIR)) for p in PARTS_DIR.rglob("*") if p.is_file() and p not in listed)
    if extra:
        bad.append(f"files in parts/ that the index doesn't list: {extra}")
    font = ROMFS / index.get("font", {}).get("file", "missing")
    if not font.is_file() or bundle.sha(font.read_bytes()) != index["font"]["sha256"]:
        bad.append("parts.json: the font entry doesn't match the font in the RomFS")
    print(f"parts: {len(index['parts'])} parts in {len(STYLES)} styles, {len(listed) - 1} files checked against parts.json")
    return bad


def check_part(part: str, st: str, e: dict) -> tuple[int, list[str]]:
    """One part in one style as Clearpane's parts-only install builds it: (archives the same as the bundle's, findings)"""
    from anim_patch import KINDS, freeze, retarget
    from build_theme import SYSDATA, nx
    js, name, same, bad = e["styles"][st], f"{part} ({st})", 0, []
    src = PARTS_DIR / js["dir"]
    work = PARTS_CHECK / st / part
    theme = work / "theme"
    theme.mkdir(parents=True)
    for n in js["files"]:
        shutil.copyfile(src / n, theme / n)
    nxtheme, applied, stock = work / f"{part}.nxtheme", work / "apply", SYSDATA
    spec = ROOT / "src" / "themes" / part / "notes.json"
    if spec.exists():  # a note (layout_note.py) is a new pane, which a parts-only install can't add: it goes in here
        import layout_note  # first, as in the build, so everything else still has to match the bundle's byte for byte
        stock = work / "stock"
        n = layout_note.apply(SYSDATA / e["title"] / e["archive"], spec, stock / e["title"] / e["archive"], st)
        print(f"  {part:5} {st:5} {e['archive']:18} {n} note put in first: a parts-only install doesn't have it")
    nx("pack", str(theme), str(nxtheme))
    nx("apply", str(nxtheme), str(stock), str(applied))
    targets = [(e["archive"], js.get("anims"))]
    if "common.json" in js["files"]:
        targets.append(("common.szs", js.get("common_anims")))
    for archive, edits in targets:
        built = applied / e["title"] / archive
        if not built.exists():
            bad.append(f"{name}: NxThemeTool made no {archive}")
            continue
        d = bytearray(yaz0(built.read_bytes()))
        ranges = sarc_ranges(bytes(d))
        if edits:
            spec = json.loads((src / edits["file"]).read_text(encoding="utf-8"))
            for t in spec.get("Tracks", []):
                value = [float(v) for v in t["value"]] if isinstance(t["value"], list) else float(t["value"])
                n = freeze(d, ranges[t["anim"]][0], t["pane"], t["tag"], t["target"], value, KINDS[t.get("kind", "pane")])
                if not n:
                    bad.append(f"{name} {archive}: {t['anim']} has no {t['pane']} {t['tag']} [{t['target']}]")
            for m in spec.get("Retarget", []):
                done = retarget(d, ranges[m["anim"]][0], m.get("rename", {}), m.get("group"))
                if len(done) != len(m.get("rename", {})) + (1 if m.get("group") else 0):
                    bad.append(f"{name} {archive}: {m['anim']} retarget incomplete ({done})")
        want = yaz0(result(st, e["title"], f"lyt/{archive}"))
        if bytes(d) == want:
            same += 1
            print(f"  {part:5} {st:5} {archive:18} the same as the bundle's ({len(want):,} bytes decompressed)")
            continue
        a, b = sarc_ranges(bytes(d)), sarc_ranges(want)
        inner = sorted(n for n in set(a) | set(b)
                       if n not in a or n not in b or d[a[n][0]:a[n][1]] != want[b[n][0]:b[n][1]])
        bad.append(f"{name} {archive}: differs from the bundle's in {len(inner)} files: {inner[:10]}")
    return same, bad


def check_parts() -> None:
    """Models Clearpane's parts-only install on this PC, in both styles, and compares the result with the bundles."""
    from build_theme import stage_sysdata
    stage_sysdata()
    index = json.loads(PARTS_INDEX.read_text(encoding="utf-8"))
    if PARTS_CHECK.exists():
        shutil.rmtree(PARTS_CHECK)
    done = side_by_side(check_part, [(e["part"], st, e) for e in index["parts"] for st in STYLES])
    bad = [b for _, found in done for b in found]
    print(f"parts-check: {sum(n for n, _ in done)} archives the same as the bundles'")
    if bad:
        print("FAIL:\n  " + "\n  ".join(bad))
        sys.exit(1)
    print("OK: the parts without animations plus the edit lists rebuild the bundles' theme-part archives exactly")


def main() -> None:
    args = sys.argv[1:]
    if args == ["build"]:
        build()
    elif args == ["verify"]:
        verify()
    elif args == ["expected"]:
        expected()
    elif args == ["parts"]:
        export_parts()
        bad = verify_parts_index()
        if bad:
            raise SystemExit("FAIL:\n  " + "\n  ".join(bad))
        check_parts()
    elif args == ["parts-check"]:
        check_parts()
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
