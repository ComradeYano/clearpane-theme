# Reads the patched POWER menu archive (build/out/applets/010000000000100C/SleepMenu.szs, the overlay applet's)
# back and checks every change in src/themes/powermenu/ (SleepMenu.json, .anims.json, .parts.json, .textures.json)
# landed, per design/proposals/PowerMenu.html + PowerMenuOptions.html (approved 2026-11-10 with a darker dim), and
# that nothing else in the archive changed. Light (build/light/out/..., stage 4): colours by role: white cards with black
# labels and a #1C1C1E icon (the glyph outline colour invisible white), the Invalid keys to match, no extra dim (the
# app's own stays), the note white at 86% on the dim. Exits 1 on any failure.
# Usage: powershell -File scripts/verify_powermenu.ps1
. (Join-Path $PSScriptRoot 'verify_overlay_common.ps1')

Write-Host "== SleepMenu.szs"
Open-Applet 'SleepMenu.szs'
# darker dim (user: "make the overlay that dims the entire screen a bit dimmer"): the app draws its dim itself, so the
# line L_Line_00 (first in N_Btn, behind every row) becomes a 30% black layer over the whole screen
$d = Pane $script:new 'SlpBase' 'L_Line_00'
Check 'dim layer L_Line_00 at y +420, scaled 4 x 1000 (x -120..1400, y -140..860)' ($d.Visible -and $d.PosX -eq 0 -and $d.PosY -eq 420 -and $d.ScaleX -eq 4 -and $d.ScaleY -eq 1000) "visible=$($d.Visible) pos=$($d.PosX),$($d.PosY) scale=$($d.ScaleX),$($d.ScaleY)"
Material "dim colour $(RoleRgba 'power-extra-dim') (MinLine)" 'MinLine' 'White1x1' '#00000000' (RoleRgba 'power-extra-dim')
KeysAre 'SlpBase_Sv' 'pane' 'L_Line_00' 'FLPA' 1 420
DrawOrder 'SlpBase' @('L_Line_00', 'L_BtnSlp', 'L_BtnOther', 'L_BtnCancel')
# every other separator off
foreach ($n in 1..9) { Hidden 'SlpBase' ("L_Line_{0:D2}" -f $n) }
# note: #EBEBF5 60%, its glyph outline (material black) black
Material "note $(RoleRgba 'power-note'), outline black" 'SlpBase' 'T_AsidePwr' '#00000000' (RoleRgba 'power-note')
# rows: always-shown card P_BtnDecideKey (#2D3038, pane alpha 230 = 90%, 380x70) with the ring plate P_BtnTouch
# (#0A84FF, 388x78) behind it, both rounded by the card mask; stock focus plate and four-bar cursor hidden
foreach ($l in 'MinBtnIcon', 'MinBtnNml') {
  SizeIs $l 'P_BtnDecideKey' 380 70
  Material "$l card $(RoleRgba 'popup-opaque')" $l 'P_BtnDecideKey' (RoleRgba 'popup-opaque-clear') (RoleRgba 'popup-opaque')
  $c = Pane $script:new $l 'P_BtnDecideKey'; Check "$l card pane alpha 230 (90%)" ($c.Alpha -eq 230) "alpha=$($c.Alpha)"
  UsdHas $l 'P_BtnDecideKey' @($off, 'S_RoundRadius=\[14\.0\]')
  SizeIs $l 'P_BtnTouch' 388 78
  Material "$l ring plate #0A84FF" $l 'P_BtnTouch' $blue[0] $blue[1]
  UsdHas $l 'P_BtnTouch' @($off, 'S_RoundRadius=\[18\.0\]')
  Hidden $l 'P_BtnBase'
  Hidden $l 'L_Cursor'
  DrawOrder $l @('P_BtnTouch', 'P_BtnDecideKey', 'P_BtnBase', 'N_BtnCnt')
  TextColour $l 'T_00' '#FFFFFFFF' (RoleRgba 'label')
  if ($light) {
    OvlMat $l 'T_00' 'label'
    foreach ($c in 4, 5) { KeysAre "${l}_Invalid" 'mat' 'T_00' 'FLMC' $c @(0, 0, 199) }; KeysAre "${l}_Invalid" 'mat' 'T_00' 'FLMC' 6 @(0, 0, 204)
  }
  # focus: the cursor's track drives the ring plate (scale held at 1) through G_BtnFocus; the decide flash drives the
  # hidden P_BtnBase (it would hide the card); touch shows the ring at full alpha
  Retargeted "${l}_FocusKey" @{ 'L_Cursor' = 'P_BtnTouch' } @{ 'P_BtnTouch FLPA 6' = 1; 'P_BtnTouch FLPA 7' = 1 }
  Retargeted "${l}_UnFocusKey" @{ 'L_Cursor' = 'P_BtnTouch' } @{ 'P_BtnTouch FLPA 6' = 1; 'P_BtnTouch FLPA 7' = 1 }
  Retargeted "${l}_DecideKey" @{ 'P_BtnDecideKey' = 'P_BtnBase' }
  KeysAre "${l}_FocusTouch" 'pane' 'P_BtnTouch' 'FLVC' 'alpha' @(0, 0, 255)
  KeysAre "${l}_UnFocusTouch" 'pane' 'P_BtnTouch' 'FLVC' 'alpha' @(255, 0)
  KeysAre "${l}_DecideTouch" 'pane' 'P_BtnTouch' 'FLVC' 'alpha' @(255, 255, 0)
  $want = @{ "${l}_FocusKey" = 'groups=G_BtnFocus entries=P_BtnTouch:0,P_BtnBase:0'; "${l}_UnFocusKey" = 'groups=G_BtnFocus entries=P_BtnTouch:0,P_BtnBase:0'
             "${l}_DecideKey" = 'groups=G_BtnKey entries=P_BtnBase:0'; "${l}_FocusTouch" = 'groups=G_BtnTouch entries=P_BtnTouch:0' }
  GroupsAre $l $want
  $g = @(& $py -I (Join-Path $root 'scripts/anim_groups.py') $script:szs $l | Where-Object { $_ -match '^group G_BtnFocus: ' })
  Check "$l group G_BtnFocus" ($g.Count -eq 1 -and $g[0] -eq 'group G_BtnFocus: P_BtnTouch,P_BtnBase') "$g"
}
if ($light) {
  OvlMat 'MinBtnIcon' 'P_Pict' 'glyph'; Check-MaterialCopies 'SlpBase' 'P_Pict' 'overlay-text-outline' 'glyph'
  foreach ($c in 4, 5) { KeysAre 'MinBtnIcon_Invalid' 'mat' 'P_Pict' 'FLMC' $c @(28, 28, 199) }; KeysAre 'MinBtnIcon_Invalid' 'mat' 'P_Pict' 'FLMC' 6 @(30, 30, 204)
}
PartsCheck 'src/themes/powermenu/SleepMenu.parts.json' 12
MasksCheck 'src/themes/powermenu/SleepMenu.textures.json' 1
Check-TouchPlates 'src/themes/powermenu/SleepMenu.json'
OnlyChanged @('timg/__Combined.bntx', 'blyt/SlpBase.bflyt', 'blyt/MinLine.bflyt', 'blyt/MinBtnIcon.bflyt', 'blyt/MinBtnNml.bflyt',
  'anim/MinBtnIcon_FocusKey.bflan', 'anim/MinBtnIcon_UnFocusKey.bflan', 'anim/MinBtnIcon_DecideKey.bflan',
  'anim/MinBtnIcon_FocusTouch.bflan', 'anim/MinBtnIcon_UnFocusTouch.bflan', 'anim/MinBtnIcon_DecideTouch.bflan',
  'anim/MinBtnNml_FocusKey.bflan', 'anim/MinBtnNml_UnFocusKey.bflan', 'anim/MinBtnNml_DecideKey.bflan',
  'anim/MinBtnNml_FocusTouch.bflan', 'anim/MinBtnNml_UnFocusTouch.bflan', 'anim/MinBtnNml_DecideTouch.bflan', 'anim/SlpBase_Sv.bflan'
  $(if ($light) { 'anim/MinBtnIcon_Invalid.bflan', 'anim/MinBtnNml_Invalid.bflan' }))
NoDarkAdditive
Finish
