# Reads the patched Quick Settings archives (build/out/applets/010000000000100C/MiniSet.szs and common.szs, the
# overlay applet's) back and checks every change in src/themes/quicksettings/ (MiniSet.json, MiniSet.anims.json,
# MiniSet.parts.json, common.json) landed, per design/proposals/QuickSettings.html (approved 2026-11-10), and that
# nothing else in either archive changed. Exits 1 on any failure.
# Usage: powershell -File scripts/verify_quicksettings.ps1
. (Join-Path $PSScriptRoot 'verify_overlay_common.ps1')

Write-Host "== MiniSet.szs"
Open-Applet 'MiniSet.szs'
# panel: floating x 836-1264, y 16-704, #2D3038 at 85% (round 6; user after round 5's opaque panel: "make the box
# slightly transparent"), drawn by the 1 px edge pane P_BgEdgeNormal made into the panel (no user data, so no
# S_Type: it honours its alpha, round 5 drew it opaque) with P_LineU's material (textured: the rounded panel mask,
# mirror wrap, coordinates 0-2; MiniSet.parts.json), the colour in that material, vertex colours white at alpha
# 217, pane alpha 255. P_Bg (S_Type; it let the HOME Menu through whatever its alpha, rounds 2-4) hidden.
Hidden 'MinBase' 'P_Bg'
$e = Pane $script:new 'MinBase' 'P_BgEdgeNormal'
# (PaneDump centres count from the screen's middle, y up: 410, 0 = screen x 1050, y 360)
Check 'panel = edge pane (right-edge origin at x +214), 428x688 at x 836-1264, y 16-704' ($e.Visible -and $e.ScaleX -eq 1 -and $e.ScaleY -eq 1 -and [math]::Abs($e.Width - 428) -lt 0.01 -and [math]::Abs($e.Height - 688) -lt 0.01 -and $e.PosX -eq 214 -and $e.PosY -eq 0 -and $e.CenterX -eq 410 -and $e.CenterY -eq 0) "visible=$($e.Visible) scale=$($e.ScaleX),$($e.ScaleY) size=$($e.Width)x$($e.Height) centre=$($e.CenterX),$($e.CenterY) from the screen's middle"
Check 'panel at 90%: vertex colours white at alpha 230, pane alpha 255' (($e.VertexColors -join ',') -eq '#FFFFFFE6,#FFFFFFE6,#FFFFFFE6,#FFFFFFE6' -and $e.Alpha -eq 255) "$($e.VertexColors -join ',') alpha=$($e.Alpha)"
Material 'panel colour #2D3038 (P_LineU)' 'MinBase' 'P_BgEdgeNormal' '#2D303800' '#2D3038FF'
# footer frame: the overlay fits Back / OK to it (buttons' right edge = frame right - 42 x W/1280, ink 22 px in);
# 419.5 wide about x 1050 puts OK's ink at x 1224, where Off's ends (round 7 photo: 460 gave 1243)
$f = Pane $script:new 'MinBase' 'N_Footer'
Check 'footer frame 419.5x72 (OK ends at x 1224, in line with Off)' ([math]::Abs($f.Width - 419.5) -lt 0.01 -and $f.Height -eq 72 -and $f.PosX -eq 0 -and $f.PosY -eq -360) "size=$($f.Width)x$($f.Height) pos=$($f.PosX),$($f.PosY)"
$out = @(& $py -I (Join-Path $root 'scripts/prt_patch.py') check $script:szs $script:stockSzs (Join-Path $root 'src/themes/quicksettings/MiniSet.parts.json'))
$out | ForEach-Object { Write-Host $_ }
$bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
if ($bad) { $script:fail += $bad } elseif ($LASTEXITCODE -ne 0 -or $out.Count -lt 20) { Check 'in-place edits (alpha, texture names, materials, wraps, coordinates, fonts)' $false "prt_patch.py exited $LASTEXITCODE, $($out.Count) lines" }
# rounded shapes: the two textures only the hidden four-bar cursor used now hold the panel and row-card masks
$out = @(& $py -I (Join-Path $root 'scripts/check_masks.py') $script:szs (Join-Path $root 'src/themes/quicksettings/MiniSet.textures.json'))
$out | ForEach-Object { Write-Host $_ }
$bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
if ($bad) { $script:fail += $bad } elseif ($LASTEXITCODE -ne 0 -or $out.Count -lt 2) { Check 'mask textures' $false "check_masks.py exited $LASTEXITCODE, $($out.Count) lines" }
# separators: all off (round 5, user: the tap highlight overlapped them); MinLine's colour stays grey #46474D
# (only the VR-mode panel draws one now)
foreach ($n in 'L_LineSlp', 'L_LineBright', 'L_LineVolume', 'L_LineWireless', 'L_LineBtm') { Hidden 'MinCntSet' $n }
Material 'separators #46474D' 'MinLine' 'White1x1' '#46474D00' '#46474DFF'
# Airplane Mode note: #EBEBF5 60% as the material colour (vertex colours stock white); the material's black, which
# the overlay uses for its glyph outline, stays black (round 2's light outline made the note look doubled)
TextColour 'MinCntSet' 'T_Sub_00' '#FFFFFFFF' '#EBEBF599'
TextColour 'MinCntSet' 'T_Sub_01' '#FFFFFFFF' '#EBEBF599'
Material 'note outline black' 'MinCntSet' 'T_Sub_00' '#00000000' '#EBEBF599'
Material 'note outline black' 'MinCntSet' 'T_Sub_01' '#00000000' '#EBEBF599'
# rows: ring plate P_BtnTouch (#0A84FF, 388x78, rounded 18) behind the card P_BtnDecideKey (#311E0D -> #2C2C2E at
# 86% over the blue, 380x70, rounded 14) behind the text; the four-bar cursor and the stock focus plate hidden
foreach ($l in 'MinBtnIcon', 'MinBtnCheck') {
  SizeIs $l 'P_BtnTouch' 388 78
  Material "$l ring plate #0A84FF" $l 'P_BtnTouch' $blue[0] $blue[1]
  UsdHas $l 'P_BtnTouch' @($off, 'S_RoundRadius=\[18\.0\]')
  SizeIs $l 'P_BtnDecideKey' 380 70
  Material "$l card #311E0D (shows #2C2C2E)" $l 'P_BtnDecideKey' '#311E0D00' '#311E0DFF'
  UsdHas $l 'P_BtnDecideKey' @($off, 'S_RoundRadius=\[14\.0\]')
  Hidden $l 'P_BtnBase'
  Hidden $l 'L_Cursor'
  DrawOrder $l @('P_BtnTouch', 'P_BtnDecideKey', 'P_BtnBase', 'N_BtnCnt')
  TextColour $l 'T_00' '#FFFFFFFF'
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
Material 'On #54A9FF, outline black' 'MinBtnCheck' 'T_CheckOn' '#00000000' '#54A9FFFF'
UsdHas 'MinBtnCheck' 'T_CheckOn' @($off)
Material 'Off stock #A4A4A4' 'MinBtnCheck' 'T_CheckOff' '#00000000' '#A4A4A4FF'
KeysAre 'MinBtnCheck_Invalid' 'mat' 'T_CheckOn' 'FLMC' 4 @(84, 84, 26.4)
KeysAre 'MinBtnCheck_Invalid' 'mat' 'T_CheckOn' 'FLMC' 5 @(169, 169, 53)
KeysAre 'MinBtnCheck_Invalid' 'mat' 'T_CheckOn' 'FLMC' 6 @(255, 255, 80)
KeysAre 'MinBtnCheck_Invalid' 'mat' 'T_CheckOff' 'FLMC' 4 @(164, 164, 50)
# sliders: fill #0A84FF (palette off), track (120,120,128) at the stock pane alpha 80
Material 'slider fill #0A84FF' 'MinSlider' 'P_Meter' $blue[0] $blue[1]
UsdHas 'MinSlider' 'P_Meter' @($off)
Material 'slider track (120,120,128)' 'MinSlider' 'P_MeterBg' '#78788000' '#787880FF'
$t = Pane $script:new 'MinSlider' 'P_MeterBg'; Check 'slider track pane alpha 80 (stock)' ($t.Alpha -eq 80) "alpha=$($t.Alpha)"
# knob: white 28 px disc (pane 35.2), touch anims' colour keys held white
SizeIs 'MinSliderBtn' 'P_BtnBase' 35.2 35.2
Material 'knob white' 'MinSliderBtn' 'P_BtnBase' '#FFFFFF00' '#FFFFFFFF'
foreach ($a in 'MinSliderBtn_FocusTouch', 'MinSliderBtn_UnFocusTouch', 'MinSliderBtn_DecideTouch') {
  foreach ($c in 0, 1, 2, 4, 5, 6) { KeysAre $a 'mat' 'P_BtnBase' 'FLMC' $c 255 }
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
  'anim/MinSliderBtn_FocusTouch.bflan', 'anim/MinSliderBtn_UnFocusTouch.bflan', 'anim/MinSliderBtn_DecideTouch.bflan', 'anim/MinSliderCursor_Wait.bflan')

Write-Host "== common.szs"
Open-Applet 'common.szs'
# footer: lines, console icon and background plates off; hints 16 px up (centred y 668; N_Right's x stays stock: the
# overlay sets it itself, the horizontal place comes from MinBase N_Footer's width), head spacer 6
foreach ($n in 'L_Line_00', 'L_Line_01', 'L_Line_02', 'L_Ctrl', 'P_Bg_Black', 'P_Bg_Gray') { $q = Pane $script:new 'FooterAll' $n; Check "footer $n scale 0" ($q.ScaleX -eq 0 -and $q.ScaleY -eq 0) "scale=$($q.ScaleX),$($q.ScaleY)" }
$q = Pane $script:new 'FooterAll' 'L_Ctrl'; Check 'footer console icon hidden' (-not $q.Visible) "visible=$($q.Visible)"
Check-Transform 'footer hints 16 px up (x stock)' 'FooterAll' 'N_Right' 640 52 1 1
SizeIs 'FooterBtn' 'N_HeadPadding' 6 6
Check-TouchPlates 'src/themes/quicksettings/common.json'
OnlyChanged @('blyt/FooterAll.bflyt', 'blyt/FooterBtn.bflyt')
Finish
