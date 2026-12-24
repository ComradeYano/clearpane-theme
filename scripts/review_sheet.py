"""The light style's review sheets (design/proposals/LightStyle.md, section 4): every themed screen's dark render next
to its light render, grouped by area, one PNG per area in build/review/light/.

Dark: today's dark render of the same source, made fresh for the review (build/light/dark/; the proposals' are
pixel-identical to design/reference/, the main screens' show the console rounds that design/reference/ predates).
Light: `render_screens.py --style light` (build/light/preview, build/light/proposals/preview). Kit: light/screens
rendered as they are (build/light/kit/preview), only for the seven main screens, to compare colours (their layout
predates the console rounds; today's dark source wins).

Run after the renders (LightStyle.md section 4 lists the commands). Usage: python -I scripts/review_sheet.py
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "review" / "light"
FONT = ROOT / "fonts" / "Inter-SemiBold.ttf"
SCALE = 0.5
W, H = int(1280 * SCALE), int(720 * SCALE)
PAD, GAP = 32, 24
BG, INK, INK2 = (242, 242, 247), (0, 0, 0), (60, 60, 67)

D_SCR, L_SCR, K_SCR = "build/light/dark/screens/preview", "build/light/preview", "build/light/kit/preview"
D_PRO, L_PRO = "build/light/dark/proposals/preview", "build/light/proposals/preview"


def screen(name, note, kit=True):
    return (name, note, f"{D_SCR}/{name}.png", f"{L_SCR}/{name}.png", f"{K_SCR}/{name}.png" if kit else None)


def proposal(name, note):
    return (name, note, f"{D_PRO}/{name}.png", f"{L_PRO}/{name}.png", None)


SHEETS = [
    ("1-main-screens", "1. Main screens", "the seven theme parts; Player Select's icon editor belongs to its part", [
        screen("Home", "Daylight, light glass dock, black title (2.3: the code's palette colour times black), #1C1C1E icons and status bar"),
        screen("LockScreen", "the kit's date and prompt colours"),
        screen("AllSoftware", "cards white 90%, name bubble a card"),
        screen("SystemSettings", "rim-less sidebar as dark; white scroll-edge band (kit); content shows the dark source's state (Basic Black ticked)"),
        screen("News", "story cards white 90%"),
        screen("UserPage", "online dot #34C759"),
        screen("PlayerSelect", "our dim becomes the light dim; the sheet light glass"),
        proposal("PslEditIcon", "Player Select's icon editor: focused row a card on Daylight, OK an accent fill"),
        proposal("PslCharacter", "selected cell: the accent at the stock 50%"),
        proposal("PslBackground", "as Character/Mii"),
    ]),
    ("2-home-dialogs-and-other-screens", "2. HOME Menu dialogs and other screens", "qlaunch's own dialogs, the options menu, and the seven other HOME Menu screens", [
        proposal("CloseSoftware", "popup white 90%, buttons #767680 at 12%; the menu's own dim (stock) stays"),
        proposal("GameOptions", "our dim becomes the light dim; the pill keeps the sheet's colour at its fixed 19.6%"),
        proposal("SystemApp", "the seven other screens (Virtual Game Cards, transfers, notices, gift, licence) share this look: sheet 5"),
    ]),
    ("3-overlay", "3. Overlay", "Quick Settings, POWER menu, pop-ups, warning screens", [
        proposal("QuickSettings", "panel white 96%, focused card white over the blue ring plate; track #787880 at 36%; knob #1C1C1E"),
        proposal("PowerMenu", "the app's own dim only (no extra 30%); the note on the dim stays white at 86%"),
        proposal("PowerMenuOptions", "focused card = white 90% over the blue ring plate"),
        proposal("Notification", "toast a popup"),
        proposal("NotificationVolume", "speaker glyph #1C1C1E, track #C7C7CC"),
        proposal("CurtainLowBattery", "the overlay's black curtain stays; red #FF3B30"),
        proposal("CurtainHighTemperature", "unchanged"),
        proposal("CurtainVR", "unchanged: on the black curtain"),
    ]),
    ("4-apps-and-keyboard", "4. Apps and keyboard", "Album, Controllers, the software keyboard", [
        screen("Album", "video badge stays a dark capsule on the picture", kit=False),
        proposal("AlbumDelete", "panel a popup; meter track iOS light fill, used space #1C1C1E; Delete an accent fill"),
        proposal("AlbumDeletePopup", "full-screen view and its dim stock; hints kept white here (open point)"),
        proposal("Controllers", "sheet a popup; the system's dim stays (stage 0 photo)"),
        proposal("ControllersHelp", "Nintendo's 6% panels: black at that alpha"),
        proposal("ControllersFind", "tiles and buttons #767680 at 12%; player lamps #1C1C1E"),
        proposal("ControllersAlert", "both dims the app's own"),
        proposal("Keyboard", "iOS light keyboard; input-mode label black over the blue underline (blue would read 2.5:1)"),
    ]),
    ("5-system-apps", "5. System apps", "representative: the shared parts as built, not one app (no dark mockup or shot exists)", [
        proposal("SystemApp", "gradient: Daylight's four-corner fit; side panel white 56% flat; focus plate a card"),
        proposal("SystemDialog", "the approved popup; the app's own dim stays"),
    ]),
]


def font(size):
    return ImageFont.truetype(str(FONT), size)


def tile(path):
    p = ROOT / path
    if not p.exists():
        im = Image.new("RGB", (W, H), (200, 200, 205))
        ImageDraw.Draw(im).text((16, 16), f"missing: {path}", fill=INK, font=font(18))
        return im
    return Image.open(p).convert("RGB").resize((W, H), Image.LANCZOS)


def build(slug, title, subtitle, rows):
    cols = 3 if any(r[4] for r in rows) else 2
    width = PAD * 2 + cols * W + (cols - 1) * GAP
    head, cap, label_h = 124, 62, 34
    height = head + label_h + len(rows) * (cap + H + GAP) + PAD
    sheet = Image.new("RGB", (width, height), BG)
    d = ImageDraw.Draw(sheet)
    d.text((PAD, 24), f"Light style review: {title}", fill=INK, font=font(34))
    d.text((PAD, 66), subtitle + ".", fill=INK2, font=font(18))
    d.text((PAD, 90), "Full-size renders: build/light/preview, build/light/proposals/preview.", fill=INK2, font=font(16))
    labels = ["Dark (today's source)", "Light (proposal)", "Light kit (colours only; layout predates the console rounds)"]
    for c in range(cols):
        d.text((PAD + c * (W + GAP), head), labels[c], fill=INK2, font=font(18))
    y = head + label_h
    for name, note, dark, light, kit in rows:
        d.text((PAD, y + 4), name, fill=INK, font=font(24))
        d.text((PAD, y + 34), note, fill=INK2, font=font(17))
        y += cap
        for c, path in enumerate([dark, light, kit][:cols]):
            x = PAD + c * (W + GAP)
            if path:
                sheet.paste(tile(path), (x, y))
                d.rectangle((x - 1, y - 1, x + W, y + H), outline=(200, 200, 206))
        y += H + GAP
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"{slug}.png"
    sheet.save(out, optimize=True)
    print(f"{out.relative_to(ROOT)}: {len(rows)} screens, {width}x{height}")


def main():
    for sheet in SHEETS:
        build(*sheet)


if __name__ == "__main__":
    main()
