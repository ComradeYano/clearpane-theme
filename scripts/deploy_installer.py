"""Upload the installer fork's build (build/installer/Clearpane.nro, from `scripts/github_ci.py fetch`) to the SD card
over FTP: /switch/Clearpane/Clearpane.nro, under a temporary name first, size checked, then renamed. The homebrew
menu lists it from there. FTP settings as in scripts/deploy.py.

Usage: python -I scripts/deploy_installer.py [--dry-run] [--wait SECONDS]
"""
import argparse
import ftplib
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deploy import ROOT, ensure_dirs, settings  # noqa: E402
from deploy_font import connect  # noqa: E402

NRO = ROOT / "build" / "installer" / "Clearpane.nro"
REMOTE = "/switch/Clearpane/Clearpane.nro"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--wait", type=float, default=60, help="seconds to keep retrying the connection")
    args = ap.parse_args()
    if not NRO.exists():
        raise SystemExit(f"{NRO.relative_to(ROOT)} missing: run `make installer-build` first")
    data = NRO.read_bytes()
    if data[0x10:0x14] != b"NRO0":
        raise SystemExit(f"{NRO.relative_to(ROOT)} isn't an NRO")
    info = json.loads((NRO.parent / "latest.json").read_text(encoding="utf-8")) if (NRO.parent / "latest.json").exists() else {}
    cfg = settings()
    size = len(data)
    print(f"console {cfg['host']}:{cfg['port']}: {NRO.relative_to(ROOT)} ({size:,} bytes, commit "
          f"{info.get('sha', '?')[:12]}) -> {REMOTE}")
    if args.dry_run:
        return
    if not cfg["user"]:
        raise SystemExit("no FTP credentials: create tools/deploy.json (see scripts/deploy.py)")
    ftp = connect(cfg, args.wait)
    try:
        ensure_dirs(ftp, REMOTE)
        tmp = REMOTE + ".part"
        with NRO.open("rb") as fh:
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
        print(f"uploaded {time.strftime('%H:%M:%S')}: {REMOTE} ({size:,} bytes)")
    finally:
        try:
            ftp.quit()
        except (ftplib.Error, OSError, EOFError):
            ftp.close()


if __name__ == "__main__":
    main()
