# Reads back the other system apps' patched archives (account sign-in 1001, amiibo settings 1002, data management
# 1004, error screens 1005, network connection 1006, first-time setup 1012, maintenance 1015, GameShare 1048;
# build/out/applets/<tid>/; build/light/out/... for STYLE=light, colours by role) and checks the generic passes (src/themes/extras/extras.json for their own archives,
# src/themes/sysapps/ for their common.szs) landed: blue ring, wallpaper-gradient background with every background
# fade held, side panel glass tint, header rule off, grey separators, the approved popups (glass box, #1C1C1E cards at
# 86% from the start, white labels, separators off), footer without lines or console icon, navy fader backdrop, plus
# the accent, palette lock and tap plates; nothing but layouts and the listed animations changed. Exits 1 on failure.
# Usage: powershell -File scripts/verify_sysapps.ps1 [-Group 2-3]    (every app; a group is every n-th app, here the
# second of three: the Makefile runs 1-3, 2-3 and 3-3 side by side, together every app once)
param([string]$Group = '1-1')
if ($Group -notmatch '^([1-9])-([1-9])$' -or [int]$Matches[1] -gt [int]$Matches[2]) { Write-Host "  FAIL  -Group $Group (want 1-1, 2-3, ...)"; exit 1 }
$groupNo = [int]$Matches[1]; $groupsOf = [int]$Matches[2]
. (Join-Path $PSScriptRoot 'verify_overlay_common.ps1')
function Has($file) { $script:new.ContainsKey("blyt/$file.bflyt") }
function HasAnim($a) {
  # (PaneDump's dictionary holds layouts only: ask the archive itself)
  $out = & $py -I -c "import sys; sys.path.insert(0, r'$root\scripts'); from anim_patch import sarc_ranges; from bflan_dump import yaz0; from pathlib import Path; print('anim/$a.bflan' in sarc_ranges(yaz0(Path(r'$($script:szs)').read_bytes())))"
  "$out".Trim() -eq 'True'
}
function RadiusIs($file, $pane, $r) { $u = Usd $file $pane; Check "$file $pane radius $r" ($u -match "S_RoundRadius=\[$r\.0\]") $u.Trim() }
$gradient = @('wall-fit-tl', 'wall-fit-tr', 'wall-fit-bl', 'wall-fit-br' | ForEach-Object { RoleRgba $_ }) -join ' '

function Check-Generic($src) {
  Check-Cursor
  if (Has 'BgNml') {
    $u = Usd 'BgNml' 'P_Bg_00'; Check 'background palette off' ($u -match 'C_W=\[0, 0, 0, 0\]' -and $u -match 'C_B=\[0, 0, 0, 0\]') $u.Trim()
    $p = Pane $script:new 'BgNml' 'P_Bg_00'
    Check "background wallpaper gradient $gradient" (($p.VertexColors -join ' ') -eq $gradient -and $p.MatBack -eq '#FFFFFFFF') "$($p.VertexColors -join ' ') white=$($p.MatBack)"
  }
  if (Has 'BgNav_Root') { PaletteOff 'BgNav_Root' 'P_NavBg'; Material "side panel glass tint $(RoleRgba 'flat-glass')" 'BgNav_Root' 'P_NavBg' (RoleRgba 'flat-glass') (RoleRgba 'flat-glass') }
  if (Has 'LineHeader_Root') { Hidden 'LineHeader_Root' 'P_Line' }
  if (Has 'Line_Root') { PaletteOff 'Line_Root' 'P_Line'; Material "separator $(RoleRgba 'separator-line')" 'Line_Root' 'P_Line' (RoleRgba 'separator-line-clear') (RoleRgba 'separator-line') }
  Check-TouchPlates $src
  # accent_patch.py check reports "0 of 0" as a failure: only where the stock archive has accent panes
  $plan = @(& $py -I (Join-Path $root 'scripts/accent_patch.py') plan $script:stockSzs (Join-Path $root $src)) | Select-Object -Last 1
  if ($plan -notmatch '^0 panes') { Check-Accent $src }
  Check-Lock $src
}

$apps = @(
  @('0100000000001001', 'Account sign-in', @('Auth')), @('0100000000001002', 'amiibo settings', @('dataDelete', 'entry', 'initialize')),
  @('0100000000001004', 'Data management', @('DataErase')), @('0100000000001005', 'Error screens', @('Error')),
  @('0100000000001006', 'Network connection', @('NetConnect')), @('0100000000001012', 'First-time setup', @()),
  @('0100000000001015', 'Maintenance', @('maintenance')), @('0100000000001048', 'GameShare', @('Splay')))
