# Clearpane theme

The sources of Clearpane, a dark, glassy theme for the Nintendo Switch HOME Menu and its system screens.

**To install the theme, use the Clearpane app:** [ComradeYano/clearpane](https://github.com/ComradeYano/clearpane).
It carries the patch sets built from these sources, installs and removes the theme with one button, and has the
pictures, the supported firmware and the recovery steps.

## What's here

| Folder | What it is |
| --- | --- |
| `src/themes/` | The theme, screen by screen: NXThemes layout patches (JSON), animation edit lists (`anims.json`), part-instance edits (`*.parts.json`) |
| `src/patches/` | Small additions to NxThemeTool (exelix's [SwitchThemeInjector](https://github.com/exelix11/SwitchThemeInjector)) that the pipeline uses |
| `src/panedump/` | A layout reader the verify scripts use |
| `design/screens/` | The approved design: one 1280×720 page per screen. Parts marked `data-bake` become the background images |
| `design/tokens.json` | Colours, type, the glass recipe, radii and the focus ring |
| `art/` | The wallpaper and the script that made it |
| `scripts/`, `Makefile` | The pipeline: backgrounds, the theme parts, the apps' own archives, a verify script for every patch, the screen-change colour patches, and the app's patch sets (with an audit that no Nintendo bytes are carried) |
| `fonts/` | Inter SemiBold, the system font, with its licence |

How to build it, and what it needs: `BUILDING.md`.

## Licences

- Code and theme data (the scripts, the `Makefile`, the layout JSON, the edit lists, the patches, the design pages):
  GPL-2.0-or-later (`LICENSE`).
- The art (the wallpaper, the backgrounds rendered from the design pages, the applet icons): CC BY 4.0
  (`LICENSE-ART.md`).
- Inter (`fonts/`): by The Inter Project Authors, under the SIL Open Font License 1.1 (`fonts/OFL.txt`).

No Nintendo files are in this repository, and none of its tools fetch them. Clearpane is not affiliated with or
endorsed by Nintendo; "Nintendo Switch" is used only to say what the theme is for.
