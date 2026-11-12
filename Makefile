# Clearpane, a HOME Menu theme for the Switch. Run from the repo root with GNU Make (tools/make/bin/make.exe).
# Recipes run under cmd.exe; Python and PowerShell do the work.

# full path: `python` isn't always on PATH in the shell make runs from
PY      ?= $(LOCALAPPDATA)\Programs\Python\Python312\python.exe
PS      := powershell -NoProfile -ExecutionPolicy Bypass -File
# Plain `dotnet` resolves to Program Files (no SDK); the .NET 8 SDK is per-user.
DOTNET  ?= $(LOCALAPPDATA)\Microsoft\dotnet\dotnet.exe

SCREENS := Home LockScreen AllSoftware SystemSettings News UserPage PlayerSelect Album
HTML    := $(wildcard design/screens/*.html)
BAKE    := $(SCREENS:%=build/bake/%.png)
DDS     := $(SCREENS:%=build/bake/%.dds)
# the system font (`make font`, Phase 6 below); defined here because `pack` and `bundle` name it as a prerequisite
FONT_WEIGHT ?= SemiBold
FONT    := build/font/Inter-$(FONT_WEIGHT)-Clearpane.ttf

.PHONY: help wallpapers panes panemap banding clean build deploy deploy-all deploy-dry deploy-ftp screenshot screenshots font deploy-font applets-extract applets deploy-applets pack fade-patch deploy-fade-patch remove-fade-patch bundle bundle-fetch bundle-compare installer-icon installer-check installer-push installer-build installer-release deploy-installer patchset deploy-guard-test deploy-guard remove-guard guard-report guard-log public-export public-push

help:
	@echo make wallpapers   render previews + backgrounds, encode backgrounds to DXT1 DDS
	@echo make banding      measure DXT1 banding on the backgrounds
	@echo make panes        dump stock panes from systemData into design/panes
	@echo make panemap      draw reference vs stock-pane overlays into build/panemap
	@echo make build        Home .nxtheme + patched ResidentMenu.szs, then verify the patch
	@echo make deploy       send the theme to NXThemes Installer's remote-install screen (PART=..., WAIT=s)
	@echo make deploy-all   send several parts in one installer visit (PARTS="home set ...")
	@echo make pack         build + verify all seven parts, zip them with the font into build/pack/Clearpane.zip
	@echo make screenshot   pull the newest console screenshot over FTP
	@echo make screenshots  pull every new screenshot of the day over FTP, no restart needed
	@echo make font         Phase 6 system font: Inter Semi Bold, metrics matched to the stock font (HOME Menu + Ultrahand)
	@echo make deploy-font  upload that font to SD:/themes/Clearpane for NXThemes Installer
	@echo make deploy-ftp   direct FTP upload + reboot (only for files the menu has never opened)
	@echo make applets      patch + verify the apps' own archives;  make deploy-applets [ONLY=titleid,...]  upload them (FTP)
	@echo make fade-patch   HOME Menu fade colour exefs patch;  make deploy-fade-patch / remove-fade-patch (FTP)
	@echo make bundle       private SD-root backup of everything installed (never share);  bundle-fetch / bundle-compare
	@echo make installer-push   check, then push the installer fork (installer/) to GitHub;  installer-build waits + downloads
	@echo make installer-release TAG=v1.0.0 [DRY=1]  draft GitHub release of that build (you publish it)
	@echo make deploy-installer upload build/installer/Clearpane.nro to SD:/switch/Clearpane/ (FTP)
	@echo make patchset     the installer's patch set from the bundle (deltas, checks, audit) and the parts into installer/
	@echo make public-export    the theme's public repository in ../clearpane-theme (allowlist, commit, push check);  public-push also pushes
	@echo make clean        delete build/ outputs (keeps tools/)

# Phase 2: seven 1280x720 backgrounds, PNG + DDS
wallpapers: $(DDS)

build/bake/.rendered: $(HTML) scripts/render_screens.py art/wallpaper.png
	$(PY) -I scripts/render_screens.py
	@echo rendered> $@

$(BAKE): build/bake/.rendered ;

# backgrounds use the dithered fit (about 7 s each); icons keep the plain fit
build/bake/%.dds: build/bake/%.png scripts/dxt1.py
	$(PY) -I scripts/dxt1.py background $< $@

banding: $(BAKE)
	$(PY) -I scripts/check_banding.py

panes:
	$(PS) scripts/dump_panes.ps1

panemap:
	$(foreach s,$(SCREENS),$(PS) scripts/draw_pane_map.ps1 -Screen $(s) &&) echo done

# Phase 3: Home theme. `build` makes the .nxtheme and the patched .szs; `deploy` uploads and reboots.
ICONS := $(foreach i,nso news shop album share card controller settings power,icons/$(i).dds)

$(ICONS): design/screens/Home.html scripts/make_icons.py scripts/dxt1.py
	$(PY) -I scripts/make_icons.py

# PART picks the theme part: home (default), lock, ...  e.g. `make deploy PART=lock`
PART ?= home
SCREEN_home := Home
SCREEN_lock := LockScreen
SCREEN_apps := AllSoftware
SCREEN_set := SystemSettings
SCREEN_user := UserPage
SCREEN_news := News
SCREEN_psl := PlayerSelect
DEPS_psl :=
DEPS_home := $(ICONS)
DEPS_lock :=
DEPS_apps :=
DEPS_set :=
DEPS_user :=
DEPS_news :=

build: build/bake/$(SCREEN_$(PART)).dds $(DEPS_$(PART))
	$(PY) -I scripts/build_theme.py $(PART)
	$(PS) scripts/verify_$(PART).ps1

# deploy: send the .nxtheme to NXThemes Installer's remote-install screen (port 5000);
# install it on the Switch, then restart. WAIT=N keeps retrying for N seconds until the
# installer listens (e.g. `make deploy PART=lock WAIT=900`). Direct FTP upload (deploy-ftp)
# can't replace menu files the running HOME Menu has open, so it's kept only for first-time files.
deploy: build
	$(PY) -I scripts/deploy_remote.py $(PART)$(if $(WAIT), --wait $(WAIT))

# deploy-all: send several parts in one installer visit, each through `make deploy` with WAIT (default
# 1800 s). The installer stops listening after each theme: press A, then Start remote install again.
PARTS ?= home set user news psl
SELF := $(MAKE)
deploy-all:
	$(foreach p,$(PARTS),"$(SELF)" deploy PART=$(p) WAIT=$(or $(WAIT),1800) &&) echo all parts sent: $(PARTS)

# Phase 5: build and verify every part, then zip them with the font into build/pack/Clearpane.zip
# (scripts/pack.py; the apps' own files aren't .nxtheme parts and stay with `make deploy-applets`)
PACK_PARTS := home lock apps set news user psl
pack: $(FONT)
	$(foreach p,$(PACK_PARTS),"$(SELF)" build PART=$(p) &&) echo built: $(PACK_PARTS)
	$(PY) -I scripts/pack.py $(FONT) $(PACK_PARTS)

# Private reference bundle (scripts/bundle.py; 2026-11-11): everything the theme puts on this console's SD card, laid
# out like the SD root, with a manifest, an uninstaller and a README. NEVER SHARE IT: it holds patched copies of
# Nintendo's files. bundle-fetch copies the installer's own small files from the console (version hash, flags, its
# HOME Menu patch); bundle-compare reads the console's files back and compares. BUNDLE_FONT: the TTF installed on the
# console (the installer's BFTTF of it goes in): `make font`'s build.
BUNDLE_FONT ?= $(FONT)
bundle: $(BUNDLE_FONT) applets fade-patch
	$(foreach p,$(PACK_PARTS),"$(SELF)" build PART=$(p) &&) echo parts built: $(PACK_PARTS)
	$(PY) -I scripts/bundle.py build --font $(BUNDLE_FONT)
bundle-fetch:
	$(PY) -I scripts/bundle.py fetch$(if $(WAIT), --wait $(WAIT))
bundle-compare:
	$(PY) -I scripts/bundle.py compare$(if $(WAIT), --wait $(WAIT))

# Installer fork (installer/: its own git repository, a fork of NXThemes Installer; design/proposals/Release.md).
# tools/github.json holds your GitHub repository and token (git-ignored, never printed). installer-push runs the
# pre-push check first (history included) and refuses to push on any finding; the .nro is built by GitHub Actions.
UPSTREAM_BASE := 66ccc56c6370908cbc1b09059122004cbb6ee605
installer-icon:
	$(PY) -I scripts/make_installer_icon.py
# The patch set (deltas from the console's originals to the bundle's archives, fade patches, font) in the fork's
# RomFS, then an independent rebuild of every archive and the audit that no Nintendo bytes are carried. Then the
# parts for the parts-only install (stage 5: the seven parts without whole animations, plus their edit lists) and the
# check that they rebuild the bundle's theme-part archives exactly.
patchset:
	$(PY) -I scripts/patchset.py build
	$(PY) -I scripts/patchset.py parts
installer-check:
	$(PY) -I scripts/prepush_check.py installer --ref main --base $(UPSTREAM_BASE)
installer-push:
	$(PY) -I scripts/github_ci.py push
installer-build:
	$(PY) -I scripts/github_ci.py wait
	$(PY) -I scripts/github_ci.py fetch
# Stage 5: a draft GitHub release of main's checked build (TAG=v1.0.0, notes from design/release/TAG.md, DRY=1 sends
# nothing). Never published: you press Publish on GitHub.
installer-release:
	$(PY) -I scripts/github_ci.py release $(TAG)$(if $(DRY), --dry-run)
deploy-installer:
	$(PY) -I scripts/deploy_installer.py$(if $(WAIT), --wait $(WAIT))
# Release stage 4, the boot guard (design/proposals/BootGuard.md): its scenario test app, the module on its own
# (observing only, before Clearpane installs it), and taking the module off again. Ask before the first upload.
deploy-guard-test:
	$(PY) -I scripts/deploy_guard.py test$(if $(WAIT), --wait $(WAIT))
deploy-guard:
	$(PY) -I scripts/deploy_guard.py module$(if $(WAIT), --wait $(WAIT))
remove-guard:
	$(PY) -I scripts/deploy_guard.py remove-module
guard-report:
	$(PY) -I scripts/guard_check.py report
guard-log:
	$(PY) -I scripts/guard_check.py log

deploy-dry: build
	$(PY) -I scripts/deploy.py --dry-run

deploy-ftp: build
	$(PY) -I scripts/deploy.py

# Phase 6 (user OK 2026-11-09): Inter Semi Bold as the system font. fonts/ holds the official static TTF
# (Inter 4.1, SIL OFL, fonts/OFL.txt); make_font.py matches its vertical metrics to the stock font so text
# keeps its size. Install it on the Switch from NXThemes Installer's theme list, then restart.
# Recovery if the console won't boot: delete SD:/atmosphere/contents/0100000000000811/ on a PC.
# FONT_WEIGHT: fonts/Inter-<weight>.ttf from the same official Inter 4.1 zip (extras/ttf/). SemiBold is the
# installed one (the user tried Medium's build but kept SemiBold: "theme design is priority").
# --hhea-cap 0.70 (user, 2026-11-09: "ultrahand is fixed"): Ultrahand (stb_truetype) sizes text by hhea, the
# HOME Menu by OS/2 typo (Inter sets USE_TYPO_METRICS), so hhea alone is set for Ultrahand's capitals to come
# out at 0.70 x its font size like the stock font; typo/win keep the HOME Menu match. FONT_WEIGHT and FONT are set at
# the top.
font: $(FONT)
$(FONT): fonts/Inter-$(FONT_WEIGHT).ttf scripts/make_font.py
	$(PY) -I scripts/make_font.py $< $@ --name "Inter $(FONT_WEIGHT) Clearpane" --hhea-cap 0.70

deploy-font: $(FONT)
	$(PY) -I scripts/deploy_font.py --file $(FONT)$(if $(WAIT), --wait $(WAIT))

# The apps' own archives (User page and Player Select footers, the options menu, Controllers, Album, keyboard,
# overlay, the other system apps): `applets` patches and verifies them from the originals in build/applets/<title>/
# (your own console's files: see BUILDING.md; this repository holds none); deploy-applets uploads them over FTP.
# Getting the originals out of the console's own content needs its keys; those steps are in private.mk, which isn't
# published. Redo after a firmware update.
# the Album's grid gets the wallpaper through NxThemeTool's local "album" template (src/patches/), hence its DDS
applets: build/bake/Album.dds
	$(PY) -I scripts/build_applets.py
	$(PS) scripts/verify_applets.ps1
	$(PS) scripts/verify_options.ps1
	$(PS) scripts/verify_controllers.ps1
	$(PS) scripts/verify_album.ps1
	$(PS) scripts/verify_quicksettings.ps1
	$(PS) scripts/verify_powermenu.ps1
	$(PS) scripts/verify_notifications.ps1
	$(PS) scripts/verify_warnings.ps1
	$(PS) scripts/verify_zoomguide.ps1
	$(PS) scripts/verify_keyboard.ps1
	$(PS) scripts/verify_extras.ps1
	$(PS) scripts/verify_sysapps.ps1

deploy-applets: applets
	$(PY) -I scripts/deploy_applets.py$(if $(WAIT), --wait $(WAIT))$(if $(ONLY), --only $(ONLY))

# Screen-change fade colour (2026-11-11): Atmosphère exefs patches for the HOME Menu's and the themed apps' programs
# (scripts/fade_patch.py): the framework's code fader in the wallpaper's navy instead of the system theme's grey.
# Firmware 21.0.0 only (build IDs). The HOME Menu loads its patch after a restart, the apps when they open.
# Recovery: delete SD:/atmosphere/exefs_patches/clearpane_fade/ (or `make remove-fade-patch`), restart. The programs'
# ExeFS (build/exefs/<title>/main) come from your own console (BUILDING.md; private.mk here).
FADE_TIDS := 0100000000001000 0100000000001013 0100000000001007 0100000000001003 010000000000100D 0100000000001008 \
             0100000000001001 0100000000001002 0100000000001004 0100000000001005 0100000000001006 0100000000001012 \
             0100000000001015 0100000000001048
FADE_NSOS := $(FADE_TIDS:%=build/exefs/%/main)
FADE_OUT := build/out/exefs/clearpane_fade
fade-patch: $(FADE_NSOS)
	$(PY) -I scripts/fade_patch.py build $(FADE_OUT)
	$(PY) -I scripts/fade_patch.py check $(FADE_OUT)
deploy-fade-patch: fade-patch
	$(PY) -I scripts/fade_patch.py deploy $(FADE_OUT)$(if $(WAIT), --wait $(WAIT))$(if $(ONLY), --only $(ONLY))
remove-fade-patch:
	$(PY) -I scripts/fade_patch.py remove$(if $(WAIT), --wait $(WAIT))

# newest Capture-button screenshot from the SD card into build/console/ (read-only FTP)
screenshot:
	$(PY) -I scripts/pull_screenshot.py $(SCREEN_$(PART))

# every screenshot of the newest album day not fetched yet, named by applet (Menu, UserPage, PlayerSelect);
# no restart needed: the script waits out sys-ftpd's short refusals (SINCE=HHMMSS to start later)
screenshots:
	$(PY) -I scripts/pull_screenshot.py all$(if $(SINCE), --since $(SINCE))

clean:
	if exist build rmdir /s /q build

# The theme's public repository (stage 5, design/proposals/PublicRelease.md): scripts/public_export.py copies what
# public/allowlist.txt allows into ../clearpane-theme (its own git history), commits, and runs the push check;
# public-push also pushes it.
public-export:
	$(PY) -I scripts/public_export.py export
public-push:
	$(PY) -I scripts/public_export.py push

# Steps that read the console's own content with its keys stay out of the public repository
-include private.mk
