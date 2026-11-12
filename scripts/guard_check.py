"""Checks on Clearpane's boot guard (release stage 4, design/proposals/BootGuard.md) over FTP.

  status     STAT listings only (no data transfers): the module's files, the guard list, the test switch, the boot log,
             and every stored set with its file count
  log        fetches SD:/config/clearpane/guard.log (the last boot's report) to build/guard/ and prints it
  list       fetches the active guard list and checks it against the last fetched install record
             (build/bundle/installed-record.json, `clearpane_check.py record`) and the firmware's version hash in the
             bundle: header, hash, firmware, the archives and the HOME Menu's version_hash.bin, the end line
  report     fetches the test app's SD:/clearpane-guardtest/report.txt to build/guard/ and prints it; exit code 1
             unless every scenario passed
  test-on    creates the test switch SD:/config/clearpane/guard-test-mismatch: at every restart the guard then acts as
             if the firmware were different (the theme goes aside); Clearpane 0.5.0 also sees firmware "test"
  test-off   deletes it (the next restart brings the theme back)
  flag-off   renames the module's flags/boot2.flag to boot2.flag.off (stage 5 check of the "switched off" lines; the
             guard doesn't start at a boot while it's off)
  flag-on    renames it back

Usage: python -I scripts/guard_check.py status|log|list|report|test-on|test-off|flag-off|flag-on [--wait SECONDS]
"""
import ftplib
import io
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from console_inventory import walk  # noqa: E402
from deploy import ROOT, ensure_dirs, settings  # noqa: E402
from deploy_font import connect  # noqa: E402
from pull_screenshot import Ftp  # noqa: E402

OUT = ROOT / "build" / "guard"
MODULE_DIR = "/atmosphere/contents/00FF007468656D65"
GUARD_DIR = "/config/clearpane"
LIST = f"{GUARD_DIR}/guard.txt"
LOG = f"{GUARD_DIR}/guard.log"
SWITCH = f"{GUARD_DIR}/guard-test-mismatch"
SETS = f"{GUARD_DIR}/sets"
REPORT = "/clearpane-guardtest/report.txt"
RECORD = ROOT / "build" / "bundle" / "installed-record.json"
VERSION_HASH = ROOT / "build" / "bundle" / "Clearpane-SD" / "atmosphere" / "contents" / "0100000000001000" / "version_hash.bin"
TEST_HASH = "clearpanetest"  # ThemeSysmodule/source/guard.h GUARD_TEST_HASH: the firmware the test switch pretends to run


def names(f: Ftp, path: str) -> dict[str, tuple[bool, int]]:
    return {n: (d, s) for n, d, s in f.ls(path) if n not in (".", "..")}


def status() -> bool:
    f = Ftp(settings())
    try:
        mod = names(f, MODULE_DIR)
        flags = names(f, MODULE_DIR + "/flags")
        cp = names(f, GUARD_DIR)
        sets = {}
        for n, (d, _) in names(f, SETS).items():
            if d:
                files = {}
                walk(f, f"{SETS}/{n}", files)
                sets[n] = files
    finally:
        f.quit()
    print("boot module (" + MODULE_DIR + "):")
    for n in ("exefs.nsp", "toolbox.json"):
        print(f"  {n}: " + (f"{mod[n][1]:,} bytes" if n in mod else "missing"))
    print("  flags/boot2.flag: " + ("present" if "boot2.flag" in flags else "missing (the module won't start)"))
    print(f"guard list ({LIST}): " + (f"active, {cp['guard.txt'][1]:,} bytes" if "guard.txt" in cp else "not active"))
    print("test switch: " + ("ON (the theme goes aside at every restart)" if "guard-test-mismatch" in cp else "off"))
    print("boot log: " + (f"{cp['guard.log'][1]:,} bytes" if "guard.log" in cp else "none yet"))
    print(f"stored sets: {len(sets) or 'none'}")
    for n, files in sorted(sets.items()):
        listed = f"{SETS}/{n}/guard.txt" in files
        print(f"  {n[:12]}...: {len(files) - listed} files, {sum(files.values()):,} bytes, list "
              + ("there" if listed else "missing"))
    return True


def fetch(path: str, wait: float) -> bytes:
    deadline = time.monotonic() + max(wait, 60)
    while True:
        f = Ftp(settings())
        try:
            return f.get(path)
        except RuntimeError as e:
            if "SIZE" in str(e):
                raise SystemExit(f"{path} isn't on the console ({e})") from None
            if time.monotonic() > deadline:
                raise
            print(f"  {e}; retrying", flush=True)
            time.sleep(20)
        finally:
            f.quit()


def save(name: str, data: bytes) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / f"{name}-{time.strftime('%Y%m%d-%H%M%S')}.txt"
    p.write_bytes(data)
    return p


def log(wait: float) -> bool:
    data = fetch(LOG, wait)
    p = save("guard-log", data)
    print(data.decode("utf-8", "replace").rstrip())
    print(f"\n-> {p.relative_to(ROOT)}")
    return True


