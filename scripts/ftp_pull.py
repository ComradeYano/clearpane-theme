"""Copy files from the console's SD card to the PC over FTP (read-only on the console).

Uses pull_screenshot.Ftp: SIZE first, exact-size reads, waits out sys-ftpd-light's 451s. Each file is
written to <local>.part and renamed once its size matches. Skips files whose local copy already has
the remote size unless --force.

--wait SECONDS keeps retrying the first connection while the Switch is asleep or sys-ftpd is busy.

Usage: python -I scripts/ftp_pull.py [--force] [--wait SECONDS] <remote> <local> [<remote> <local> ...]
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deploy import settings  # noqa: E402
from pull_screenshot import Ftp  # noqa: E402


def main() -> None:
    args = sys.argv[1:]
    force = "--force" in args
    args = [a for a in args if a != "--force"]
    wait = 0.0
    if "--wait" in args:
        i = args.index("--wait")
        wait = float(args[i + 1])
        del args[i:i + 2]
    if not args or len(args) % 2:
        raise SystemExit(__doc__)
    deadline = time.monotonic() + wait
    while True:
        try:
            ftp = Ftp(settings())
            break
        except OSError as e:
            if time.monotonic() > deadline:
                raise SystemExit(f"FTP not reachable: {type(e).__name__}")
            print(f"  FTP not reachable yet ({type(e).__name__}), retrying", flush=True)
            time.sleep(15)
    try:
        for remote, local in zip(args[::2], args[1::2]):
            dst = Path(local)
            r = ftp.cmd(f"SIZE {remote}")
            if not r.startswith("213"):
                raise SystemExit(f"{remote}: not on the console ({r.strip()})")
            size = int(r.split()[1])
            if dst.exists() and dst.stat().st_size == size and not force:
                print(f"{remote}: already have {dst} ({size} bytes)")
                continue
            print(f"{remote}: {size} bytes ...", flush=True)
            data = ftp.get(remote)
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = dst.with_name(dst.name + ".part")
            tmp.write_bytes(data)
            tmp.replace(dst)
            print(f"    -> {dst}")
    finally:
        ftp.quit()


if __name__ == "__main__":
    main()
