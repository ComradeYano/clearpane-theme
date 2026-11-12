"""Phase 5: zip the theme for a clean install through NXThemes Installer.

build/pack/Clearpane.zip holds:
  themes/Clearpane/<part>.nxtheme     the seven theme parts (built and verified by `make pack` first)
  themes/Clearpane/<font>.ttf         the system font (Phase 6) + fonts/OFL.txt, its licence

Not published: the parts carry whole animations (Nintendo's keyframes next to ours), so the release ships no Themezer
pack (design/proposals/PublicRelease.md, decision 2). Clearpane installs the parts from edit lists instead.
  README.txt                          install order and recovery

The apps' own files (User page / Player Select footers, software options, Controllers, Album, Quick Settings,
POWER menu, pop-ups, warnings) aren't .nxtheme parts: they're patched copies of Nintendo's archives, kept out of the
pack and sent with `make deploy-applets` (the installer's Uninstall deletes them with the parts).

Usage (repo root): python -I scripts/pack.py <font.ttf> <part> [<part> ...]
"""
import sys
import zipfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "pack" / "Clearpane.zip"
NAMES = {"home": "HOME Menu", "lock": "Lock screen", "apps": "All Software", "set": "System Settings",
         "news": "News", "user": "User page", "psl": "Player Select"}

README = """Clearpane theme for the Switch HOME Menu ({day})

Install (NXThemes Installer):
1. Copy the themes/Clearpane folder to the SD card's /themes folder.
2. In NXThemes Installer, install each part from the list:
{parts}
3. Optional: install the font {font} from the same list.
4. Restart the console.

The apps' own screens (User page and Player Select footers, software options, Controllers, Album, Quick Settings,
POWER menu, pop-up notifications, warning screens) aren't part of this pack: send them with `make deploy-applets`
after installing (the installer's Uninstall removes them too).

If the console doesn't boot after installing, on a PC delete:
  SD:/atmosphere/contents/0100000000001000/   (HOME Menu parts)
  SD:/atmosphere/contents/0100000000000811/   (font)
and for a screen that misbehaves, its own folder (User page 0100000000001013, Player Select 0100000000001007).
"""


def main() -> None:
    font, parts = Path(sys.argv[1]), sys.argv[2:]
    missing = [p for p in parts if not (ROOT / "build" / "out" / f"{p}.nxtheme").exists()]
    if missing or not font.exists():
        raise SystemExit(f"missing: {', '.join(missing + ([] if font.exists() else [str(font)]))} (run make pack)")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for p in parts:
            z.write(ROOT / "build" / "out" / f"{p}.nxtheme", f"themes/Clearpane/Clearpane-{p}.nxtheme")
        z.write(font, f"themes/Clearpane/{font.name}")
        z.write(ROOT / "fonts" / "OFL.txt", "themes/Clearpane/OFL.txt")
        listing = "\n".join(f"   Clearpane-{p}.nxtheme  ({NAMES.get(p, p)})" for p in parts)
        z.writestr("README.txt", README.format(day=date.today().isoformat(), parts=listing, font=font.name))
    with zipfile.ZipFile(OUT) as z:
        for i in z.infolist():
            print(f"  {i.filename:55} {i.file_size:>10,}")
    print(f"{OUT.relative_to(ROOT)} {OUT.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
