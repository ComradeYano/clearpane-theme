# Reads the patched software options archive (build/out/applets/0100000000001000/Option.szs; build/light/out/... for
# STYLE=light) back and checks every change in src/themes/options/layout.json, anims.json and parts.json landed
# (design/proposals/GameOptions.html, approved 2026-11-09; console round 4 approved the same night; light stage 3:
# colours by role, design/roles.json). Exits 1 on any failure.
# Usage: powershell -File scripts/verify_options.ps1
. (Join-Path $PSScriptRoot 'verify_common.ps1')
$script:szs = Join-Path $root "$outDir/applets/0100000000001000/Option.szs"
$script:stockSzs = Join-Path $root 'build/applets/0100000000001000/romfs/lyt/Option.szs'
$script:new = [PaneDump.Dumper]::LoadSzs($script:szs, [ref]$null)
$script:old = [PaneDump.Dumper]::LoadSzs($script:stockSzs, [ref]$null)

Check-Cursor

# sheet: glass over the system's blur (P_Bg): x 120-1160, y 16-638 (the hints sit below it), rounded 32,
# palette off, material white, vertex colours = the theme's popup glass (popup: #2D3038 / white at 90%; user
# 2026-11-10: every popup at 90%; round 4 had a 45% tint gradient); left shadow off
Check-Transform 'sheet 1040x622, 33 px up' 'BgPlate' 'P_PlateBg' 0 33 1 1 1040 622
$u = Usd 'BgPlate' 'P_PlateBg'; Check 'sheet palette off, radius 32' ($u -match 'C_W=\[0, 0, 0, 0\]' -and $u -match 'S_RoundRadius=\[32\.0\]') $u.Trim()
Material 'sheet material white' 'BgPlate' 'P_PlateBg' '#00000000' '#FFFFFFFF'
$want = @(1..4 | ForEach-Object { RoleRgba 'popup' }) -join ','
$p = Pane $new 'BgPlate' 'P_PlateBg'; Check "sheet glass $(RoleRgba 'popup')" (($p.VertexColors -join ',') -eq $want) ($p.VertexColors -join ',')
foreach ($n in 'P_PlateShdwL', 'L_MaskR') { Hidden 'BgPlate' $n }

# hint pill: the right shadow (child of the sheet, right/centre anchor, pane alpha 50 = 19.6%, fixed) as a
# 221x50 capsule ending at the sheet's right edge (user, round 4): x 939-1160, y 654-704, around the hints
# once they move 34 px right (12 px before B, 22 after OK, as on Settings); the sheet's colour at that alpha
# (options-pill: rgb(110,110,116) / white), palette off, radius 25
$p = Pane $new 'BgPlate' 'P_PlateShdwR'
Check 'pill shown' ($p.Visible -and $p.ScaleX -eq 1 -and $p.ScaleY -eq 1 -and $p.Alpha -eq 50) "visible=$($p.Visible) scale=$($p.ScaleX),$($p.ScaleY) alpha=$($p.Alpha)"
Check 'pill at x 939-1160, y 654-704' ([math]::Abs($p.AbsX - 939) -lt 0.5 -and [math]::Abs($p.AbsY - 654) -lt 0.5 -and $p.AbsW -eq 221 -and $p.AbsH -eq 50) "abs=$($p.AbsX),$($p.AbsY) $($p.AbsW)x$($p.AbsH)"
Check 'pill vertex colours plain' (($p.VertexColors -join ',') -eq '#FFFFFFFF,#FFFFFFFF,#FFFFFFFF,#FFFFFFFF') ($p.VertexColors -join ',')
Material "pill $(RoleRgba 'options-pill')" 'BgPlate' 'P_PlateShdwR' (RoleRgba 'options-pill-clear') (RoleRgba 'options-pill')
$u = Usd 'BgPlate' 'P_PlateShdwR'; Check 'pill palette off, radius 25' ($u -match 'C_W=\[0, 0, 0, 0\]' -and $u -match 'S_RoundRadius=\[25\.0\]') $u.Trim()

# dim: the mask part (P_Mask 100x100 in a 100x100 part bound; the instance's magnify 1.2 x 7.2 makes the
# stock 120x720 side strips) stretched to 1280x720 and centred (options-dim: #0A141E at 50% / rgba(20,24,40,.22);
# stock 71%); the system adds none. P_Mask has the "adjust to parts bound" flag (pan1 byte 3 = 0x02), so it grows by
# the bound's growth (+20 x +620) instead of being multiplied: 1260x100 draws 1280x720 (round 2's 1066.67 drew 1086)
Check-Transform 'mask centred' 'BgPlate' 'L_MaskL' 0 0 1 1
$p = Pane $new 'BgMask' 'P_Mask'; Check 'mask 1260x100 (+20 x +620 = full screen)' ($p.Width -eq 1260 -and $p.Height -eq 100) "size=$($p.Width)x$($p.Height)"
Material "mask $(RoleRgba 'options-dim')" 'BgMask' 'P_Mask' (RoleRgba 'options-dim-clear') (RoleRgba 'options-dim')
Hidden 'BgNav_Root' 'P_NavBg'

