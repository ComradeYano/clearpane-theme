# Reads the patched Controllers applet archives (build/out/applets/0100000000001003/Controller.szs and
# common.szs; build/light/out/... for STYLE=light, colours by role) back and checks every change in src/themes/controllers/ (Controller.json, Controller.parts.json,
# common.json, common.anims.json) landed: design/proposals/Controllers*.html, approved 2026-11-09 with changes.
# Exits 1 on any failure.
# Usage: powershell -File scripts/verify_controllers.ps1
. (Join-Path $PSScriptRoot 'verify_common.ps1')
$tid = '0100000000001003'
function Open-Applet($archive) {
  $script:szs = Join-Path $root "$outDir/applets/$tid/$archive"
  $script:stockSzs = Join-Path $root "build/applets/$tid/romfs/lyt/$archive"
  $script:new = [PaneDump.Dumper]::LoadSzs($script:szs, [ref]$null)
  $script:old = [PaneDump.Dumper]::LoadSzs($script:stockSzs, [ref]$null)
}
function UsdHas($file, $pane, $patterns) {
  $u = Usd $file $pane; $miss = @($patterns | Where-Object { $u -notmatch $_ })
  Check "$file $pane usd" ($miss.Count -eq 0) $(if ($miss.Count) { "missing $($miss -join ' ') in: $($u.Trim())" } else { '' })
}
function Colours($label, $file, $pane, $want) {
  $p = Pane $script:new $file $pane; Check $label (($p.VertexColors -join ',') -eq $want) ($p.VertexColors -join ',')
}
function TextColour($file, $pane, $want) {
  $p = Pane $script:new $file $pane; Check "$file $pane text $want" ($p.FontTop -eq $want -and $p.FontBottom -eq $want) "$($p.FontTop) $($p.FontBottom)"
  PaletteOff $file $pane
}
function DrawnBefore($file, $first, $second) {
  $all = @([PaneDump.Dumper]::Flatten($script:new["blyt/$file.bflyt"], $script:new, 0) | ForEach-Object { $_.Name })
  $a = [array]::IndexOf($all, $first); $b = [array]::IndexOf($all, $second)
  Check "$file $first drawn before $second" ($a -ge 0 -and $b -ge 0 -and $a -lt $b) "order $a / $b"
}
function SizeIs($file, $pane, $w, $h) {
  $p = Pane $script:new $file $pane; Check "$file $pane ${w}x$h" ([math]::Abs($p.Width - $w) -lt 0.01 -and [math]::Abs($p.Height - $h) -lt 0.01) "size=$($p.Width)x$($p.Height)"
}
$off = 'C_W=\[0, 0, 0, 0\]'; $r14 = 'S_RoundRadius=\[14\.0\]'
$noShadow = @('S_DropShadowColorSelect=\[0\]', 'S_DropShadowColor=\[0\.0, 0\.0, 0\.0, 0\.0\]')
$noBorder = @('S_BorderColorSelect0=\[0\]', 'S_BorderColor0=\[0\.0, 0\.0, 0\.0, 0\.0\]')
$glass = @(1..4 | ForEach-Object { RoleRgba 'popup' }) -join ','

