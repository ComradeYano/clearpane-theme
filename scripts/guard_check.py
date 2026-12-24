"""Checks on Clearpane's boot guard (release stage 4, design/proposals/BootGuard.md; since 1.1.0 it also swaps the two
styles, LightStyle.md section 1) over FTP.

  status     STAT listings only (no data transfers): the module's files, the guard list, the test switch, the boot log,
             and every stored set (firmware hash and style) with its file count
  log        fetches SD:/config/clearpane/guard.log (the last boot's report) to build/guard/ and prints it
  list       fetches the guard's lists, the active one and each stored set's, and checks them against the last fetched
             install record (build/bundle/installed-record.json, `clearpane_check.py record`): header, hash (the active
             one's is the firmware's version hash in the bundle, a stored one's names its folder), firmware, style, the
             archives and the HOME Menu's version_hash.bin of exactly that style, the end line
  report     fetches the test app's SD:/clearpane-guardtest/report.txt to build/guard/ and prints it; exit code 1
             unless every scenario passed
  watch WHAT...  looks every few seconds until everything named has turned up (read-only: listings, and each new log or
             report fetched once), so a check at the console needs no word in between: `theme` (Clearpane's install is
             in place and the console has restarted since), `report` (a new report of the test app), `dark` / `light` (a
             new boot log made under Basic Dark / Basic Light; name one twice to wait for two: `watch light dark light`).
             Gives up after --for MINUTES (120): exit code 1
  test-on    creates the test switch SD:/config/clearpane/guard-test-mismatch: at every restart the guard then acts as
             if the firmware were different (the theme goes aside); Clearpane 0.5.0 also sees firmware "test"
  test-off   deletes it (the next restart brings the theme back)
  flag-off   renames the module's flags/boot2.flag to boot2.flag.off (stage 5 check of the "switched off" lines; the
             guard doesn't start at a boot while it's off)
  flag-on    renames it back

Usage: python -I scripts/guard_check.py status|log|list|report|test-on|test-off|flag-off|flag-on [--wait SECONDS]
       python -I scripts/guard_check.py watch theme|report|dark|light... [--for MINUTES]
"""
import ftplib
import io
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from clearpane_check import installs, read_list  # noqa: E402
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
        version, _, st = n.partition("-")
        print(f"  {version[:12]}{'...' if len(version) > 12 else ''} {st or 'dark (Clearpane 1.0.0)'}: {len(files) - listed} "
              f"files, {sum(files.values()):,} bytes, list " + ("there" if listed else "missing"))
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


def stat_line(f: Ftp, path: str) -> str:
    """A file's line in its folder's listing (size and date), "" if it isn't there. No data transfer. The test app's
    report by its size alone: a listing holds its folder open for a moment, and the app deletes that folder before every
    scenario, so a listing then would fail one."""
    folder, _, name = path.rpartition("/")
    if path == REPORT:
        r = f.cmd(f"SIZE {path}")
        return r.strip() if r.startswith("213") else ""
    for line in f.cmd(f"STAT {folder}").split("\n")[1:]:
        if line.split(None, 8)[8:] == [name]:
            return line.strip()
    return ""


def watch(want: list[str], minutes: float) -> bool:
    def say(what: str) -> None:
        print(f"{time.strftime('%H:%M:%S')} {what}", flush=True)

    left = list(want)
    marks = {"dark": b"style: dark (Basic Dark)", "light": b"style: light (Basic Light)"}  # the guard's log, guard.c
    deadline = time.monotonic() + minutes * 60
    lines, texts = {}, {}  # path -> its listing line and contents at the last look
    away = None  # None before the first answer, then whether the last look got none (off, asleep or restarting)
    say(f"waiting for: {', '.join(left)}")
    while left:
        if time.monotonic() > deadline:
            say(f"gave up after {minutes:g} minutes; still missing: {', '.join(left)}")
            return False
        try:
            f = Ftp(settings())
            try:
                started, returned = away is None, bool(away)
                if "theme" in left and {"installed.json", "guard.txt", "guard.log"} <= set(names(f, GUARD_DIR)) \
                        and "exefs.nsp" in names(f, MODULE_DIR) and "boot2.flag" in names(f, f"{MODULE_DIR}/flags"):
                    left.remove("theme")
                    say("theme: installed, and the guard has written a boot log since")
                for path, kinds in ((LOG, set(marks)), (REPORT, {"report"})):
                    if not kinds & set(left):
                        continue
                    line = stat_line(f, path)
                    # two boots can leave logs of one size and an unset date, so the text decides after a break
                    if not line or (line == lines.get(path) and not returned):
                        continue
                    data = f.get(path)
                    new = not started and data != texts.get(path)
                    lines[path], texts[path] = line, data
                    if not new:
                        continue  # what was there before the watch, or a console that only slept
                    got = next((k for k in left if k in kinds and marks.get(k, b"Done: ") in data), "")
                    if got:
                        left.remove(got)  # one of them: the same kind can be wanted again
                    name = "guard-report" if path == REPORT else "guard-log"
                    say(f"{got or 'another boot log'}: -> {save(name, data).relative_to(ROOT)}")
                    print(data.decode("utf-8", "replace").rstrip(), flush=True)
            finally:
                f.quit()
            if away:
                say("the console answers again")
            away = False
        except (OSError, EOFError, RuntimeError, ValueError, SystemExit) as e:
            if not away:
                say(f"the console doesn't answer ({e or type(e).__name__})")
            away = True
        if left:
            time.sleep(5 if away else 15)
    say("everything turned up")
    return True


