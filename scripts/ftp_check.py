"""Read-only FTP check: connect, log in, report the server, list the theme folders.

Never writes, never reboots, never prints the password.
Usage: python -I scripts/ftp_check.py
"""
import ftplib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deploy import settings  # noqa: E402


def listing(ftp: ftplib.FTP, path: str) -> None:
    try:
        names = ftp.nlst(path)
        print(f"  {path}: {len(names)} entr{'y' if len(names) == 1 else 'ies'}" + (": " + ", ".join(Path(n).name for n in names[:12]) if names else ""))
    except ftplib.error_perm as e:
        print(f"  {path}: not present ({str(e)[:60]})")


def main() -> None:
    cfg = settings()
    print(f"host {cfg['host']}:{cfg['port']}  user set: {bool(cfg['user'])}  password set: {bool(cfg['password'])}")
    ftp = ftplib.FTP()
    ftp.connect(cfg["host"], cfg["port"], timeout=10)
    print("welcome:", ftp.getwelcome())
    ftp.login(cfg["user"], cfg["password"])
    print("login: ok")
    for cmd in ("SYST", "FEAT", "HELP"):
        try:
            print(f"{cmd}:", ftp.sendcmd(cmd).replace("\n", " | ")[:300])
        except ftplib.Error as e:
            print(f"{cmd}: not supported ({str(e)[:60]})")
    listing(ftp, "/atmosphere/contents")
    listing(ftp, "/atmosphere/contents/0100000000001000")
    listing(ftp, "/atmosphere/contents/0100000000001000/romfs/lyt")
    listing(ftp, "/themes")
    ftp.quit()


if __name__ == "__main__":
    main()