def report(wait: float) -> bool:
    data = fetch(REPORT, wait)
    p = save("guard-report", data)
    text = data.decode("utf-8", "replace")
    print(text.rstrip())
    print(f"\n-> {p.relative_to(ROOT)}")
    m = re.search(r"Done: (\d+) passed, (\d+) failed\.", text)
    return bool(m) and int(m.group(1)) > 0 and m.group(2) == "0"


def check_list(wait: float) -> bool:
    """The active list against the record's install for its firmware (record formats 1-3; stage 5: one install per
    firmware, and under the test switch a list made for firmware "test")."""
    data = fetch(LIST, wait)
    p = save("guard-list", data)
    lines = data.decode("ascii").split("\n")
    rec = json.loads(RECORD.read_text(encoding="utf-8"))
    list_hash = lines[1][5:] if len(lines) > 1 and lines[1].startswith("hash ") else ""
    list_fw = lines[2][9:] if len(lines) > 2 and lines[2].startswith("firmware ") else ""
    if rec.get("format") == 3:
        found = [e for e in rec["installs"] if (e.get("hash") or "").lower() == list_hash.lower()]
        inst = found[0] if found else {"firmware": None, "files": []}
    else:
        inst = {"firmware": rec.get("firmware"), "files": rec.get("files", [])}
    want_paths = [e["path"][len("sdmc:"):] for e in inst["files"]
                  if re.search(r"/atmosphere/contents/[0-9A-Fa-f]{16}/romfs/.*\.szs$", e["path"])
                  or e["path"].endswith("/0100000000001000/version_hash.bin")]
    # the firmware's version hash; the test switch's stamp for a list made under it
    want_hash = TEST_HASH if list_fw == "test" else VERSION_HASH.read_bytes().split(b"\0")[0].decode("ascii")
    ok = True

    def expect(cond: bool, what: str) -> None:
        nonlocal ok
        print(("ok    " if cond else "WRONG ") + what)
        ok &= cond

    expect(lines[:1] == ["clearpane-guard 1"], "header line")
    expect(list_hash == want_hash, f"hash line = {'the test switch stamp' if list_fw == 'test' else 'the firmware version hash'} ({want_hash[:12]}...)")
    expect(list_fw == inst["firmware"], f"firmware line = the record's install for that hash ({inst['firmware']})")
    paths = lines[3:]
    while paths and paths[-1] == "":
        paths.pop()
    expect(bool(paths) and paths[-1] == "end", "end line")
    paths = paths[:-1]
    archives = sum(1 for q in want_paths if q.endswith(".szs"))
    expect(sorted(paths) == sorted(want_paths), f"{len(paths)} paths = the record's {archives} archives and "
           f"{len(want_paths) - archives} version_hash.bin")
    expect(len(set(paths)) == len(paths), "no path twice")
    expect(data.count(b"\r") == 0, "LF line ends")
    print(f"-> {p.relative_to(ROOT)}")
    return ok


def switch(on: bool, wait: float) -> bool:
    cfg = settings()
    if on:
        ftp = connect(cfg, wait)
        try:
            ensure_dirs(ftp, SWITCH)
            ftp.storbinary(f"STOR {SWITCH}", io.BytesIO(b""))
        finally:
            try:
                ftp.quit()
            except (ftplib.Error, OSError, EOFError):
                ftp.close()
        print(f"test switch on ({SWITCH}): at the next restart the guard moves the theme aside")
    else:
        f = Ftp(cfg)
        try:
            r = f.cmd(f"DELE {SWITCH}")
        finally:
            f.quit()
        print("test switch off: the next restart brings the theme back" if r.startswith("250")
              else f"no test switch to delete ({r.strip()})")
    return True


def flag(on: bool) -> bool:
    """Renames the module's boot2.flag away (off) or back (on); atmosphere starts the module only while it's there."""
    flag_path = f"{MODULE_DIR}/flags/boot2.flag"
    src, dst = (flag_path + ".off", flag_path) if on else (flag_path, flag_path + ".off")
    f = Ftp(settings())
    try:
        r = f.cmd(f"RNFR {src}")
        r = f.cmd(f"RNTO {dst}") if r.startswith("350") else r
        names = {n for n, d, _ in f.ls(f"{MODULE_DIR}/flags") if not d}
    finally:
        f.quit()
    ok = r.startswith("250") and Path(dst).name in names and Path(src).name not in names
    print(f"{src} -> {dst}: {r.strip()}; flags/ now holds {sorted(names)}")
    if ok and not on:
        print("the boot guard is switched off: open Clearpane fresh (its page reads the files when it starts), then flag-on")
    return ok


def main() -> None:
    args = sys.argv[1:]
    wait = 60.0
    if "--wait" in args:
        k = args.index("--wait")
        wait = float(args[k + 1])
        del args[k:k + 2]
    cmds = {"status": status, "log": lambda: log(wait), "list": lambda: check_list(wait),
            "report": lambda: report(wait), "test-on": lambda: switch(True, wait), "test-off": lambda: switch(False, wait),
            "flag-off": lambda: flag(False), "flag-on": lambda: flag(True)}
    if len(args) != 1 or args[0] not in cmds:
        raise SystemExit(__doc__)
    sys.exit(0 if cmds[args[0]]() else 1)


if __name__ == "__main__":
    main()
