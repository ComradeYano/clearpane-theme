"""Read-only inventory of what the theme touches on the console's SD card, over FTP STAT listings (control connection
only: no data transfers, so sys-ftpd's throttling and the HOME Menu's open files don't matter).

Walks /atmosphere/contents/<id>/ for every title the theme or NXThemes Installer writes to (plus the installer's
update-check sysmodule), /atmosphere/exefs_patches/, /config/themes/ and /config/clearpane/ (Clearpane's install
record), and prints path, size per file.
Usage: python -I scripts/console_inventory.py [--json out.json]"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deploy import settings  # noqa: E402
from pull_screenshot import Ftp  # noqa: E402

TITLES = [
    "0100000000001000", "0100000000001001", "0100000000001002", "0100000000001003", "0100000000001004",
    "0100000000001005", "0100000000001006", "0100000000001007", "0100000000001008", "010000000000100C",
    "010000000000100D", "0100000000001012", "0100000000001013", "0100000000001015", "0100000000001048",
    "0100000000000811", "0100000000000039", "00FF007468656D65",
]
ROOTS = [f"/atmosphere/contents/{t}" for t in TITLES] + ["/atmosphere/exefs_patches", "/config/themes",
                                                          "/config/clearpane"]


def walk(f: Ftp, path: str, out: dict, depth: int = 0) -> None:
    for name, is_dir, size in f.ls(path):
        if name in (".", ".."):
            continue
        p = f"{path}/{name}"
        if is_dir:
            # 10 levels: the boot guard's stored sets (/config/clearpane/sets/<hash>/atmosphere/contents/<id>/romfs/lyt/)
            if depth < 10:
                walk(f, p, out, depth + 1)
        else:
            out[p] = size


def main() -> None:
    f = Ftp(settings())
    found = {}
    try:
        for root in ROOTS:
            walk(f, root, found)
    finally:
        f.quit()
    for p in sorted(found):
        print(f"{found[p]:>10}  {p}")
    print(f"{len(found)} files")
    if "--json" in sys.argv:
        Path(sys.argv[sys.argv.index("--json") + 1]).write_text(json.dumps(found, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
