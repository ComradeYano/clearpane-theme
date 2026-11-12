"""Upload the Phase 6 system font to the SD card over FTP, for NXThemes Installer to install.

The installer can't take a font over remote install (that path only accepts themes); it lists every
.ttf under SD:/themes and installs the chosen one as the system font
(/atmosphere/contents/0100000000000811/romfs/nintendo_udsg-r_std_003.bfttf). This puts the font at
/themes/Clearpane/<file name> (e.g. Inter-SemiBold-Clearpane.ttf): uploaded under a temporary name, size
checked, then renamed, so the installer never lists a half-written file. FTP settings as in scripts/deploy.py.

Usage: python -I scripts/deploy_font.py [--file build/font/<font>.ttf] [--dry-run] [--wait SECONDS]
"""
import argparse
import ftplib
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deploy import ROOT, ensure_dirs, settings  # noqa: E402

DEFAULT_FONT = ROOT / "build" / "font" / "Inter-SemiBold-Clearpane.ttf"


def connect(cfg: dict, wait: float) -> ftplib.FTP:
    # sys-ftpd refuses connections for ~20 s after boot and briefly after each closed connection; a
    # sleeping Switch times out. Keep trying for `wait` seconds (at least a few tries).
    deadline, tries = time.monotonic() + wait, 0
    while True:
        tries += 1
        try:
            ftp = ftplib.FTP()
            ftp.connect(cfg["host"], cfg["port"], timeout=15)
            ftp.login(cfg["user"], cfg["password"])
            return ftp
        except (OSError, EOFError, ftplib.Error) as e:
            if tries >= 3 and time.monotonic() > deadline:
                raise SystemExit(f"FTP connection failed after {tries} tries: {type(e).__name__}") from None
            if tries == 1:
                print(f"  FTP not reachable yet ({type(e).__name__}): retrying for up to {int(wait)} s "
                      "(wake the Switch; sys-ftpd must be running)", flush=True)
            time.sleep(5)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--wait", type=float, default=60, help="seconds to keep retrying the connection")
    ap.add_argument("--file", type=Path, default=DEFAULT_FONT, help="font to upload")
    args = ap.parse_args()
    FONT = args.file.resolve()
    REMOTE = f"/themes/Clearpane/{FONT.name}"
    if not FONT.exists():
        raise SystemExit(f"{args.file} missing: run `make font`")
    cfg = settings()
    size = FONT.stat().st_size
    print(f"console {cfg['host']}:{cfg['port']}: {FONT.relative_to(ROOT)} ({size} bytes) -> {REMOTE}")
    if args.dry_run:
        return
    if not cfg["user"]:
        raise SystemExit("no FTP credentials: create tools/deploy.json (see scripts/deploy.py)")
    ftp = connect(cfg, args.wait)
    try:
        ensure_dirs(ftp, REMOTE)
        tmp = REMOTE + ".part"
        with FONT.open("rb") as fh:
            ftp.storbinary(f"STOR {tmp}", fh)
        got = ftp.size(tmp)
        if got != size:
            raise SystemExit(f"uploaded size {got} != {size}; left as {tmp}")
        try:
            ftp.delete(REMOTE)
        except ftplib.error_perm:
            pass  # first upload: nothing to replace
        ftp.rename(tmp, REMOTE)
        if ftp.size(REMOTE) != size:
            raise SystemExit("size check after rename failed")
        print(f"uploaded {time.strftime('%H:%M:%S')}: {REMOTE} ({size} bytes)")
    finally:
        try:
            ftp.quit()
        except (ftplib.Error, OSError, EOFError):
            ftp.close()


if __name__ == "__main__":
    main()
