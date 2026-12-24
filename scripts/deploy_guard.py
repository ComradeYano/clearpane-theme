"""Puts Clearpane's boot guard (release stage 4, design/proposals/BootGuard.md) on the console over FTP, or takes it
off. Files go up under a temporary name, are size checked, then renamed. FTP settings as in scripts/deploy.py. Ask the
user before anything new goes on the console.

  test           the scenario test app: build/installer/ClearpaneGuardTest.nro -> /switch/ClearpaneGuardTest/. Run it
                 from the homebrew menu; it only works in SD:/clearpane-guardtest/ and leaves a report there
                 (`python -I scripts/guard_check.py report`). Nothing at boot.
  module         the boot module on its own: build/installer/ThemeSysmodule.nsp ->
                 /atmosphere/contents/00FF007468656D65/exefs.nsp, with toolbox.json and flags/boot2.flag. Without a
                 Clearpane install it only runs NXThemes Installer's HOME Menu check and logs the boot's timing; on top
                 of one it follows that install's lists (1.0.0's has no light set, so nothing moves). Makes
                 /config/clearpane/ if it's missing: the module only writes its log there. Refuses if another module
                 is there (NXThemes Installer's own) unless --replace. Starts at the next restart.
  remove-module  deletes the module's files and folder (recovery without a PC; Clearpane's Remove does it too)
  remove-test    deletes the test app and SD:/clearpane-guardtest/

Usage: python -I scripts/deploy_guard.py test|module|remove-module|remove-test [--dry-run] [--wait SECONDS] [--replace]
"""
import argparse
import ftplib
import io
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deploy import ROOT, ensure_dirs, settings  # noqa: E402
from deploy_font import connect  # noqa: E402
from pull_screenshot import Ftp  # noqa: E402

OUT = ROOT / "build" / "installer"
MODULE_DIR = "/atmosphere/contents/00FF007468656D65"
TEST_DIR = "/switch/ClearpaneGuardTest"
TEST_ROOT = "/clearpane-guardtest"
LOG_DIR = "/config/clearpane"  # GUARD_DIR in guard.h; Remove deletes it
TAG_STOCK = b"THEME_SYMODULE:"
TAG_GUARD = b"CLEARPANE_GUARD:"
RETRY_WAIT, RETRY_FOR = 20, 240  # sys-ftpd answers 451 for about 40 s after a few data transfers


def retrying(what: str, fn):
    deadline = time.monotonic() + RETRY_FOR
    while True:
        try:
            return fn()
        except ftplib.error_temp as e:
            if not str(e).startswith("451") or time.monotonic() > deadline:
                raise
            print(f"  console busy ({e}), waiting {RETRY_WAIT} s before {what}", flush=True)
            time.sleep(RETRY_WAIT)


def upload(ftp: ftplib.FTP, data: bytes, remote: str) -> None:
    ensure_dirs(ftp, remote)
    tmp = remote + ".part"
    retrying(f"uploading {remote}", lambda: ftp.storbinary(f"STOR {tmp}", io.BytesIO(data)))
    got = ftp.size(tmp)
    if got != len(data):
        raise SystemExit(f"uploaded size {got} != {len(data)}; left as {tmp}")
    try:
        ftp.delete(remote)
    except ftplib.error_perm:
        pass  # nothing to replace
    ftp.rename(tmp, remote)
    if ftp.size(remote) != len(data):
        raise SystemExit(f"size check after rename failed: {remote}")
    print(f"  {remote} ({len(data):,} bytes)")


def remote_size(ftp: ftplib.FTP, path: str) -> int | None:
    try:
        return ftp.size(path)
    except ftplib.error_perm:
        return None


def local(name: str) -> bytes:
    p = OUT / name
    if not p.exists():
        raise SystemExit(f"{p.relative_to(ROOT)} missing: run `make installer-build` (a stage 4 build) first")
    return p.read_bytes()


def build_info() -> str:
    info = OUT / "latest.json"
    return json.loads(info.read_text(encoding="utf-8")).get("sha", "?")[:12] if info.exists() else "?"