for ($k = $groupNo - 1; $k -lt $apps.Count; $k += $groupsOf) {
  $a = $apps[$k]; $tid = $a[0]
  foreach ($arc in $a[2]) {
    Write-Host "== $($a[1]) $arc.szs ($tid)"
    Open-Applet "$arc.szs"
    Check-Generic 'src/themes/extras/extras.json'
    $anims = @()
    if (Has 'BgNml') {
      Check-FrozenAlpha @('BgNml_In', 'BgNml_Out'); Check-FrozenTrack 'BgNml_Color' 'P_Bg_00' 'FLVC' 'alpha' 255
      $anims = @('anim/BgNml_In.bflan', 'anim/BgNml_Out.bflan', 'anim/BgNml_Color.bflan')
    }
    $got = @(& $py -I (Join-Path $root 'scripts/sarc_changed.py') $script:stockSzs $script:szs)
    $odd = @($got | Where-Object { $_ -notmatch '^blyt/' -and $_ -notin $anims })
    Check "$($arc).szs: only layouts$(if ($anims.Count) { ' and the background fades' }) changed" ($LASTEXITCODE -eq 0 -and $odd.Count -eq 0 -and $got.Count -ge 1) "$($got.Count) changed; unexpected: $($odd -join ',')"
  }
  Write-Host "== $($a[1]) common.szs ($tid)"
  Open-Applet 'common.szs'
  Check-Generic 'src/themes/sysapps/common.json'
  # footer: lines and console icon off, hints 5 px up with head spacer 6 (as the other apps)
  foreach ($n in 'L_Line_00', 'L_Line_01', 'L_Line_02', 'L_Ctrl') { $p = Pane $script:new 'FooterAll' $n; Check "footer $n scale 0" ($p.ScaleX -eq 0 -and $p.ScaleY -eq 0) "scale=$($p.ScaleX),$($p.ScaleY)" }
  $p = Pane $script:new 'FooterBtn' 'N_HeadPadding'; Check 'footer head spacer 6' ($p.Width -eq 6 -and $p.Height -eq 6) "size=$($p.Width)x$($p.Height)"
  # popups: glass box #2D3038 at 90% rounded 28; buttons #1C1C1E cards (pane alpha 220, focus fades held), white labels
  $p = Pane $script:new 'DBaseNml' 'P_Base'; $u = Usd 'DBaseNml' 'P_Base'
  Check "popup glass box $(RoleRgba 'popup')" (($p.VertexColors | Where-Object { $_ -ne (RoleRgba 'popup') }).Count -eq 0 -and $u -match 'S_RoundRadius=\[28\.0\]' -and $u -match 'C_W=\[0, 0, 0, 0\]') "$($p.VertexColors -join ' ') $($u.Trim())"
  Material "popup button card $(RoleRgba 'popup-row-p220')" 'BtnDialogNml' 'P_BtnBase' (RoleRgba 'popup-row-p220-clear') (RoleRgba 'popup-row-p220')
  RadiusIs 'BtnDialogNml' 'P_BtnBase' 14
  $p = Pane $script:new 'BtnDialogNml' 'P_BtnBase'; Check 'popup button card shown from the start (pane alpha 220)' ($p.Alpha -eq 220) "alpha=$($p.Alpha)"
  KeysAre 'BtnDialogNml_FocusKey' 'pane' 'P_BtnBase' 'FLVC' 'alpha' 220; KeysAre 'BtnDialogNml_UnFocusKey' 'pane' 'P_BtnBase' 'FLVC' 'alpha' 220
  foreach ($d in 'DBtnNml1', 'DBtnNml2', 'DBtnTop1Btm1', 'DBtnTop1Btm2') { if (Has $d) { Hidden $d 'L_Line_00' } }
  $anims = @('anim/BtnDialogNml_FocusKey.bflan', 'anim/BtnDialogNml_UnFocusKey.bflan')
  if (Has 'SystemAppletFader') { PaletteOff 'SystemAppletFader' 'P_Base'; Material "fader backdrop $(RoleRgba 'fade')" 'SystemAppletFader' 'P_Base' (RoleRgba 'fade') (RoleRgba 'fade') }
  if (Has 'BgNml') { Check-FrozenAlpha @('BgNml_In', 'BgNml_Out'); Check-FrozenTrack 'BgNml_Color' 'P_Bg_00' 'FLVC' 'alpha' 255; $anims += 'anim/BgNml_In.bflan', 'anim/BgNml_Out.bflan', 'anim/BgNml_Color.bflan' }
  if (HasAnim 'BaseBg_In') { Check-FrozenAlpha @('BaseBg_In', 'BaseBg_Out'); $anims += 'anim/BaseBg_In.bflan', 'anim/BaseBg_Out.bflan' }
  if (HasAnim 'BaseBlurBg_Out') { Check-FrozenTrack 'BaseBlurBg_Out' 'N_Root' 'FLVC' 'alpha' 255; $anims += 'anim/BaseBlurBg_Out.bflan' }
  PartsCheck 'src/themes/sysapps/common.parts.json' 1
  $got = @(& $py -I (Join-Path $root 'scripts/sarc_changed.py') $script:stockSzs $script:szs)
  $odd = @($got | Where-Object { $_ -notmatch '^blyt/' -and $_ -notin $anims })
  Check 'common.szs: only layouts and the held fades changed' ($LASTEXITCODE -eq 0 -and $odd.Count -eq 0 -and $got.Count -ge 1) "$($got.Count) changed; unexpected: $($odd -join ',')"
}
Finish
