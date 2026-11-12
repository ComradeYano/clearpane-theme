"""Which animations in an .szs touch the given panes or materials, and with which tracks?

Useful before patching a pane: a layout change only sticks if no animation overrides it
(anim_patch.py can freeze such tracks). Kind-2 (user data) tracks show as "unreadable".

Usage: python -I scripts/anim_touches.py <file.szs> <pane> [pane ...]
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from anim_patch import sarc_ranges  # noqa: E402
from bflan_dump import yaz0  # noqa: E402


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    szs, panes = Path(sys.argv[1]), set(sys.argv[2:])
    names = sorted(n for n in sarc_ranges(yaz0(szs.read_bytes())) if n.endswith(".bflan"))
    dump = Path(__file__).resolve().parent / "bflan_dump.py"
    found = False
    for n in names:
        out = subprocess.run([sys.executable, "-I", str(dump), str(szs), n], capture_output=True, text=True).stdout
        hits = [l.strip() for l in out.splitlines()
                if l.strip().split()[:1] and l.strip().split()[0] in ("pane", "mat") and len(l.split()) > 2 and l.split()[1] in panes]
        if hits:
            found = True
            print(n)
            for h in hits:
                print("    " + h[:130])
    if not found:
        print(f"no animation in {szs.name} touches {', '.join(sorted(panes))}")


if __name__ == "__main__":
    main()
