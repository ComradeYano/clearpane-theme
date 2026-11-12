"""List the files that differ between two .szs archives (names only), one per line, sorted:
'name' changed, '+name' only in the second archive, '-name' only in the first.

Usage: python -I scripts/sarc_changed.py <stock.szs> <patched.szs>
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bflan_dump as bd  # noqa: E402


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    a = bd.sarc(bd.yaz0(Path(sys.argv[1]).read_bytes()))
    b = bd.sarc(bd.yaz0(Path(sys.argv[2]).read_bytes()))
    for n in sorted(set(a) | set(b)):
        if n not in b:
            print(f"-{n}")
        elif n not in a:
            print(f"+{n}")
        elif a[n] != b[n]:
            print(n)


if __name__ == "__main__":
    main()