def test(args, cfg) -> None:
    nro = local("ClearpaneGuardTest.nro")
    if nro[0x10:0x14] != b"NRO0":
        raise SystemExit("ClearpaneGuardTest.nro isn't an NRO")
    remote = f"{TEST_DIR}/ClearpaneGuardTest.nro"
    print(f"console {cfg['host']}:{cfg['port']}: ClearpaneGuardTest.nro ({len(nro):,} bytes, commit {build_info()}) "
          f"-> {remote}")
    if args.dry_run:
        return
    ftp = connect(cfg, args.wait)
    try:
        upload(ftp, nro, remote)
    finally:
        quit_ftp(ftp)
    print(f"uploaded {time.strftime('%H:%M:%S')}: open \"Clearpane guard test\" from the homebrew menu, wait for "
          "\"Done\", press +; then `python -I scripts/guard_check.py report`")


def module(args, cfg) -> None:
    nsp = local("ThemeSysmodule.nsp")
    toolbox = local("toolbox.json")
    if TAG_STOCK not in nsp or TAG_GUARD not in nsp:
        raise SystemExit("ThemeSysmodule.nsp doesn't carry both version tags: not Clearpane's boot guard")
    print(f"console {cfg['host']}:{cfg['port']}: boot guard (commit {build_info()}) -> {MODULE_DIR}/")
    if args.dry_run:
        return
    ftp = connect(cfg, args.wait)
    try:
        if remote_size(ftp, f"{MODULE_DIR}/exefs.nsp") is not None:
            buf = io.BytesIO()
            retrying("reading the module there", lambda: ftp.retrbinary(f"RETR {MODULE_DIR}/exefs.nsp", buf.write))
            if TAG_GUARD not in buf.getvalue() and not args.replace:
                raise SystemExit("another boot module is installed there (NXThemes Installer's own?): install through "
                                 "Clearpane, which keeps a copy for Remove, or run again with --replace")
        upload(ftp, nsp, f"{MODULE_DIR}/exefs.nsp")
        upload(ftp, toolbox, f"{MODULE_DIR}/toolbox.json")
        upload(ftp, b"a", f"{MODULE_DIR}/flags/boot2.flag")
        ensure_dirs(ftp, f"{LOG_DIR}/guard.log")
    finally:
        quit_ftp(ftp)
    print(f"uploaded {time.strftime('%H:%M:%S')}: it starts at the next restart. Afterwards: "
          f"`python -I scripts/guard_check.py log`. Recovery: `make remove-guard`, or delete SD:{MODULE_DIR}/ on a PC.")


def remove_tree(f: Ftp, path: str) -> int:
    n = 0
    for name, is_dir, _ in f.ls(path):
        if name in (".", ".."):
            continue
        p = f"{path}/{name}"
        if is_dir:
            n += remove_tree(f, p)
        elif f.cmd(f"DELE {p}").startswith("250"):
            n += 1
    f.cmd(f"RMD {path}")
    return n


def remove(args, cfg, path: str, *extra: str) -> None:
    print(f"console {cfg['host']}:{cfg['port']}: delete {path}/" + "".join(f", {e}" for e in extra))
    if args.dry_run:
        return
    f = Ftp(cfg)
    try:
        n = sum(remove_tree(f, p) for p in (path, *extra))
        left = [p for p in (path, *extra) if any(name not in (".", "..") for name, _, _ in f.ls(p))]
    finally:
        f.quit()
    print(f"deleted {n} files" + (f"; still there: {left}" if left else "")
          + (". The module stops running at the next restart." if path == MODULE_DIR else "."))


def quit_ftp(ftp: ftplib.FTP) -> None:
    try:
        ftp.quit()
    except (ftplib.Error, OSError, EOFError):
        ftp.close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["test", "module", "remove-module", "remove-test"])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--wait", type=float, default=60, help="seconds to keep retrying the connection")
    ap.add_argument("--replace", action="store_true", help="module: replace another module that's there")
    args = ap.parse_args()
    cfg = settings()
    if not cfg["user"] and not args.dry_run:
        raise SystemExit("no FTP credentials: create tools/deploy.json (see scripts/deploy.py)")
    if args.what == "test":
        test(args, cfg)
    elif args.what == "module":
        module(args, cfg)
    elif args.what == "remove-module":
        remove(args, cfg, MODULE_DIR)
    else:
        remove(args, cfg, TEST_DIR, TEST_ROOT)


if __name__ == "__main__":
    main()
