# Reads the patched Quick Settings archives (build/out/applets/010000000000100C/MiniSet.szs and common.szs, the
# overlay applet's) back and checks every change in src/themes/quicksettings/ (MiniSet.json, MiniSet.anims.json,
# MiniSet.parts.json, common.json) landed, per design/proposals/QuickSettings.html (approved 2026-11-10), and that
# nothing else in either archive changed. Light (build/light/out/..., stage 4): colours by role; the overlay doesn't
# follow the system setting, so every text and icon on the white panel has its own light material (label / glyph /
# secondary, the glyph outline colour invisible white), the status bar as HOME's light one, the rows' Invalid keys and
# the knob's touch keys in light's colours. Exits 1 on any failure.
# Usage: powershell -File scripts/verify_quicksettings.ps1
. (Join-Path $PSScriptRoot 'verify_overlay_common.ps1')

Write-Host "== MiniSet.szs"
Open-Applet 'MiniSet.szs'
# panel: floating x 836-1264, y 16-704, #2D3038 / white at 96% (UI review 2026-12-23, both styles; round 5 was opaque,
# user: "make the box slightly transparent", round 6 85%, round 7 90%, at which the HOME Menu read through the text),
# drawn by the 1 px edge pane P_BgEdgeNormal made into the panel (no user data, so no S_Type: it honours its alpha,
# round 5 drew it opaque) with P_LineU's material (textured: the rounded panel mask, mirror wrap, coordinates 0-2;
# MiniSet.parts.json), the colour in that material, vertex colours white at alpha 245, pane alpha 255. P_Bg (S_Type; it
# let the HOME Menu through whatever its alpha, rounds 2-4) hidden.
Hidden 'MinBase' 'P_Bg'
$e = Pane $script:new 'MinBase' 'P_BgEdgeNormal'
# (PaneDump centres count from the screen's middle, y up: 410, 0 = screen x 1050, y 360)
Check 'panel = edge pane (right-edge origin at x +214), 428x688 at x 836-1264, y 16-704' ($e.Visible -and $e.ScaleX -eq 1 -and $e.ScaleY -eq 1 -and [math]::Abs($e.Width - 428) -lt 0.01 -and [math]::Abs($e.Height - 688) -lt 0.01 -and $e.PosX -eq 214 -and $e.PosY -eq 0 -and $e.CenterX -eq 410 -and $e.CenterY -eq 0) "visible=$($e.Visible) scale=$($e.ScaleX),$($e.ScaleY) size=$($e.Width)x$($e.Height) centre=$($e.CenterX),$($e.CenterY) from the screen's middle"
Check 'panel at 96%: vertex colours white at alpha 245, pane alpha 255' (($e.VertexColors -join ',') -eq '#FFFFFFF5,#FFFFFFF5,#FFFFFFF5,#FFFFFFF5' -and $e.Alpha -eq 255) "$($e.VertexColors -join ',') alpha=$($e.Alpha)"
Material "panel colour $(RoleRgba 'popup-opaque') (P_LineU)" 'MinBase' 'P_BgEdgeNormal' (RoleRgba 'popup-opaque-clear') (RoleRgba 'popup-opaque')
# footer frame: the overlay fits Back / OK to it (buttons' right edge = frame right - 42 x W/1280, ink 22 px in);
# 419.5 wide about x 1050 puts OK's ink at x 1224, where Off's ends (round 7 photo: 460 gave 1243)
$f = Pane $script:new 'MinBase' 'N_Footer'
Check 'footer frame 419.5x72 (OK ends at x 1224, in line with Off)' ([math]::Abs($f.Width - 419.5) -lt 0.01 -and $f.Height -eq 72 -and $f.PosX -eq 0 -and $f.PosY -eq -360) "size=$($f.Width)x$($f.Height) pos=$($f.PosX),$($f.PosY)"
$out = @(& $py -I (Join-Path $root 'scripts/prt_patch.py') check $script:szs $script:stockSzs (Join-Path $root 'src/themes/quicksettings/MiniSet.parts.json'))
$out | ForEach-Object { Write-Host $_ }
$bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
if ($bad) { $script:fail += $bad } elseif ($LASTEXITCODE -ne 0 -or $out.Count -lt $(if ($light) { 23 } else { 20 })) { Check 'in-place edits (alpha, texture names, materials, wraps, coordinates, fonts; light: 3 text blends)' $false "prt_patch.py exited $LASTEXITCODE, $($out.Count) lines" }
# light: the Airplane Mode notes and the Bluetooth device name drew additively in stock (add(srcA, 1)), so their grey
# and black showed nothing on the white panel; MiniSet.parts.json MaterialBlend gives them the ordinary blend
NoDarkAdditive
# rounded shapes: the two textures only the hidden four-bar cursor used now hold the panel and row-card masks
$out = @(& $py -I (Join-Path $root 'scripts/check_masks.py') $script:szs (Join-Path $root 'src/themes/quicksettings/MiniSet.textures.json'))
$out | ForEach-Object { Write-Host $_ }
$bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
if ($bad) { $script:fail += $bad } elseif ($LASTEXITCODE -ne 0 -or $out.Count -lt 2) { Check 'mask textures' $false "check_masks.py exited $LASTEXITCODE, $($out.Count) lines" }
# separators: all off (round 5, user: the tap highlight overlapped them); MinLine's colour stays grey #46474D
# (only the VR-mode panel draws one now)
foreach ($n in 'L_LineSlp', 'L_LineBright', 'L_LineVolume', 'L_LineWireless', 'L_LineBtm') { Hidden 'MinCntSet' $n }
Material "separators $(RoleRgba 'qs-line')" 'MinLine' 'White1x1' (RoleRgba 'qs-line-clear') (RoleRgba 'qs-line')
# Airplane Mode note: #EBEBF5 60% as the material colour (vertex colours stock white); the material's black, which
# the overlay uses for its glyph outline, stays black (round 2's light outline made the note look doubled)
TextColour 'MinCntSet' 'T_Sub_00' '#FFFFFFFF' (RoleRgba 'secondary')
TextColour 'MinCntSet' 'T_Sub_01' '#FFFFFFFF' (RoleRgba 'secondary')
Material 'note outline (black / light: invisible white)' 'MinCntSet' 'T_Sub_00' (RoleRgba 'overlay-text-outline') (RoleRgba 'secondary')
Material 'note outline (black / light: invisible white)' 'MinCntSet' 'T_Sub_01' (RoleRgba 'overlay-text-outline') (RoleRgba 'secondary')
# rows: ring plate P_BtnTouch (#0A84FF, 388x78, rounded 18) behind the card P_BtnDecideKey (#311E0D -> #2C2C2E at
# 86% over the blue, 380x70, rounded 14) behind the text; the four-bar cursor and the stock focus plate hidden
foreach ($l in 'MinBtnIcon', 'MinBtnCheck') {
  SizeIs $l 'P_BtnTouch' 388 78
  Material "$l ring plate #0A84FF" $l 'P_BtnTouch' $blue[0] $blue[1]
  UsdHas $l 'P_BtnTouch' @($off, 'S_RoundRadius=\[18\.0\]')
  SizeIs $l 'P_BtnDecideKey' 380 70
  Material "$l card $(RoleRgba 'qs-focus-card')" $l 'P_BtnDecideKey' (RoleRgba 'qs-focus-card-clear') (RoleRgba 'qs-focus-card')
  UsdHas $l 'P_BtnDecideKey' @($off, 'S_RoundRadius=\[14\.0\]')
  Hidden $l 'P_BtnBase'
  Hidden $l 'L_Cursor'
  DrawOrder $l @('P_BtnTouch', 'P_BtnDecideKey', 'P_BtnBase', 'N_BtnCnt')
  TextColour $l 'T_00' '#FFFFFFFF' (RoleRgba 'label')
  if ($light) { OvlMat $l 'T_00' 'label' }
  # focus anims drive the ring (was L_Cursor; its scale held at 1) and the card (was P_BtnBase) through
  # G_BtnFocus; the decide flash drives the hidden P_BtnBase; touch anims as stock (on P_BtnTouch)
  $ren = @{ 'L_Cursor' = 'P_BtnTouch'; 'P_BtnBase' = 'P_BtnDecideKey' }
  Retargeted "${l}_FocusKey" $ren @{ 'P_BtnTouch FLPA 6' = 1; 'P_BtnTouch FLPA 7' = 1 }
  Retargeted "${l}_UnFocusKey" $ren @{ 'P_BtnTouch FLPA 6' = 1; 'P_BtnTouch FLPA 7' = 1 }
  Retargeted "${l}_DecideKey" @{ 'P_BtnDecideKey' = 'P_BtnBase' }
  $want = @{ "${l}_FocusKey" = 'groups=G_BtnFocus entries=P_BtnTouch:0,P_BtnDecideKey:0'; "${l}_UnFocusKey" = 'groups=G_BtnFocus entries=P_BtnTouch:0,P_BtnDecideKey:0'
             "${l}_DecideKey" = 'groups=G_BtnKey entries=P_BtnBase:0'; "${l}_FocusTouch" = 'groups=G_BtnTouch entries=P_BtnTouch:0'
             "${l}_UnFocusTouch" = 'groups=G_BtnTouch entries=P_BtnTouch:0'; "${l}_DecideTouch" = 'groups=G_BtnTouch entries=P_BtnTouch:0' }
  GroupsAre $l $want
  $g = @(& $py -I (Join-Path $root 'scripts/anim_groups.py') $script:szs $l | Where-Object { $_ -match '^group G_BtnFocus: ' })
  Check "$l group G_BtnFocus" ($g.Count -eq 1 -and $g[0] -eq 'group G_BtnFocus: P_BtnTouch,P_BtnDecideKey') "$g"
}
# Airplane Mode value: "On" #54A9FF with the palette off (its Invalid dimming keeps the step: x 80/255) and its
# glyph outline (material black) black like every label (round 4's #54A9FF outline looked doubled); "Off" keeps the
# stock #A4A4A4 (its Invalid anim holds 164 -> 50 as stock); both drawn from udsgr_40 (parts.json TextFont)
Material "On $(RoleRgba 'accent-text-popup'), outline $(RoleRgba 'overlay-text-outline')" 'MinBtnCheck' 'T_CheckOn' (RoleRgba 'overlay-text-outline') (RoleRgba 'accent-text-popup')
UsdHas 'MinBtnCheck' 'T_CheckOn' @($off)
if ($light) {
  # light: Off the secondary grey; the Invalid anim keys the rows' colours at frame 0 (valid) and dims them at the
  # last key, so light keys its own colours and a lighter grey for the disabled state
  OvlMat 'MinBtnCheck' 'T_CheckOff' 'secondary'
  KeysAre 'MinBtnCheck_Invalid' 'mat' 'T_CheckOn' 'FLMC' 4 @(0, 0, 176); KeysAre 'MinBtnCheck_Invalid' 'mat' 'T_CheckOn' 'FLMC' 5 @(92, 92, 205); KeysAre 'MinBtnCheck_Invalid' 'mat' 'T_CheckOn' 'FLMC' 6 @(191, 191, 235)
  foreach ($c in 4, 5) { KeysAre 'MinBtnCheck_Invalid' 'mat' 'T_CheckOff' 'FLMC' $c @(60, 60, 199) }; KeysAre 'MinBtnCheck_Invalid' 'mat' 'T_CheckOff' 'FLMC' 6 @(67, 67, 204)
  foreach ($a in 'MinBtnCheck_Invalid', 'MinBtnIcon_Invalid') { foreach ($c in 4, 5) { KeysAre $a 'mat' 'T_00' 'FLMC' $c @(0, 0, 199) }; KeysAre $a 'mat' 'T_00' 'FLMC' 6 @(0, 0, 204) }
  foreach ($c in 4, 5) { KeysAre 'MinBtnIcon_Invalid' 'mat' 'P_Pict' 'FLMC' $c @(28, 28, 199) }; KeysAre 'MinBtnIcon_Invalid' 'mat' 'P_Pict' 'FLMC' 6 @(30, 30, 204)
  OvlMat 'MinBtnIcon' 'P_Pict' 'glyph'
  # the Sleep Mode icon and the two slider icons are part-instance copies drawn with MinCntSet's materials
  Check-MaterialCopies 'MinCntSet' 'P_Pict' 'overlay-text-outline' 'glyph'; Check-MaterialCopies 'MinCntSet' 'P_Icon' 'overlay-text-outline' 'glyph'
  foreach ($p in 'P_Icon', 'P_00') { OvlMat 'MinSlider' $p 'glyph' }; OvlMat 'MinSlider' 'T_00' 'label'
  # the status bar on the panel, as HOME's light one: black digits and icons, the battery a #1C1C1E body with the white
  # level. Every C_W entry off: the overlay draws this status bar from the second entry (slot 75 / 2: white), not the
  # first the HOME Menu uses (console 2026-11-16: [0, 75, 4, 0] left the clock, Wi-Fi and % white on the panel)
  foreach ($i in @(@('GTNumL', 'P_GTNum_00'), @('GTNumM', 'P_GTNum_00'), @('HudBatteryNum', 'P_Per'), @('HudSignal', 'P_Wifi'), @('HudSignal', 'P_Plane'),
                   @('HudSignal', 'P_Local'), @('HudSignal', 'P_WireLine'), @('HudTime', 'P_Colon'), @('HudTime', 'P_Dot'), @('HudTime', 'P_Comma'), @('HudTime', 'P_A'),
                   @('HudTime', 'P_M'), @('HudTime', 'P_P'), @('BatteryConsole', 'P_Ico00'), @('BatteryConsole', 'P_Per'), @('BatteryConsole', 'P_Charge'), @('BatteryConsole', 'P_Error'))) {
    OvlMat $i[0] $i[1] 'glyph'; $u = Usd $i[0] $i[1]; Check "$($i[0]) $($i[1]) C_W [0, 0, 0, 0]" ($u -match [regex]::Escape('C_W=[0, 0, 0, 0]')) $u.Trim()
  }
  Check-MaterialCopies 'HudBatteryNum' 'P_GTNum_00' 'overlay-text-outline' 'glyph'
  Check-MaterialCopies 'BatteryConsole' 'P_GTNum_00' 'overlay-text-outline' 'glyph'
  Material 'battery level white' 'BatteryConsole' 'P_GaugeNml' (RoleRgba 'battery-level-clear') (RoleRgba 'battery-level'); $u = Usd 'BatteryConsole' 'P_GaugeNml'; Check 'battery level C_W [0, 2, 4, 0]' ($u -match 'C_W=\[0, 2, 4, 0\]') $u.Trim()
  Material 'battery body glyph' 'BatteryConsole' 'P_BatBase' (RoleRgba 'glyph-clear') (RoleRgba 'glyph'); PaletteOff 'BatteryConsole' 'P_BatBase'
} else {
  Material 'Off stock #A4A4A4' 'MinBtnCheck' 'T_CheckOff' '#00000000' '#A4A4A4FF'
  KeysAre 'MinBtnCheck_Invalid' 'mat' 'T_CheckOn' 'FLMC' 4 @(84, 84, 26.4)
  KeysAre 'MinBtnCheck_Invalid' 'mat' 'T_CheckOn' 'FLMC' 5 @(169, 169, 53)
  KeysAre 'MinBtnCheck_Invalid' 'mat' 'T_CheckOn' 'FLMC' 6 @(255, 255, 80)
  KeysAre 'MinBtnCheck_Invalid' 'mat' 'T_CheckOff' 'FLMC' 4 @(164, 164, 50)
}
# sliders: fill #0A84FF (palette off), track (120,120,128) (light #64646D, UI review 2026-12-23) at the stock pane alpha 80
Material 'slider fill #0A84FF' 'MinSlider' 'P_Meter' $blue[0] $blue[1]
UsdHas 'MinSlider' 'P_Meter' @($off)
Material "slider track $(RoleRgba 'track-p80')" 'MinSlider' 'P_MeterBg' (RoleRgba 'track-p80-clear') (RoleRgba 'track-p80')
$t = Pane $script:new 'MinSlider' 'P_MeterBg'; Check 'slider track pane alpha 80 (stock)' ($t.Alpha -eq 80) "alpha=$($t.Alpha)"
# knob: 28 px disc (pane 35.2), white / #1C1C1E (UI review 2026-12-23: white on light's white panel), its touch anims'
# colour keys held at the same colour
SizeIs 'MinSliderBtn' 'P_BtnBase' 35.2 35.2
# (its black point fills the square around the disc, so it is the knob's own colour at alpha 0; light's grey edge drew
# grey squares behind the knobs on the console, 2026-11-22)
Material "knob $(RoleRgba 'slider-knob'), black point $(RoleRgba 'slider-knob-clear')" 'MinSliderBtn' 'P_BtnBase' (RoleRgba 'slider-knob-clear') (RoleRgba 'slider-knob')
$kc = RoleRgba 'slider-knob'; $ek = @([Convert]::ToInt32($kc.Substring(1, 2), 16), [Convert]::ToInt32($kc.Substring(3, 2), 16), [Convert]::ToInt32($kc.Substring(5, 2), 16))
foreach ($a in 'MinSliderBtn_FocusTouch', 'MinSliderBtn_UnFocusTouch', 'MinSliderBtn_DecideTouch') {
  foreach ($c in 0, 1, 2) { KeysAre $a 'mat' 'P_BtnBase' 'FLMC' $c $ek[$c]; KeysAre $a 'mat' 'P_BtnBase' 'FLMC' (4 + $c) $ek[$c] }
}
# knob ring: #0A84FF hugging the knob (pane 38.3 = ring 14-18 px), palette off, the Wait pulse held at frame 0
SizeIs 'MinSliderCursor' 'P_Cursor' 38.3 38.3
Material 'knob ring #0A84FF' 'MinSliderCursor' 'P_Cursor' $blue[0] $blue[1]
UsdHas 'MinSliderCursor' 'P_Cursor' @($off, 'C_B=\[0, 0, 0, 0\]')
KeysAre 'MinSliderCursor_Wait' 'pane' 'N_Root' 'FLVC' 'alpha' 255
KeysAre 'MinSliderCursor_Wait' 'mat' 'P_Cursor' 'FLTS' 3 1
KeysAre 'MinSliderCursor_Wait' 'mat' 'P_Cursor' 'FLTS' 4 1
Check-TouchPlates 'src/themes/quicksettings/MiniSet.json'
OnlyChanged @('timg/__Combined.bntx', 'blyt/MinBase.bflyt', 'blyt/MinCntSet.bflyt', 'blyt/MinLine.bflyt', 'blyt/MinBtnIcon.bflyt', 'blyt/MinBtnCheck.bflyt',
  'blyt/MinSlider.bflyt', 'blyt/MinSliderBtn.bflyt', 'blyt/MinSliderCursor.bflyt',
  'anim/MinBtnIcon_FocusKey.bflan', 'anim/MinBtnIcon_UnFocusKey.bflan', 'anim/MinBtnIcon_DecideKey.bflan',
  'anim/MinBtnCheck_FocusKey.bflan', 'anim/MinBtnCheck_UnFocusKey.bflan', 'anim/MinBtnCheck_DecideKey.bflan', 'anim/MinBtnCheck_Invalid.bflan',
  'anim/MinSliderBtn_FocusTouch.bflan', 'anim/MinSliderBtn_UnFocusTouch.bflan', 'anim/MinSliderBtn_DecideTouch.bflan', 'anim/MinSliderCursor_Wait.bflan'
  # light: the status bar's layouts and the icon row's Invalid keys too
  $(if ($light) { 'blyt/GTNumL.bflyt', 'blyt/GTNumM.bflyt', 'blyt/HudBatteryNum.bflyt', 'blyt/HudSignal.bflyt', 'blyt/HudTime.bflyt', 'blyt/BatteryConsole.bflyt', 'anim/MinBtnIcon_Invalid.bflan' }))

