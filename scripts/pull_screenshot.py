"""Fetch Capture-button screenshots from the console over FTP (read-only), several in one go.

sys-ftpd-light on this console runs out of data connections after a few transfers (PASV answers 451)
and gets them back about 40 s later; it never needed a restart (tested 2026-11-09: 6 shots in 41 s).
So this script lists folders with STAT, which answers on the control connection and uses no data
connection, and on a 451 waits and retries instead of giving up. Each download asks SIZE first, reads
exactly that many bytes and closes the data connection itself.

Looks in /emuMMC/*/Nintendo/Album and /Nintendo/Album, newest day folder. Files are saved as
build/console/<Screen>-<HHMMSS>.jpg, with the screen taken from the album file's title hash
(HOME Menu, UserPage, PlayerSelect, Controllers; anything else is "Shot") unless a name is given.
Already-fetched shots are skipped.

Usage: python -I scripts/pull_screenshot.py [Screen] [count | all] [--since HHMMSS] [--list]
  count: how many of the newest screenshots to fetch (default 1); "all": every shot of that day
"""
import re
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deploy import settings  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "console"
# album file name: <YYYYMMDDHHMMSSnn>-<32 hex: application hash>.jpg
SHOT = re.compile(r"(\d{16})-([0-9A-F]{32})\.jpg$")
APPS = {
    "57B4628D2267231D57E0FC1078C0596D": "Menu",          # HOME Menu (Home, Settings, News, All Software, Lock)
    "CCFA659F4857F96DDA29AFEDB2E166E6": "UserPage",      # MyPage applet
    "CF99E5A89997DEB91E571D16DB468578": "PlayerSelect",  # Psl applet
    "1E95E5926F1CB99A87326D927F27B47E": "Controllers",   # controller applet (0100000000001003)
}
RETRY_WAIT, RETRY_FOR = 20, 240  # seconds between 451 retries, and how long to keep trying


class Ftp:
    """Minimal FTP client: STAT listings on the control connection, careful binary downloads."""

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.s = socket.create_connection((cfg["host"], cfg["port"]), timeout=15)
        self.f = self.s.makefile("rb")
        self.reply()
        self.cmd(f"USER {cfg['user']}")
        if not self.cmd(f"PASS {cfg['password']}").startswith("230"):
            raise SystemExit("FTP login failed (check tools/deploy.json)")
        self.cmd("TYPE I")

    def reply(self) -> str:
        line = self.f.readline().decode("latin-1").rstrip("\r\n")
        if len(line) > 3 and line[3] == "-":  # multi-line reply, e.g. STAT
            code, lines = line[:3], [line]
            while True:
                nxt = self.f.readline().decode("latin-1").rstrip("\r\n")
                lines.append(nxt)
                if nxt.startswith(code + " ") or not nxt:
                    break
            return "\n".join(lines)
        return line

    def cmd(self, c: str) -> str:
        self.s.sendall((c + "\r\n").encode("latin-1"))
        return self.reply()

    def ls(self, path: str) -> list[tuple[str, bool, int]]:
        """(name, is_dir, size) of a folder's entries, from STAT (ls -l lines)."""
        r = self.cmd(f"STAT {path}")
        if not r.startswith("21"):
            return []
        out = []
        for line in r.split("\n")[1:]:
            parts = line.split(None, 8)
            if len(parts) == 9 and parts[0][:1] in "-d":
                out.append((parts[8], parts[0].startswith("d"), int(parts[4])))
        return sorted(out)

    def get(self, path: str) -> bytes:
        r = self.cmd(f"SIZE {path}")
        if not r.startswith("213"):
            raise RuntimeError(f"SIZE {path}: {r}")
        size = int(r.split()[1])
        deadline = time.monotonic() + RETRY_FOR
        while True:
            r = self.cmd("PASV")
            if r.startswith("227"):
                break
            if time.monotonic() > deadline:
                raise RuntimeError(f"no data connection after {RETRY_FOR} s ({r})")
            print(f"  console busy ({r.strip()}), waiting {RETRY_WAIT} s", flush=True)
            time.sleep(RETRY_WAIT)
        n = list(map(int, re.search(r"(\d+),(\d+),(\d+),(\d+),(\d+),(\d+)", r).groups()))
        d = socket.create_connection((self.cfg["host"], n[4] * 256 + n[5]), timeout=15)
        r = self.cmd(f"RETR {path}")
        if not r.startswith(("125", "150")):
            d.close()
            raise RuntimeError(f"RETR {path}: {r}")
        buf = bytearray()
        try:
            while len(buf) < size:
                chunk = d.recv(65536)
                if not chunk:
                    break
                buf += chunk
        finally:
            try:
                d.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            d.close()
        self.reply()  # 226
        if len(buf) != size:
            raise RuntimeError(f"{path}: got {len(buf)} of {size} bytes")
        return bytes(buf)

    def quit(self) -> None:
        try:
            self.cmd("QUIT")
        except OSError:
            pass
        self.s.close()


