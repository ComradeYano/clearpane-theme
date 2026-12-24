"""Upload the archives no theme part reaches (build/out/applets/<titleid>/<archive>) over FTP. With STYLE=light: the
light style's built ones (build/light/out/applets/; build_applets.LIGHT_TARGETS).

The User page (0100000000001013) and Player Select (0100000000001007) load romfs:/lyt/common.szs when they
open; the HOME Menu (0100000000001000) loads lyt/Option.szs (software options); Controllers (0100000000001003)
loads lyt/Controller.szs and its own lyt/common.szs when it opens. Atmosphère's LayeredFS takes
/atmosphere/contents/<titleid>/romfs/lyt/<archive> instead. The theme installer never writes these files
(it only writes its own parts next to them), so they survive theme installs; its Uninstall deletes those
folders. Each file goes up under a temporary name, is size-checked, then the old one is deleted and the new
one renamed in (deleting a file the running HOME Menu holds open works; overwriting it in place doesn't).
No applet may be open during the upload (stay on the HOME Menu); restart afterwards so the HOME Menu
loads the new Option.szs (the applets load theirs each time they open). Quick Settings (the overlay applet
010000000000100C, lyt/MiniSet.szs + lyt/common.szs) runs from boot: its files load after a restart, and a broken
one hits the overlay at boot (recovery: delete SD:/atmosphere/contents/010000000000100C/ on a PC).
Recovery if a screen misbehaves: delete the file (FTP, or the SD card on a PC).
Redo after a firmware update: these archives may change with it.

Usage: python -I scripts/deploy_applets.py [--dry-run] [--wait SECONDS] [--only TITLEID[,TITLEID...]]
"""
import argparse
import ftplib
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deploy import ROOT, ensure_dirs, settings  # noqa: E402
from deploy_font import connect  # noqa: E402
from build_applets import out_path, targets  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--wait", type=float, default=60, help="seconds to keep retrying the connection")
    ap.add_argument("--only", default="", help="comma-separated title IDs to upload (default: all)")
    args = ap.parse_args()
    only = {t.strip().upper() for t in args.only.split(",") if t.strip()}
    chosen = targets()   # every archive in dark; the light style's built ones in light (build_applets.LIGHT_TARGETS)
    known = {tid for tid, *_ in chosen}
    if only - known:
        raise SystemExit(f"--only: unknown title IDs {sorted(only - known)} (known: {sorted(known)})")
    files = []
    for tid, name, archive, _, _ in chosen:
        if only and tid not in only:
            continue
        src = out_path(tid, archive)
        if not src.exists():
            raise SystemExit(f"{src.relative_to(ROOT)} missing: run `make applets`")
        files.append((name, src, f"/atmosphere/contents/{tid}/romfs/lyt/{archive}"))
    cfg = settings()
    for name, src, remote in files:
        print(f"{name}: {src.relative_to(ROOT)} ({src.stat().st_size} bytes) -> {remote}")
    if args.dry_run:
        return
    if not cfg["user"]:
        raise SystemExit("no FTP credentials: create tools/deploy.json (see scripts/deploy.py)")
    ftp = connect(cfg, args.wait)
    try:
        for name, src, remote in files:
            size = src.stat().st_size
            ensure_dirs(ftp, remote)
            tmp = remote + ".part"
            with src.open("rb") as fh:
                ftp.storbinary(f"STOR {tmp}", fh)
            got = ftp.size(tmp)
            if got != size:
                raise SystemExit(f"{name}: uploaded size {got} != {size}; left as {tmp}")
            try:
                ftp.delete(remote)
            except ftplib.error_perm:
                pass  # first upload: nothing to replace
            ftp.rename(tmp, remote)
            if ftp.size(remote) != size:
                raise SystemExit(f"{name}: size check after rename failed")
            print(f"uploaded {time.strftime('%H:%M:%S')}: {remote} ({size} bytes)")
        print("recovery if a screen misbehaves: delete the file above that draws it (FTP, or the SD card on a PC)")
    finally:
        try:
            ftp.quit()
        except (ftplib.Error, OSError, EOFError):
            ftp.close()


if __name__ == "__main__":
    main()
