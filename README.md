# Clearpane theme

The sources of Clearpane, a glassy theme for the Nintendo Switch HOME Menu and its system screens, in dark and light.

**To install the theme, use the Clearpane app:** [ComradeYano/clearpane](https://github.com/ComradeYano/clearpane).
It carries the patch sets built from these sources, installs and removes the theme with one button, and has the
pictures, the supported firmware and the recovery steps.

## What's here

| Folder | What it is |
| --- | --- |
| `src/themes/` | The theme, screen by screen: NXThemes layout patches (JSON), animation edit lists (`anims.json`), part-instance edits (`*.parts.json`) |
| `src/patches/` | Small additions to NxThemeTool (exelix's [SwitchThemeInjector](https://github.com/exelix11/SwitchThemeInjector)) that the pipeline uses |
| `src/panedump/` | A layout reader the verify scripts use |
| `design/screens/` | The design: one 1280×720 page per screen, with `light.css` for the light style. Parts marked `data-bake` become the background images; the rest is the look to aim for, and the console differs in places (News keeps its own grid, the lock screen its own clock) |
| `design/roles.json` | Every colour by its role, dark and light. The patches in `src/themes/` name roles (`"@card"`), not colours |
| `design/tokens.json` | The dark design's colours, type, glass recipe, radii and focus ring |
| `art/`, `light/art/` | The dark and the light wallpaper, and the scripts that made them |
| `scripts/`, `Makefile` | The pipeline: backgrounds, the theme parts, the apps' own archives, a verify script for every patch, the screen-change colour patches, and the app's patch sets (with an audit that no Nintendo bytes are carried) |
| `fonts/` | Inter SemiBold, the system font, with its licence |

How to build it, and what it needs: `BUILDING.md`.

## Licences

- Code and theme data (the scripts, the `Makefile`, the layout JSON, the edit lists, the patches, the design pages):
  GPL-2.0-or-later (`LICENSE`).
- The art (the wallpapers, the backgrounds rendered from the design pages, the applet icons): CC BY 4.0
  (`LICENSE-ART.md`).
- Inter (`fonts/`): by The Inter Project Authors, under the SIL Open Font License 1.1 (`fonts/OFL.txt`).

No Nintendo files are in this repository, and none of its tools fetch them. Clearpane is not affiliated with or
endorsed by Nintendo; "Nintendo Switch" is used only to say what the theme is for.