# header: 28 px left, 27 px down (icon at 152,44 inside the inset sheet), icon rounded 20, title in the label
# colour, version / publisher secondary with a tertiary divider, header rule off; footer frame stock (the menu
# places the hints itself)
Check-Transform 'header moved into the sheet' 'OptMain' 'N_Meta' -28 -27 1 1
# title and version line 14 px up (bottom-aligned text: one line drew 14 px below the icon's centre)
Check-Transform 'title 14 px up' 'OptMain' 'T_Title' -340 327 1 1
Check-Transform 'version line 14 px up' 'OptMain' 'N_Size' -337 273 1 1
Check 'game icon rounded 20' ((Usd 'OptMain' 'P_Banner') -match 'S_RoundRadius=\[20\.0\]') ''
$label = RoleRgba 'label'
$p = Pane $new 'OptMain' 'T_Title'; Check "title $label" ($p.FontTop -eq $label -and $p.FontBottom -eq $label) "$($p.FontTop) $($p.FontBottom)"
foreach ($n in 'T_Title', 'T_Version', 'T_Publisher', 'P_Sepalate_00') { PaletteOff 'OptMain' $n }
$sec = RoleRgba 'secondary'
foreach ($n in 'T_Version', 'T_Publisher') { $p = Pane $new 'OptMain' $n; Check "$n $sec" ($p.FontTop -eq $sec -and $p.FontBottom -eq $sec) "$($p.FontTop) $($p.FontBottom)" }
Material "version divider $(RoleRgba 'tertiary')" 'OptMain' 'P_Sepalate_00' (RoleRgba 'secondary-clear') (RoleRgba 'tertiary')
Hidden 'OptMain' 'L_Line'
# footer frame: an empty placeholder the menu fits the HOME Menu footer to (1040 wide on the sheet dialogs:
# hints' right edge 34 px inside it, x 1126; 1280 on full screens: 42 px, x 1238); its height did nothing
# (round 1). Widened 70 px about its centre so the hints' right edge lands on the sheet's edge (x 1160)
Check-Transform 'footer frame 1110 wide, centred' 'OptMain' 'N_Footer' 0 -360 1 1 1110 72

# sidebar rows: Settings look on the stock 64 px pitch: parts 44 px left (text at x 152), fill 328x56 drawn
# (part boxes 351.43x61.25 x the rows' magnify 0.9333 x 0.9143) at +28 (x 136-464), rounded accent-fill driven by
# the Active anim, ring hidden; separators x 152-448 (magnify in parts.json). Row text as Settings' (Check-NavRow:
# white, palette off in dark; light on the palette [9, 20, 0, 0], the system's text grey, white on the fill)
foreach ($n in 'L_Other', 'L_Update', 'L_Story') { $p = Pane $new 'OptNav' $n; Check "row $n moved" ($p.PosX -eq -44 -and $p.PosY -eq -32) "pos=$($p.PosX),$($p.PosY)" }
foreach ($n in 'L_Delete', 'L_Point') { $p = Pane $new 'OptNav' $n; Check "row $n moved" ($p.PosX -eq -44 -and $p.PosY -eq -63) "pos=$($p.PosX),$($p.PosY)" }
foreach ($n in 'L_Line_00', 'L_Line_01') { Check-Transform "separator $n moved" 'OptNav' $n -16 -15 1 1 296 2 }
Check-NavRow 'BtnNav_Root' 351.4286 61.25 28 14
Check-RowBoxes 'BtnNav_Root' 'OptNav' 351.4286 61.25 28 5 328 56
Check-ActiveFill 'BtnNav_Root'
Check 'row subtext active slot off' ((Usd 'BtnNav_Root' 'T_Sub') -match 'C_W=\[12, 0, 12, 0\]') ''

# part instances (parts.json): the rows' and separators' own palette overrides cleared, separators widened
$out = @(& $py -I (Join-Path $root 'scripts/prt_patch.py') check $script:szs $script:stockSzs (Join-Path $root 'src/themes/options/parts.json'))
$out | ForEach-Object { Write-Host $_ }
$bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
if ($bad) { $script:fail += $bad } elseif ($LASTEXITCODE -ne 0 -or $out.Count -lt 8) { Check 'part instances' $false "prt_patch.py exited $LASTEXITCODE, $($out.Count) lines" }

# separators (Line_Root, also inside LinePlate); content rows: focus plate (popup-row-alt-p220: #2C2C2E, lighter than
# the dark sheet / #767680 at 12%), text the label colour
Material "separator $(RoleRgba 'separator-line')" 'Line_Root' 'P_Line' (RoleRgba 'separator-line-clear') (RoleRgba 'separator-line'); PaletteOff 'Line_Root' 'P_Line'
Material "content row plate $(RoleRgba 'popup-row-alt-p220')" 'BtnListPlateNml' 'P_BtnBase' (RoleRgba 'popup-row-alt-p220-clear') (RoleRgba 'popup-row-alt-p220'); PaletteOff 'BtnListPlateNml' 'P_BtnBase'
$p = Pane $new 'BtnListPlateNml' 'T_00'; Check "content row text $label" ($p.FontTop -eq $label) "$($p.FontTop)"; PaletteOff 'BtnListPlateNml' 'T_00'

# tap highlights: every touch plate in the accent fill, palette off, rounded
Check-TouchPlates 'src/themes/options/layout.json'
# the system accent (palette 18, mint) and the colour drawn on it (20) off the palette: the theme's accent, its text
# blue, white
Check-Accent 'src/themes/options/layout.json'
Check-Lock 'src/themes/options/layout.json'
Finish
