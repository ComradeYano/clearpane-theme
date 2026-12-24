# Building the theme

The pipeline runs on Windows (PowerShell, cmd and GNU Make). It turns the sources into everything the theme puts on
an SD card, and into the patch sets the Clearpane app installs from.

## What you need

- Python 3.12, with `numpy`, `Pillow` and `playwright` (Chromium, for rendering the design pages).
- The .NET 8 SDK.
- GNU Make.
- NxThemeTool: clone [exelix11/SwitchThemeInjector](https://github.com/exelix11/SwitchThemeInjector) at commit
  `66ccc56` (NXThemes Installer 3.0.2) into `tools/SwitchThemeInjector`, apply `src/patches/*.patch`, and build
  NxThemeTool into `tools/nxthemetool/`.
- **Your own console's files.** This repository has none, and none of its tools fetch them:
  - the HOME Menu, User page and Player Select archives: run NXThemes Installer's "Extract home menu" on the
    Switch, then copy everything in `SD:/themes/systemData` into `systemData/` here (it stays out of git);
  - the other apps' archives, in `build/applets/<title>/romfs/lyt/`;
  - the programs' ExeFS `main`, in `build/exefs/<title>/main` (for the screen-change colour patches and the build
    IDs).

  Getting these out of the console's content needs that console's own keys. They must match the firmware you build
  for: the pipeline checks hashes and refuses files it doesn't expect.

## Steps

The first three build the dark style; add `STYLE=light` for the light one, which goes into `build/light/`. The other
four cover both styles.

| Command | What it does |
| --- | --- |
| `make wallpapers` | Renders the design pages and encodes the backgrounds (DXT1) |
| `make build PART=home` | One theme part (`home`, `lock`, `apps`, `set`, `news`, `user`, `psl`), then its verify script |
| `make applets` | The apps' own archives, each checked by its verify script |
| `make fade-patch` | The screen-change colour patches; refuses program code it doesn't recognise |
| `make font` | Inter SemiBold with the system font's vertical metrics |
| `make bundles` | Everything as it lands on the SD card, one folder per style in `build/bundle/`. They hold patched Nintendo files: never share them |
| `make patchset` | The app's patch set and parts, from both bundles: deltas against the originals, each re-applied and audited so no stretch of an original is carried; the parts checked against the bundles |

The patch set goes into the app's repository: clone [ComradeYano/clearpane](https://github.com/ComradeYano/clearpane)
into `installer/` first. `make patchset` writes `installer/SwitchThemesNX/romfs/clearpane/`, and the app builds in
GitHub Actions.

## After a firmware update

1. Get the new firmware's files from your console.
2. `make applets` for each style, `make fade-patch` (it stops if the code changed shape), and check the screens on the
   console in both.
3. `make bundles`, then `make patchset`, then a new app build.

Apps that Nintendo didn't change keep the same original hashes, so their part of the set carries over.
