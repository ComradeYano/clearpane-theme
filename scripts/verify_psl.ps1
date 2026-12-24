# Reads the patched Psl.szs (Player Select, title 0100000000001007) back and checks every change in
# src/themes/psl/layout.json landed. Exits 1 on any failure.
# Usage: powershell -File scripts/verify_psl.ps1
. (Join-Path $PSScriptRoot 'verify_common.ps1')
Open-Szs '0100000000001007' 'Psl.szs'

Check-Cursor
# user cards: name plate the card (White1x1 texture -> white point), name the label, white inner frame off
Material "name plate $(RoleRgba 'card')" 'PslBtnCardPlayer' 'P_BgName' (RoleRgba 'card-opaque-clear') (RoleRgba 'card'); PaletteOff 'PslBtnCardPlayer' 'P_BgName'
$want = RoleRgba 'label'
$t = Pane $new 'PslBtnCardPlayer' 'T_PlayerName'; Check "player name $want" ($t.FontTop -eq $want -and $t.MatBack -eq '#FFFFFFFF') "$($t.FontTop) $($t.MatBack)"
PaletteOff 'PslBtnCardPlayer' 'T_PlayerName'
Hidden 'PslBtnCardPlayer' 'P_InnerCursor'
# Add button base: rgba(118,118,128,0.3) overall (material alpha 0x59 x stock pane alpha 220)
$p = Pane $new 'BtnLineIconOnly' 'P_BtnBase'; Check 'add button base 30%' ($p.MatBack -eq '#76768059' -and $p.Alpha -eq 220) "white=$($p.MatBack) pane alpha=$($p.Alpha)"
PaletteOff 'BtnLineIconOnly' 'P_BtnBase'
# title rule hidden; title 20% bigger (centre-origin box: scaled about its centre, so its height on screen
# stays; moved 114 px right so the text still starts at x 70); restricted-users banner flat #1C1C1E 86%;
# separators grey
Hidden 'DBtmHeaderNml' 'P_Line'
Check-Transform 'title scaled 1.2, left edge kept' 'DBtmHeaderNml' 'T_00' 114 34 1.2 1.2
Material "restricted banner $(RoleRgba 'card')" 'PslTextOpenNg' 'P_Bg' (RoleRgba 'card') (RoleRgba 'card')
Material "separator grey $(RoleRgba 'separator-line')" 'Line_Root' 'P_Line' (RoleRgba 'separator-line-clear') (RoleRgba 'separator-line'); PaletteOff 'Line_Root' 'P_Line'

# background: the installer adds a full-screen pane next to P_Bg under N_Root (screen centre), so the baked
# image (wallpaper + sheet + hint capsule) covers the whole screen
$sa = [PaneDump.Dumper]::Flatten($old['blyt/PslSelectSinglePlayer.bflyt'], $old, 0); $sb = [PaneDump.Dumper]::Flatten($new['blyt/PslSelectSinglePlayer.bflyt'], $new, 0)
$added = @($sb | Where-Object { -not ($sa.Name -contains $_.Name) })
Check 'background pane added, full screen' ($added.Count -ge 1 -and $added[0].AbsW -eq 1280 -and $added[0].AbsH -eq 720 -and $added[0].AbsX -eq 0 -and $added[0].AbsY -eq 0) (($added | ForEach-Object { "$($_.Name) [$($_.AbsX),$($_.AbsY),$($_.AbsW),$($_.AbsH)]" }) -join ',')
# tap highlights: every touch plate blue, palette off, rounded (footer: the applet's own common.szs, not themeable)
Check-TouchPlates 'src/themes/psl/layout.json'
# every pane that took the system accent (palette 18, mint) or the colour drawn on it (20): #0A84FF, white on the blue
Check-Accent 'src/themes/psl/layout.json'
# everything else still on a system palette slot with a known role: the theme's colours (Basic White leaves it alone)
Check-Lock 'src/themes/psl/layout.json'
# icon editor (design/proposals/PslEditIcon, PslCharacter, PslBackground; 2026-11-11): header rules and the grid's
# flat side panel off (the screens sit on the applet's common BaseBg, the wallpaper)
Hidden 'TextH1' 'L_Line'
Hidden 'PslTextH1Edit' 'L_Line'
Hidden 'BgNavNoHeader' 'L_NavBg'
function RadiusIs($file, $pane, $r) { $u = Usd $file $pane; Check "$file $pane radius $r" ($u -match "S_RoundRadius=\[$r\.0\]") $u.Trim() }
# rows: focus card and ring rounded 14 (the card stays the palette lock's #1C1C1E, shown on focus at 220)
foreach ($n in 'P_BtnBase', 'P_BtnFocusKeyInv', 'P_BtnDecideKey', 'N_BtnFocusKey', 'P_BtnTouch') { RadiusIs 'PslBtnListIcon' $n 14 }
# grid cells: picture, selected fill, plates and ring rounded 14; inner cursor off (its visibility is animated: scale 0)
foreach ($n in 'P_Icon', 'P_Active', 'P_BtnBase', 'P_BtnFocusKeyInv', 'P_BtnDecideKey', 'N_BtnFocusKey', 'P_BtnTouch') { RadiusIs 'PslBtnParts' $n 14 }
$p = Pane $script:new 'PslBtnParts' 'P_InnerCursor'; Check 'PslBtnParts inner cursor scale 0' ($p.ScaleX -eq 0 -and $p.ScaleY -eq 0) "scale=$($p.ScaleX),$($p.ScaleY)"
# OK button: accent-button (accent sweep: #0A84FF / #0070EB under its white label) rounded 14, drop shadow off,
# inner cursor off
foreach ($n in 'P_BtnBase', 'P_BtnInvalid', 'P_BtnDecideKey', 'N_BtnFocusKey', 'P_BtnTouch') { RadiusIs 'BtnIslandNml' $n 14 }
$u = Usd 'BtnIslandNml' 'P_BtnBase'; Check 'BtnIslandNml shadow off' ($u -match 'S_DropShadowColorSelect=\[0\]' -and $u -match 'S_DropShadowColor=\[0\.0, 0\.0, 0\.0, 0\.0\]') $u.Trim()
Material "OK button $(RoleRgba 'accent-button') (accent sweep: white colour, black untouched)" 'BtnIslandNml' 'P_BtnBase' '#00000000' (RoleRgba 'accent-button')
$p = Pane $script:new 'BtnIslandNml' 'P_InnerCursor'; Check 'BtnIslandNml inner cursor scale 0' ($p.ScaleX -eq 0 -and $p.ScaleY -eq 0) "scale=$($p.ScaleX),$($p.ScaleY)"
# the screen (our background image included) no longer fades or slides when it opens and closes: its fade let the
# applet's clear colour (the system theme's grey) through, the grey flash (user 2026-11-11); anims.json
foreach ($an in 'PslSelectSinglePlayer_In', 'PslSelectSinglePlayer_Out') {
  Check-FrozenTracks $an @(@('N_Root', 'FLVC', 'alpha', 255), @('N_Root', 'FLPA', '1', 0))
}
Finish
