"""Upload the patched menu files to the Switch over FTP and reboot it.

Takes every build/out/apply/<titleid>/*.szs and uploads it to
  /atmosphere/contents/<titleid>/romfs/lyt/<file>.szs
Before uploading, any file already at that path is downloaded to build/backup/<time>/ so a
previous version can be restored. After uploading, each file's size is checked on the console.
Then it sends REB (sys-ftpd-light-reboot) to reboot, unless --no-reboot.

Settings come from tools/deploy.json (git-ignored), e.g.
  {"host": "<your Switch's IP address>", "port": 5000, "user": "...", "password": "..."}
Environment variables LG_FTP_HOST / LG_FTP_PORT / LG_FTP_USER / LG_FTP_PASS override it.

If the console fails to boot afterwards: put the SD card in a PC and delete
/atmosphere/contents/<titleid>/ for each title ID this uploaded (printed below).

Usage: python -I scripts/deploy.py [--dry-run] [--no-reboot]
"""
import argparse
import ftplib
import io
import json
import os
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def settings() -> dict:
    cfg = {"host": "", "port": 5000, "user": "", "password": ""}  # no default host: it's your console's address
    f = ROOT / "tools" / "deploy.json"
    if f.exists():
        text = f.read_text(encoding="utf-8-sig").strip()  # -sig: Notepad/PowerShell add a BOM
        if not text:
            raise SystemExit(f"{f.relative_to(ROOT)} is empty: add host, port, user and password (see scripts/deploy.py)")
        try:
            cfg.update(json.loads(text))
        except json.JSONDecodeError as e:
            raise SystemExit(f"{f.relative_to(ROOT)} isn't valid JSON (line {e.lineno}, column {e.colno})") from None
    for key, env in (("host", "LG_FTP_HOST"), ("port", "LG_FTP_PORT"), ("user", "LG_FTP_USER"), ("password", "LG_FTP_PASS")):
        if os.environ.get(env):
            cfg[key] = os.environ[env]
    cfg["port"] = int(cfg["port"])
    if not cfg["host"]:
        raise SystemExit("no console address: put your Switch's IP address in tools/deploy.json as \"host\" "
                         "(see scripts/deploy.py)")
    return cfg


def plan() -> list[tuple[Path, str]]:
    apply_dir = ROOT / "build" / "out" / "apply"
    files = sorted(apply_dir.glob("*/*.szs"))
    if not files:
        raise SystemExit("nothing to deploy: build/out/apply is empty (run `make build`)")
    return [(f, f"/atmosphere/contents/{f.parent.name}/romfs/lyt/{f.name}") for f in files]


def ensure_dirs(ftp: ftplib.FTP, path: str) -> None:
    cur = ""
    for part in path.strip("/").split("/")[:-1]:
        cur += "/" + part
        try:
            ftp.cwd(cur)
        except ftplib.error_perm:
            ftp.mkd(cur)
    ftp.cwd("/")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="print what would happen; don't connect")
    ap.add_argument("--no-reboot", action="store_true")
    args = ap.parse_args()
    cfg = settings()
    files = plan()
    titles = sorted({Path(remote).parts[3] for _, remote in files})

    print(f"console {cfg['host']}:{cfg['port']}")
    for local, remote in files:
        print(f"  {local.relative_to(ROOT)} ({local.stat().st_size} bytes) -> {remote}")
    print("recovery if it doesn't boot: delete " + ", ".join(f"SD:/atmosphere/contents/{t}/" for t in titles))
    if args.dry_run:
        print("dry run: not connecting")
        return
    if not cfg["user"] or not cfg["password"]:
        raise SystemExit("no FTP credentials: create tools/deploy.json (see scripts/deploy.py)")

    ftp = ftplib.FTP()
    ftp.connect(cfg["host"], cfg["port"], timeout=10)
    ftp.login(cfg["user"], cfg["password"])
    backup = ROOT / "build" / "backup" / time.strftime("%Y%m%d-%H%M%S")
    for local, remote in files:
        # back up what's there now. Check by listing first: sys-ftpd answers RETR on a missing
        # file with 450 (a temporary error), not 550.
        try:
            present = remote.rsplit("/", 1)[1] in [n.rsplit("/", 1)[-1] for n in ftp.nlst(remote.rsplit("/", 1)[0])]
        except ftplib.error_perm:
            present = False  # folder doesn't exist yet
        if present:
            buf = io.BytesIO()
            ftp.retrbinary(f"RETR {remote}", buf.write)
            if buf.getvalue() == local.read_bytes():
                print(f"  {remote} already up to date, skipped")
                continue
            dst = backup / remote.lstrip("/")
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(buf.getvalue())
            print(f"  backed up existing {remote} -> {dst.relative_to(ROOT)}")
        else:
            print(f"  nothing at {remote} yet (no backup needed)")
        ensure_dirs(ftp, remote)
        # Never write the live file directly: the running HOME Menu keeps it open, and a direct
        # STOR truncated it to 0 bytes and then stalled (2026-11-08). Upload to a temp name,
        # verify, then swap. If the swap fails the old file is untouched and we don't reboot.
        tmp = remote + ".new"
        with local.open("rb") as fh:
            ftp.storbinary(f"STOR {tmp}", fh)
        ftp.voidcmd("TYPE I")
        size = ftp.size(tmp)
        if size != local.stat().st_size:
            raise SystemExit(f"size mismatch on {tmp}: console has {size}, expected {local.stat().st_size}. Live file untouched; not rebooting.")
        try:
            if present:
                ftp.delete(remote)
            ftp.rename(tmp, remote)
        except ftplib.Error as e:
            raise SystemExit(f"couldn't swap {tmp} into place ({e}). Check {remote} before rebooting.") from None
        size = ftp.size(remote)
        if size != local.stat().st_size:
            raise SystemExit(f"size mismatch on {remote} after swap: {size}. Not rebooting.")
        print(f"  uploaded {remote} ({size} bytes, verified)")

    if args.no_reboot:
        ftp.quit()
        print("not rebooting (--no-reboot)")
        return
    print("rebooting (REB)")
    try:
        ftp.sendcmd("REB")
    except (ftplib.Error, OSError, EOFError) as e:
        # the connection usually drops as the console reboots
        print(f"  connection closed during reboot ({type(e).__name__}), as expected")
    print("done: take a screenshot on the console once the HOME Menu is up")


if __name__ == "__main__":
    main()