Write-Host "== common.szs"
Open-Applet 'common.szs'
# footer: lines, console icon and background plates off; hints 16 px up (centred y 668; N_Right's x stays stock: the
# overlay sets it itself, the horizontal place comes from MinBase N_Footer's width), head spacer 6
foreach ($n in 'L_Line_00', 'L_Line_01', 'L_Line_02', 'L_Ctrl', 'P_Bg_Black', 'P_Bg_Gray') { $q = Pane $script:new 'FooterAll' $n; Check "footer $n scale 0" ($q.ScaleX -eq 0 -and $q.ScaleY -eq 0) "scale=$($q.ScaleX),$($q.ScaleY)" }
$q = Pane $script:new 'FooterAll' 'L_Ctrl'; Check 'footer console icon hidden' (-not $q.Visible) "visible=$($q.Visible)"
Check-Transform 'footer hints 16 px up (x stock)' 'FooterAll' 'N_Right' 640 52 1 1
SizeIs 'FooterBtn' 'N_HeadPadding' 6 6
if ($light) {
  # the hints black on the white panel, the button glyphs #1C1C1E discs (their letters cut out); state 0 and 1 off the
  # palette (the overlay's slots draw its dark panel's white), the disabled state keeps slot 4
  OvlMat 'FooterBtn' 'T_00' 'label'; OvlMat 'FooterBtn' 'T_Key' 'glyph'
  foreach ($p in 'T_00', 'T_Key') { $u = Usd 'FooterBtn' $p; Check "FooterBtn $p C_W [0, 0, 4, 0]" ($u -match 'C_W=\[0, 0, 4, 0\]') $u.Trim() }
}
Check-TouchPlates 'src/themes/quicksettings/common.json'
NoDarkAdditive
OnlyChanged @('blyt/FooterAll.bflyt', 'blyt/FooterBtn.bflyt')
Finish
