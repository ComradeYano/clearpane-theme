"""Send a built theme to NXThemes Installer's remote-install screen (NxThemeTool `install`).

On the Switch first: open NXThemes Installer, go to its remote-install screen and leave it
open. The installer listens on port 5000 (fixed), so no other sysmodule may hold that port;
sys-ftpd must be moved to another port (tools/deploy.json "port").

After the installer shows the received theme, install it there and restart the Switch.
If the console fails to boot afterwards: put the SD card in a PC and delete the part's folder,
/atmosphere/contents/<title ID>/ (0100000000001000 for the HOME Menu parts; the User page is
0100000000001013 and Player Select 0100000000001007, which break only their own screen).

The installer stops listening after each theme it receives (RemoteInstallPage.cpp:
UpdateServer -> StopServer); press "Start remote install" again for the next one.
--wait N retries for up to N seconds while the connection itself fails: refused (nothing
listening), timed out or unreachable (Switch asleep or off Wi-Fi). Nothing reaches the
installer in those cases; any other error fails at once.

Usage: python -I scripts/deploy_remote.py [part] [--wait SECONDS]   (default: home, no wait)
"""
import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import style  # noqa: E402
from deploy import settings  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DOTNET_DIR = Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "dotnet"
TITLE = {"user": "0100000000001013", "psl": "0100000000001007"}  # every other part: 0100000000001000
INSTALLER_PORT = 5000
MAX_SIZE = 2_000_000  # the installer rejects larger payloads
# Winsock errors from Socket.Connect: refused, timed out, host / network unreachable
NOT_CONNECTED = ("(10061)", "(10060)", "(10065)", "(10051)")


def send(theme: Path, host: str) -> tuple[int, list[str]]:
    env = dict(os.environ, DOTNET_ROOT=str(DOTNET_DIR), DOTNET_CLI_TELEMETRY_OPTOUT="1")
    r = subprocess.run([str(DOTNET_DIR / "dotnet.exe"), str(ROOT / "tools/nxthemetool/NxThemeTool.dll"),
                        "install", str(theme), host], capture_output=True, text=True, env=env)
    out = [l for l in (r.stdout + r.stderr).splitlines() if l.strip() and not l.startswith(("NxThemeTool - ", "Version 3"))]
    return r.returncode, out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("part", nargs="?", default="home")
    ap.add_argument("--wait", type=float, default=0, help="seconds to keep retrying while refused")
    args = ap.parse_args()
    part = args.part
    cfg = settings()
    host = cfg["host"]
    theme = style.out("out", f"{part}.nxtheme")  # build/light/out for STYLE=light
    if not theme.exists():
        raise SystemExit(f"{theme.relative_to(ROOT)} missing: run `make build STYLE={style.current()}`")
    size = theme.stat().st_size
    print(f"theme {theme.relative_to(ROOT)} ({size} bytes) -> NXThemes Installer at {host}:{INSTALLER_PORT}")
    if size > MAX_SIZE:
        raise SystemExit(f"too big for remote install ({size} > {MAX_SIZE} bytes)")
    if cfg["port"] == INSTALLER_PORT:
        raise SystemExit("tools/deploy.json uses port 5000 for FTP, which is the installer's port. "
                         "Move sys-ftpd to another port (config.ini) and update deploy.json.")
    # No connection probe: the installer reads any connection as the payload, and an empty one
    # makes it report "Unexpected data" and stop listening. NxThemeTool's own errors are enough;
    # each retry is a full send that only gets through once the installer listens.
    deadline = time.monotonic() + args.wait
    waiting = False
    while True:
        code, out = send(theme, host)
        # retry only when the failure was in Connect, i.e. no connection was ever made
        not_connected = (any(c in l for l in out for c in NOT_CONNECTED)
                         and any("Socket.Connect" in l or "DoConnect" in l for l in out))
        if not (not_connected and time.monotonic() < deadline):
            break
        if not waiting:
            print(f"    installer not reachable yet: retrying for up to {args.wait:.0f} s "
                  "(wake the Switch, open the remote-install screen, press Start remote install)", flush=True)
            waiting = True
        time.sleep(3)
    for l in out:
        print("   ", l)
    if code != 0 or any("error" in l.lower() or "didn't" in l.lower() for l in out):
        raise SystemExit("remote install failed")
    print(f"sent {time.strftime('%H:%M:%S')}: the installer has the theme. Install it on the Switch, "
          "restart, then `make screenshot`.")
    tid = TITLE.get(part, "0100000000001000")
    if tid == "0100000000001000":
        print(f"recovery if it doesn't boot: delete SD:/atmosphere/contents/{tid}/")
    else:
        print(f"recovery if that screen misbehaves: delete SD:/atmosphere/contents/{tid}/romfs/lyt/")


if __name__ == "__main__":
    main()