Write-Host "== Controller.szs"
Open-Applet 'Controller.szs'
Check-Cursor
# sheet: the theme's popup glass, #2D3038 at 90% (user 2026-11-10: every popup at 90%; was the options popup's 45%
# tint), rounded 32, palette and drop shadow off
Colours "sheet glass $(RoleRgba 'popup')" 'CtrlDBase2' 'P_Base' $glass
Material 'sheet material white' 'CtrlDBase2' 'P_Base' '#00000000' '#FFFFFFFF'
UsdHas 'CtrlDBase2' 'P_Base' (@($off, 'S_RoundRadius=\[32\.0\]') + $noShadow)
# main screen: header (icon + title) 14 px lower (user: "push the Controllers title a bit down"; its capitals now
# start at y 87 like the help pages' titles), header rule and right-column panel off, "Console" secondary,
# separator grey
Check-Transform 'header 14 px lower' 'CtrlDCntInfo' 'N_Header' 0 304 1 1
Hidden 'CtrlDCntInfo' 'P_HeaderLine'
Hidden 'BgNav_Root' 'P_NavBg'
TextColour 'CtrlDCntInfo' 'T_Console' (RoleRgba 'secondary')
Material "separator $(RoleRgba 'separator-line')" 'CtrlDCntInfo' 'P_Line_00' (RoleRgba 'separator-line-clear') (RoleRgba 'separator-line'); PaletteOff 'CtrlDCntInfo' 'P_Line_00'
# action rows: white text, focus plate #2C2C2E rounded 14 (shown at the focus anim's 220), ring rounded 14
foreach ($l in 'BtnListPlateNml', 'CtrlBtnListPlateClose') {
  TextColour $l 'T_00' (RoleRgba 'label')
  Material "$l focus plate $(RoleRgba 'popup-row-alt-p220')" $l 'P_BtnBase' (RoleRgba 'popup-row-alt-p220-clear') (RoleRgba 'popup-row-alt-p220')
  UsdHas $l 'P_BtnBase' @($off, $r14)
  UsdHas $l 'N_BtnFocusKey' @($r14)
}
# dialog buttons: the outline pane is the card (#1C1C1E 86%, border off, rounded 14) drawn first; on focus the
# button fades that pane out and its plate in (BtnLine*_FocusKey: P_BtnLine 255 -> 0, N_BtnBase 0 -> 255), so the
# plate is the same card (#1C1C1E at the plate's own alpha 220 = 86%, same 840x60 box): the button looks the same
# focused, with the ring added; text white, ring rounded 14
foreach ($l in 'BtnLinePlateNml', 'BtnLineNml', 'BtnLineCenterNml') {
  Material "$l card $(RoleRgba 'popup-row')" $l 'P_BtnLine' (RoleRgba 'popup-row') (RoleRgba 'popup-row')
  UsdHas $l 'P_BtnLine' (@($off, $r14) + $noBorder)
  Material "$l focus plate = the card" $l 'P_BtnBase' (RoleRgba 'popup-row-p220') (RoleRgba 'popup-row-p220')
  SizeIs $l 'P_BtnBase' 840 60
  UsdHas $l 'P_BtnBase' @($off, $r14)
  $p = Pane $script:new $l 'P_BtnBase'; Check "$l focus plate alpha 220" ($p.Alpha -eq 220) "alpha=$($p.Alpha)"
  TextColour $l 'T_00' (RoleRgba 'label')
  UsdHas $l 'N_BtnFocusKey' @($r14)
  DrawnBefore $l 'N_BtnLine' 'N_BtnBase'
}
PaletteOff 'BtnLineCenterNml' 'P_Pict'
# Find Controllers: header white, subheader secondary; tiles white 6% cards rounded 14, inner border off
TextColour 'CtrlDCntFindCtrl' 'T_Main' (RoleRgba 'label')
TextColour 'CtrlDCntFindCtrl' 'T_Sub' (RoleRgba 'secondary')
foreach ($n in 'P_BlankBase', 'P_ActiveBase', 'P_InvalidBase') {
  Material "find tile $n $(RoleRgba 'popup-fill-tile')" 'CtrlBtnFind' $n (RoleRgba 'popup-fill-tile') (RoleRgba 'popup-fill-tile')
  UsdHas 'CtrlBtnFind' $n (@($off, $r14) + $noShadow)
}
Hidden 'CtrlBtnFind' 'P_InnerCursor'
TextColour 'CtrlBtnFind' 'T_Console' (RoleRgba 'label')
UsdHas 'CtrlBtnFind' 'N_BtnFocusKey' @($r14)
# part instances (Controller.parts.json): the rows' cyan text and the buttons' own overrides cleared
$out = @(& $py -I (Join-Path $root 'scripts/prt_patch.py') check $script:szs $script:stockSzs (Join-Path $root 'src/themes/controllers/Controller.parts.json'))
$out | ForEach-Object { Write-Host $_ }
$bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
if ($bad) { $script:fail += $bad } elseif ($LASTEXITCODE -ne 0 -or $out.Count -lt 15) { Check 'part instances' $false "prt_patch.py exited $LASTEXITCODE, $($out.Count) lines" }
Check-TouchPlates 'src/themes/controllers/Controller.json'
# the system accent (palette 18, mint) and the colour drawn on it (20) off the palette (button-remapping previews and
# highlights, check text, progress bar); the console drawing and Change Grip/Order frames stay stock (accent_patch.py SKIP_LAYOUTS)
Check-Accent 'src/themes/controllers/Controller.json'
Check-Lock 'src/themes/controllers/Controller.json'