def newest_day(ftp: Ftp, album: str) -> str | None:
    for y, ydir, _ in reversed(ftp.ls(album)):
        for m, mdir, _ in reversed(ftp.ls(f"{album}/{y}") if ydir else []):
            for d, ddir, _ in reversed(ftp.ls(f"{album}/{y}/{m}") if mdir else []):
                if ddir:
                    return f"{album}/{y}/{m}/{d}"
    return None


def main() -> None:
    argv = sys.argv[1:]
    since = None
    if "--since" in argv:
        i = argv.index("--since")
        since = argv[i + 1]
        del argv[i:i + 2]
    screen, count = None, 1  # count None = every shot of the newest day
    for a in (a for a in argv if not a.startswith("--")):
        if a == "all":
            count = None
        elif a.isdigit():
            count = int(a)
        else:
            screen = a
    if since:
        count = None
    cfg = settings()
    ftp = Ftp(cfg)
    try:
        albums = [f"/emuMMC/{e}/Nintendo/Album" for e, is_dir, _ in ftp.ls("/emuMMC") if is_dir] + ["/Nintendo/Album"]
        found = []  # (file name, full path)
        for album in albums:
            day = newest_day(ftp, album)
            if not day:
                continue
            shots = [n for n, is_dir, _ in ftp.ls(day) if not is_dir and SHOT.match(n)]
            print(f"  {day}: {len(shots)} screenshots, newest {shots[-1][8:14] if shots else '-'}")
            found += [(n, f"{day}/{n}") for n in shots]
        found.sort()
        if since:
            found = [f for f in found if f[0][8:14] >= since]
        elif count is not None:
            found = found[-count:]
        if "--list" in sys.argv or not found:
            for n, _ in found:
                print(f"  {n[8:14]}  {APPS.get(SHOT.match(n).group(2), 'other')}")
            if not found:
                print("no screenshots found")
            return
        OUT.mkdir(parents=True, exist_ok=True)
        got = 0
        for name, path in found:
            hhmmss, app = name[8:14], SHOT.match(name).group(2)
            if any(OUT.glob(f"*-{hhmmss}.jpg")):
                print(f"  already have {hhmmss}, skipped")
                continue
            out = OUT / f"{screen or APPS.get(app, 'Shot')}-{hhmmss}.jpg"
            for attempt in range(3):
                try:
                    out.write_bytes(ftp.get(path))
                    break
                except (TimeoutError, ConnectionError, RuntimeError) as e:
                    # sys-ftpd sometimes never answers a RETR (seen 2026-11-09, every few files); the control
                    # connection is then unusable, so start a new session after a pause and try again
                    if attempt == 2:
                        raise
                    print(f"  {hhmmss}: {type(e).__name__}, reconnecting in {RETRY_WAIT} s", flush=True)
                    ftp.quit()
                    time.sleep(RETRY_WAIT)
                    ftp = Ftp(cfg)
            got += 1
            print(out.relative_to(ROOT), flush=True)
        print(f"{got} new screenshot(s) in {OUT.relative_to(ROOT)}")
    finally:
        ftp.quit()


if __name__ == "__main__":
    main()