def judge(data: bytes, folder: str, rec: dict) -> bool:
    """One list against the record. folder: its stored set's name, or "" for the active list. Version 1 lists (Clearpane
    1.0.0) have no style line and are dark. Under the test switch a list is made for firmware "test"."""
    ok = True

    def expect(cond: bool, what: str) -> None:
        nonlocal ok
        print(("ok    " if cond else "WRONG ") + what)
        ok &= bool(cond)

    head = read_list(data)
    lines = data.decode("ascii").split("\n")
    found = [e for e in installs(rec) if (e.get("hash") or "").lower() == head["hash"].lower()
             or (not e.get("hash") and e.get("firmware") == head["firmware"])]
    inst = found[0] if found else {"firmware": None, "styles": {}}
    names = ["clearpane-guard", "hash", "firmware"] + (["style"] if head["version"] == "2" else [])
    expect(head["version"] in ("1", "2") and [x.split(" ")[0] for x in lines[:len(names)]] == names,
           f"header lines (version {head['version'] or '?'})")
    if folder:
        own = [f"{head['hash']}-{head['style']}"] + ([head["hash"]] if head["style"] == "dark" else [])
        expect(folder.lower() in [n.lower() for n in own], f"its folder is named after its hash and style ({folder[-18:]})")
    else:
        # the firmware's version hash; the test switch's stamp for a list made under it
        test = head["firmware"] == "test"
        want = TEST_HASH if test else VERSION_HASH.read_bytes().split(b"\0")[0].decode("ascii")
        expect(head["hash"] == want, f"hash line = {'the test switch stamp' if test else 'the firmware version hash'} ({want[:12]}...)")
    expect(found and head["firmware"] == inst["firmware"], f"firmware line = the record's install for that hash ({inst['firmware']})")
    expect(head["style"] in inst["styles"], f"style {head['style']}: one the record's install wrote ({', '.join(inst['styles']) or 'none'})")
    paths = lines[len(names):]
    while paths and paths[-1] == "":
        paths.pop()
    expect(bool(paths) and paths[-1] == "end", "end line")
    paths = paths[:-1]
    want_paths = [x["path"].removeprefix("sdmc:") for x in inst["styles"].get(head["style"], [])]
    archives = sum(1 for q in want_paths if q.endswith(".szs"))
    expect(bool(paths) and sorted(paths) == sorted(want_paths), f"{len(paths)} paths = the record's {archives} archives and "
           f"{len(want_paths) - archives} version_hash.bin of that style")
    expect(len(set(paths)) == len(paths), "no path twice")
    expect(data.count(b"\r") == 0, "LF line ends")
    return ok


def check_list(wait: float) -> bool:
    f = Ftp(settings())
    try:
        active = "guard.txt" in names(f, GUARD_DIR)
        folders = sorted(n for n, (d, _) in names(f, SETS).items() if d)
    finally:
        f.quit()
    rec = json.loads(RECORD.read_text(encoding="utf-8"))
    ok = active
    print("active list:" if active else "no active list: nothing of the theme is guarded")
    for n in ([""] if active else []) + folders:
        if n:
            print(f"\nstored set {n}:")
        data = fetch(f"{SETS}/{n}/guard.txt" if n else LIST, wait)
        ok &= judge(data, n, rec)
        print(f"-> {save('guard-list' + (n and '-' + n[-18:]), data).relative_to(ROOT)}")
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
    if args[:1] == ["watch"]:
        minutes = 120.0
        if "--for" in args:
            k = args.index("--for")
            minutes = float(args[k + 1])
            del args[k:k + 2]
        if not args[1:] or set(args[1:]) - {"theme", "report", "dark", "light"}:
            raise SystemExit(__doc__)
        sys.exit(0 if watch(args[1:], minutes) else 1)
    cmds = {"status": status, "log": lambda: log(wait), "list": lambda: check_list(wait),
            "report": lambda: report(wait), "test-on": lambda: switch(True, wait), "test-off": lambda: switch(False, wait),
            "flag-off": lambda: flag(False), "flag-on": lambda: flag(True)}
    if len(args) != 1 or args[0] not in cmds:
        raise SystemExit(__doc__)
    sys.exit(0 if cmds[args[0]]() else 1)


if __name__ == "__main__":
    main()