Write-Host "== common.szs"
Open-Applet 'common.szs'
Check-Cursor
# footer as on the User page and Player Select
foreach ($n in 'L_Line_00', 'L_Line_01', 'L_Line_02', 'L_Ctrl') { $p = Pane $script:new 'FooterAll' $n; Check "footer $n scale 0" ($p.ScaleX -eq 0 -and $p.ScaleY -eq 0) "scale=$($p.ScaleX),$($p.ScaleY)" }
Check-Transform 'footer hints raised 5 px' 'FooterAll' 'N_Right' 640 41 1 1
SizeIs 'FooterBtn' 'N_HeadPadding' 6 6
# popup plate: glass, rounded 28, shadow off, stock size and position (the app sizes it and places the message
# and buttons from it); the button 36 px up inside it (user: OK was touching the plate's bottom; then "slightly
# more up": its ring ends about 32 px above the plate's bottom edge)
Check-Transform 'popup plate stock box' 'DBaseNml' 'P_Base' 0 0 1 1 770 600
Check-Transform 'popup button 36 px up' 'BtnDialogNml' 'N_Root' 0 36 1 1
Colours 'popup plate glass' 'DBaseNml' 'P_Base' $glass
Material 'popup plate material white' 'DBaseNml' 'P_Base' '#00000000' '#FFFFFFFF'
UsdHas 'DBaseNml' 'P_Base' (@($off, 'S_RoundRadius=\[28\.0\]') + $noShadow)
Hidden 'DBtnNml1' 'L_Line_00'
foreach ($n in 'L_Line_00', 'L_Line_01') { Hidden 'DBtnNml2' $n }
# two-button popups: the buttons at x -130 / +130 with magnify 0.43615 (common.parts.json): two 236x66 cards,
# 24 px apart, spanning the single card's 496 px
Check-Transform 'two-button popup: left button' 'DBtnNml2' 'L_Btn_01' -130 -37 1 1
Check-Transform 'two-button popup: right button' 'DBtnNml2' 'L_Btn_00' 130 -37 1 1
$out = @(& $py -I (Join-Path $root 'scripts/prt_patch.py') check $script:szs $script:stockSzs (Join-Path $root 'src/themes/controllers/common.parts.json'))
$out | ForEach-Object { Write-Host $_ }
$bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
if ($bad) { $script:fail += $bad } elseif ($LASTEXITCODE -ne 0 -or $out.Count -lt 2) { Check 'two-button magnify' $false "prt_patch.py exited $LASTEXITCODE, $($out.Count) lines" }
# popup buttons: #1C1C1E card at 86% (the focus anim's 220, held), rounded 14, 496x66 drawn (541.09 x 56.57 x
# the button's magnify 0.9167 x 1.1667), text white
Material "popup button card $(RoleRgba 'popup-row-p220')" 'BtnDialogNml' 'P_BtnBase' (RoleRgba 'popup-row-p220-clear') (RoleRgba 'popup-row-p220')
UsdHas 'BtnDialogNml' 'P_BtnBase' @($off, $r14)
foreach ($n in 'P_BtnBase', 'P_BtnFocusKeyInv', 'P_BtnDecideKey', 'P_BtnTouch', 'N_BtnFocusKey', 'B_Hit') { SizeIs 'BtnDialogNml' $n 541.0909 56.5714 }
UsdHas 'BtnDialogNml' 'N_BtnFocusKey' @($r14)
TextColour 'BtnDialogNml' 'T_00' (RoleRgba 'label')
Check-FrozenTrack 'BtnDialogNml_FocusKey' 'P_BtnBase' 'FLVC' 'alpha' 220
Check-FrozenTrack 'BtnDialogNml_UnFocusKey' 'P_BtnBase' 'FLVC' 'alpha' 220
# the blurred backdrop held at alpha 255 when Controllers closes (its fade let the app's clear colour, the system
# theme's grey, through: the grey flash on leaving, user 2026-11-11); the fade-in stays stock
Check-FrozenTrack 'BaseBlurBg_Out' 'N_Root' 'FLVC' 'alpha' 255
Check-TouchPlates 'src/themes/controllers/common.json'
Check-Accent 'src/themes/controllers/common.json'
Check-Lock 'src/themes/controllers/common.json'
# pressing HOME to leave Controllers: the fader's backdrop and background show the wallpaper, not the system grey
Check-Backdrop 'src/themes/controllers/common.textures.json'
Finish
