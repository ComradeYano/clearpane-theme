# Reads the patched ResidentMenu.szs back and checks every change in src/themes/home/layout.json
# landed, and that nothing else in RdtBase moved. Exits 1 on any failure.
# Usage: powershell -File scripts/verify_home.ps1
# (verify_common.ps1: the style's apply folder $outDir, Pane, Check, Role / RoleRgba, $light)
. (Join-Path $PSScriptRoot 'verify_common.ps1')
Open-Szs '0100000000001000' 'ResidentMenu.szs'
$apply = Join-Path $root "$outDir/apply/0100000000001000"

$p = Pane $new 'RdtBase' 'L_BtnSplay'; Check 'GameShare shown' ($p.Visible) "visible=$($p.Visible)"
$p = Pane $new 'Cursor3' 'P_Grow';     Check 'cursor glow hidden' (-not $p.Visible) "visible=$($p.Visible)"
$p = Pane $new 'Cursor3' 'P_Main';     Check "cursor colour $(RoleRgba 'accent')" ($p.MatBack -eq (RoleRgba 'accent') -and $p.MatFore -eq (RoleRgba 'accent-clear')) "black=$($p.MatFore) white=$($p.MatBack)"
foreach ($b in 'RdtBtnLR','RdtBtnNtf','RdtBtnShop','RdtBtnPvr','RdtBtnSplay','RdtBtnCtrl','RdtBtnVgc','RdtBtnSet','RdtBtnPow') {
  $p = Pane $new $b 'P_PictBase'; Check "$b disc clear" (($p.VertexColors | Where-Object { $_ -notlike '*00' }).Count -eq 0) ($p.VertexColors -join ' ')
}
$want = RoleRgba 'red'
$p = Pane $new 'IconNew' 'P_Base_00';  Check "badge $want" ($p.VertexColors[0] -eq $want -and $p.MatBack -eq '#FFFFFFFF') "$($p.VertexColors -join ' ') white=$($p.MatBack)"
foreach ($n in 'P_Color','P_Reset') { $p = Pane $new 'RdtBalloon' $n; Check "title $n clear" ($p.VertexColors[0] -like '*00') ($p.VertexColors -join ' ') }
# the game title: T_Main / T_Sub write only alpha (the glyphs), and P_Color paints the colour through it (blend dstA,
# 1-dstA) from palette slot 42, Nintendo's cyan (2026-11-15). Font colours the title role (the mask: alpha FF); light
# also turns T_Sub and both materials' white point black (no effect on screen). Both styles take P_Color off the
# palette in accent-text-bare (dark since 2026-11-15, the user: "Dark should get the same fix")
$want = RoleRgba 'title'
$p = Pane $new 'RdtBalloon' 'T_Main';  Check "title text $want" ($p.FontTop -eq $want -and $p.FontBottom -eq $want) "$($p.FontTop) $($p.FontBottom)"
if ($light) {
  foreach ($n in 'T_Main', 'T_Sub') {
    $p = Pane $new 'RdtBalloon' $n; Check "title $n font and material white point $want" ($p.FontTop -eq $want -and $p.FontBottom -eq $want -and $p.MatBack -eq $want) "$($p.FontTop) $($p.FontBottom) material $($p.MatBack)"
  }
}
Material "title colour $(RoleRgba 'accent-text-bare') (P_Color)" 'RdtBalloon' 'P_Color' (RoleRgba 'accent-text-bare-clear') (RoleRgba 'accent-text-bare')
PaletteOff 'RdtBalloon' 'P_Color'
# the Change User prompt under the first tile (RdtBase_BtnChangeUserIn): its text and icon were slot 42 too
foreach ($n in 'T_00', 'P_Pict') {
  Material "Change User $n $(RoleRgba 'accent-text-bare')" 'RdtBtnChangeUser' $n (RoleRgba 'accent-text-bare-clear') (RoleRgba 'accent-text-bare')
  PaletteOff 'RdtBtnChangeUser' $n
}
$u = Usd 'RdtBtnChangeUser' 'P_Pict'; Check 'Change User icon black point off the palette' ($u -match 'C_B=\[0, 0, 0, 0\]') $u.Trim()

# icons: the tool resizes each icon pane to 64x56; ours centres each on its button at scale 1
# (stock: album N_Pos +4,+2, news 1 px low, controllers N_ScaleTest 0.83), draws it in the glyph colour
# with the palette off (black point the glyph at alpha 0: no a^2 edge darkening), and lowers the label
$icons = @(@('RdtBtnLR','P_LR_00'), @('RdtBtnNtf','P_PictNtf_00'), @('RdtBtnShop','P_Pict'), @('RdtBtnPvr','P_Pict_00'), @('RdtBtnSplay','P_Pict_00'), @('RdtBtnCtrl','P_Form'), @('RdtBtnVgc','P_Pict_00'), @('RdtBtnSet','P_Pict'), @('RdtBtnPow','P_Pict_00'))
foreach ($i in $icons) {
  $p = Pane $new $i[0] $i[1]; Check "icon $($i[0])" ($p.Width -eq 64 -and $p.Height -eq 56) "$($p.Width)x$($p.Height)"
  # stock layouts store some scales as 0.9999999
  Check "icon $($i[0]) centred, scale 1" ([math]::Abs($p.CenterX) -lt 0.01 -and [math]::Abs($p.CenterY) -lt 0.01 -and [math]::Abs($p.AccScaleX - 1) -lt 1e-4 -and [math]::Abs($p.AccScaleY - 1) -lt 1e-4) "centre=$($p.CenterX),$($p.CenterY) scale=$($p.AccScaleX)"
  Check "icon $($i[0]) $(RoleRgba 'glyph')" ($p.MatFore -eq (RoleRgba 'glyph-clear') -and $p.MatBack -eq (RoleRgba 'glyph')) "black=$($p.MatFore) white=$($p.MatBack)"
  $t = Pane $new $i[0] 'N_Tip'; Check "label $($i[0]) lowered" ($t.PosX -eq 0 -and $t.PosY -eq -71) "pos=$($t.PosX),$($t.PosY)"
}

# user data: cursor keeps our colours, outline blue, no glow; applet label off the palette
$usd = & $py -I (Join-Path $root 'scripts/usd_dump.py') (Join-Path $apply 'ResidentMenu.szs') 'blyt/Cursor3.bflyt' 'blyt/RdtBalloonSystemApplet.bflyt' | Out-String
$main = ($usd -split "`n" | Where-Object { $_ -match '^\s+P_Main:' }) -join ''
# Themezer docs: C_W/C_B 0 = no palette override (100 is a real palette slot, white);
# select 0 + zero colour = border / shadow off.
Check 'cursor palette off (C_W/C_B 0)' ($main -match 'C_W=\[0, 0, 0, 0\]' -and $main -match 'C_B=\[0, 0, 0, 0\]') ''
Check 'cursor border off'          ($main -match 'S_BorderColorSelect0=\[0\]' -and $main -match 'S_BorderColor0=\[0\.0, 0\.0, 0\.0, 0\.0\]') ''
Check 'cursor shadow off'          ($main -match 'S_DropShadowColorSelect=\[0\]' -and $main -match 'S_DropShadowColor=\[0\.0, 0\.0, 0\.0, 0\.0\]') ''
$lbl = ($usd -split "`n" | Where-Object { $_ -match '^\s+T_Main:' }) -join ''
Check 'applet label palette off'   ($lbl -match 'C_W=\[0, 0, 0, 0\]') ''
$bdg = "$(& $py -I (Join-Path $root 'scripts/usd_dump.py') (Join-Path $apply 'ResidentMenu.szs') 'blyt/IconNew.bflyt' | Where-Object { $_ -match '^\s+P_Base_00:' })"
Check "badge palette off (exact $(RoleRgba 'red'))" ($bdg -match 'C_W=\[0, 0, 0, 0\]') ''
Check 'tile cursor radius 16'      ($main -match 'S_RoundRadius=\[16\.0\]') ''

# icon palettes off (P_LR_00 has none); tiles rounded (12 on the tile, 16 on the 264 focus frame)
foreach ($i in $icons | Where-Object { $_[0] -ne 'RdtBtnLR' }) {
  $u = & $py -I (Join-Path $root 'scripts/usd_dump.py') (Join-Path $apply 'ResidentMenu.szs') "blyt/$($i[0]).bflyt" | Where-Object { $_ -match "^\s+$($i[1]):" }
  Check "icon $($i[0]) palette off" ("$u" -match 'C_W=\[0, 0, 0, 0\]') ''
}
$u = & $py -I (Join-Path $root 'scripts/usd_dump.py') (Join-Path $apply 'ResidentMenu.szs') 'blyt/RdtBtnIconGame.bflyt'
foreach ($r in @(@('P_IconGame', '12'), @('P_Blank', '12'), @('P_BtnDecideKey', '12'), @('P_BtnTouch', '12'), @('P_InnerCursor', '16'))) {
  $line = $u | Where-Object { $_ -match "^\s+$($r[0]):" }
  Check "tile $($r[0]) radius $($r[1])" ("$line" -match "S_RoundRadius=\[$($r[1])\.0\]") ''
}
$want = RoleRgba 'label'
$p = Pane $new 'RdtBalloonSystemApplet' 'T_Main'; Check "applet label $want" ($p.FontTop -eq $want -and $p.MatBack -eq '#FFFFFFFF') "$($p.FontTop) $($p.MatBack)"

# footer line (common.szs, shared by every screen) scaled to 0
$cs = [PaneDump.Dumper]::LoadSzs((Join-Path $apply 'common.szs'), [ref]$null)
foreach ($n in 'L_Line_00','L_Line_01','L_Line_02') { $p = Pane $cs 'FooterAll' $n; Check "footer $n hidden" ($p.ScaleX -eq 0 -and $p.ScaleY -eq 0) "scale=$($p.ScaleX),$($p.ScaleY)" }
# console icon at the footer's bottom left (user, 2026-11-09): scale 0, since FooterAll_ChangeCnt toggles its
# visibility. One footer serves every HOME Menu screen, so it goes on Home, Settings, News and All Software alike
$p = Pane $cs 'FooterAll' 'L_Ctrl'; Check 'footer console icon hidden (scale 0)' ($p.ScaleX -eq 0 -and $p.ScaleY -eq 0) "visible=$($p.Visible) scale=$($p.ScaleX),$($p.ScaleY)"
# colour fade kept at stock scale: switching it off (round 8) didn't change the Settings -> HOME grey flash
$p = Pane $cs 'SystemColorFader' 'P_Capture'; Check 'colour fade stock scale' ($p.ScaleX -eq 1 -and $p.ScaleY -eq 1) "scale=$($p.ScaleX),$($p.ScaleY)"
# flash test 2 (2026-11-11): the app fader's full-screen plate (no palette, so whatever it shows is set in code;
# SystemAppletFader_In / _Out fade it over the screen when an app opens / closes) hidden; nothing animates the pane itself
$p = Pane $cs 'SystemAppletFader' 'P_Capture'; Check 'app fader capture plate hidden (flash test 2)' (-not $p.Visible -and $p.ScaleX -eq 0 -and $p.ScaleY -eq 0) "visible=$($p.Visible) scale=$($p.ScaleX),$($p.ScaleY)"
# screen-change fades (common.szs): stock palette slot 5 grey -> the fade colour (the wallpaper's navy #101B48 /
# Daylight's #E1E6F4), palette off
$ccs = Join-Path $apply 'common.szs'
foreach ($i in @(@('SystemColorFader','P_Capture'), @('SystemAppletFader','P_Base'), @('BgNml','P_Bg_00'))) {
  $p = Pane $cs $i[0] $i[1]; Check "fade $($i[0]) $($i[1]) $(RoleRgba 'fade')" ($p.MatBack -eq (RoleRgba 'fade') -and $p.MatFore -eq (RoleRgba 'fade-clear')) "black=$($p.MatFore) white=$($p.MatBack)"
  $u = "$(& $py -I (Join-Path $root 'scripts/usd_dump.py') $ccs "blyt/$($i[0]).bflyt" | Where-Object { $_ -match "^\s+$($i[1]):" })"
  Check "fade $($i[0]) $($i[1]) palette off" ($u -match 'C_W=\[0, 0, 0, 0\]' -and $u -match 'C_B=\[0, 0, 0, 0\]') ''
}

# background fades held at alpha 255 (src/themes/home/anims.json): no grey between screens
$stockRes = Join-Path $root 'build/sysdata/0100000000001000/ResidentMenu.szs'; $newRes = Join-Path $apply 'ResidentMenu.szs'
foreach ($an in 'BgNml_In','BgNml_Out') {
  $f = "anim/$an.bflan"; $s = @(& $py -I $dump $stockRes $f); $n = @(& $py -I $dump $newRes $f)
  $track = @($n | Where-Object { $_ -match '^\s+pane N_Root\s+FLVC \[0\] alpha\s' })
  $vals = @($track -split '\s+' | Where-Object { $_ -match '^-?[\d.]+:' } | ForEach-Object { ($_ -split ':')[1] })
  Check "$an background held at alpha 255" ($track.Count -eq 1 -and $vals.Count -ge 1 -and @($vals | Where-Object { $_ -ne '255' }).Count -eq 0) "keys=$($vals -join ',')"
  $rest = @(Compare-Object @($s | Where-Object { $_ -notmatch 'pane N_Root\s+FLVC \[0\] alpha' }) @($n | Where-Object { $_ -notmatch 'pane N_Root\s+FLVC \[0\] alpha' }))
  Check "$an otherwise stock" ($s.Count -ge 2 -and $rest.Count -eq 0) (($rest | ForEach-Object { "$($_.SideIndicator)$($_.InputObject.Trim())" }) -join ' | ')
}

# nothing else in RdtBase moved or changed visibility
$a = [PaneDump.Dumper]::Flatten($old['blyt/RdtBase.bflyt'], $old, 0); $b = [PaneDump.Dumper]::Flatten($new['blyt/RdtBase.bflyt'], $new, 0)
$moved = @(); for ($k = 0; $k -lt $a.Count; $k++) { $x = $a[$k]; $y = $b[$k]
  if ($x.Name -ne $y.Name -or $x.AbsX -ne $y.AbsX -or $x.AbsY -ne $y.AbsY -or $x.AbsW -ne $y.AbsW -or $x.AbsH -ne $y.AbsH -or $x.Visible -ne $y.Visible) { $moved += $x.Name } }
Check 'RdtBase otherwise unchanged' ($a.Count -eq $b.Count -and $moved.Count -eq 0) "$($b.Count) panes; changed: $($moved -join ',')"
Check 'bg pane added' (($b | Where-Object { $_.Name -like 'L_BgNml*' }).Count -ge 1) ''

# footer hints (common FooterBtn, every HOME Menu screen): head spacer 6 (stock 16), so the menu-sized tap
# capsules of "B Back" / "A OK" start and end on the Settings hint pill's ends (x 1017 / 1238)
$p = Pane $cs 'FooterBtn' 'N_HeadPadding'; Check 'footer hint head spacer 6' ($p.Width -eq 6 -and $p.Height -eq 6) "size=$($p.Width)x$($p.Height)"
# hints raised 5 px (centred on y 679): the hint pills' bottom edge level with the list panels' (y 703; user,
# round 11); no animation moves N_Right (FooterAll anims only fade N_Root_00)
$p = Pane $cs 'FooterAll' 'N_Right'; Check 'footer hints raised 5 px' ($p.PosX -eq 640 -and $p.PosY -eq 41) "pos=$($p.PosX),$($p.PosY)"

# HOME Menu dialogs (common.szs; design/proposals/CloseSoftware.html, approved 2026-11-10), the approved popup style:
# plate glass the popup (#2D3038 / white at 90%), radius 28, shadow and palette off; the close-software message the
# label with the palette off; separator lines off in every button bar; dialog buttons popup-row cards r14
# (541.09x56.57 x the bar's magnify: 496 / 247 / 165 px), labels in the label colour, 24 px up; two-button rows at
# x -/+135.5, three-button rows at -/+189.3 (cards 24 px apart); the cards shown at rest (focus fades held at 220);
# the archive's own cursor the accent, no glow.
# The game icon (IconGame P_Icon) has no user data, so it can't take a radius: it stays square.
function UsdOf($file, $pane) { "$(& $py -I (Join-Path $root 'scripts/usd_dump.py') $ccs "blyt/$file.bflyt" | Where-Object { $_ -match "^\s+${pane}:" })" }
$p = Pane $cs 'Cursor3' 'P_Grow'; Check 'dialog cursor glow hidden' (-not $p.Visible) "visible=$($p.Visible)"
$p = Pane $cs 'Cursor3' 'P_Main'; Check "dialog cursor $(RoleRgba 'accent')" ($p.MatBack -eq (RoleRgba 'accent') -and $p.MatFore -eq (RoleRgba 'accent-clear')) "black=$($p.MatFore) white=$($p.MatBack)"
$want = RoleRgba 'popup'
$p = Pane $cs 'DBaseNml' 'P_Base'
Check "dialog plate glass $want" ((@($p.VertexColors) -join ',') -eq (@($want, $want, $want, $want) -join ',') -and $p.MatBack -eq '#FFFFFFFF') "$($p.VertexColors -join ',') white=$($p.MatBack)"
$u = UsdOf 'DBaseNml' 'P_Base'; Check 'dialog plate radius 28, palette and shadow off' ($u -match 'C_W=\[0, 0, 0, 0\]' -and $u -match 'S_RoundRadius=\[28\.0\]' -and $u -match 'S_DropShadowColorSelect=\[0\]') $u.Trim()
$want = RoleRgba 'label'
$p = Pane $cs 'DCntIconLauncherText' 'T_00'; $u = UsdOf 'DCntIconLauncherText' 'T_00'
Check "close-software message $want, palette off" ($p.FontTop -eq $want -and $p.FontBottom -eq $want -and $p.MatBack -eq '#FFFFFFFF' -and $u -match 'C_W=\[0, 0, 0, 0\]') "$($p.FontTop) material $($p.MatBack) $($u.Trim())"
$lines = @{ 'DBtnNml1' = @('L_Line_00'); 'DBtnNml2' = @('L_Line_00', 'L_Line_01'); 'DBtnNml3' = @('L_Line_00', 'L_Line_01', 'L_Line_02')
  'DBtnVertical3' = @('L_Line_00', 'L_Line_01', 'L_Line_02'); 'DBtnTop1Btm1' = @('L_Line_00', 'L_Line_01'); 'DBtnTop1Btm2' = @('L_Line_00', 'L_Line_01', 'L_Line_02')
  'DBtnTop1ExBtm1' = @('L_Line_01'); 'DBtnTop1ExBtm2' = @('L_Line_01', 'L_Line_02') }
foreach ($l in $lines.Keys) { foreach ($n in $lines[$l]) { $p = Pane $cs $l $n; Check "dialog $l $n off" (-not $p.Visible -and $p.ScaleX -eq 0 -and $p.ScaleY -eq 0) "visible=$($p.Visible) scale=$($p.ScaleX),$($p.ScaleY)" } }
foreach ($b in @(@('DBtnNml2', 'L_Btn_00', 135.5, -37), @('DBtnNml2', 'L_Btn_01', -135.5, -37), @('DBtnNml3', 'L_Btn_00', 189.3, -37), @('DBtnNml3', 'L_Btn_01', -189.3, -37), @('DBtnTop1Btm2', 'L_Btn_00', 135.5, -109), @('DBtnTop1Btm2', 'L_Btn_01', -135.5, -109))) {
  $p = Pane $cs $b[0] $b[1]; Check "dialog $($b[0]) $($b[1]) at ($($b[2]), $($b[3]))" ([math]::Abs($p.PosX - $b[2]) -lt 1e-3 -and [math]::Abs($p.PosY - $b[3]) -lt 1e-3) "pos=$($p.PosX),$($p.PosY)"
}
$p = Pane $cs 'BtnDialogNml' 'N_Root'; Check 'dialog buttons 24 px up' ($p.PosX -eq 0 -and $p.PosY -eq 24) "pos=$($p.PosX),$($p.PosY)"
foreach ($n in 'P_BtnBase', 'P_BtnFocusKeyInv', 'P_BtnDecideKey', 'P_BtnTouch', 'N_BtnFocusKey', 'B_Hit') {
  $p = Pane $cs 'BtnDialogNml' $n; Check "dialog button $n 541.09x56.57" ([math]::Abs($p.Width - 541.0909) -lt 1e-3 -and [math]::Abs($p.Height - 56.5714) -lt 1e-3) "size=$($p.Width)x$($p.Height)"
}
$p = Pane $cs 'BtnDialogNml' 'P_BtnBase'; $u = UsdOf 'BtnDialogNml' 'P_BtnBase'
$want = RoleRgba 'popup-row-p220'
Check "dialog button card $want, radius 14, palette off" ($p.MatBack -eq $want -and $p.MatFore -eq (RoleRgba 'popup-row-p220-clear') -and $u -match 'C_W=\[0, 0, 0, 0\]' -and $u -match 'S_RoundRadius=\[14\.0\]') "black=$($p.MatFore) white=$($p.MatBack) $($u.Trim())"
$u = UsdOf 'BtnDialogNml' 'N_BtnFocusKey'; Check 'dialog button ring radius 14' ($u -match 'S_RoundRadius=\[14\.0\]') $u.Trim()
$want = RoleRgba 'label'
$p = Pane $cs 'BtnDialogNml' 'T_00'; $u = UsdOf 'BtnDialogNml' 'T_00'
Check "dialog button label $want, palette off (stock slot 77, mint)" ($p.FontTop -eq $want -and $p.FontBottom -eq $want -and $u -match 'C_W=\[0, 0, 0, 0\]') "$($p.FontTop) $($u.Trim())"
$stockCs = Join-Path $root 'build/sysdata/0100000000001000/common.szs'
# round 2: the usable state (BtnDialogNml_Invalid at frame 0, most likely set on every button when a dialog opens)
# also shows the card: the empty N_BtnCntF's dim track renamed to P_BtnBase and held at 220; the rest stock
$f = 'anim/BtnDialogNml_Invalid.bflan'; $s = @(& $py -I $dump $stockCs $f); $n = @(& $py -I $dump $ccs $f)
$track = @($n | Where-Object { $_ -match '^\s+pane P_BtnBase\s+FLVC \[0\] alpha\s' })
$vals = @($track -split '\s+' | Where-Object { $_ -match '^-?[\d.]+:' } | ForEach-Object { ($_ -split ':')[1] })
Check 'BtnDialogNml_Invalid shows the card at 220 (N_BtnCntF track moved)' ($track.Count -eq 1 -and $vals.Count -ge 1 -and @($vals | Where-Object { $_ -ne '220' }).Count -eq 0 -and @($n | Where-Object { $_ -match 'pane N_BtnCntF\s' }).Count -eq 0) "keys=$($vals -join ',')"
$rest = @(Compare-Object @($s | Where-Object { $_ -notmatch 'pane N_BtnCntF\s' }) @($n | Where-Object { $_ -notmatch 'pane P_BtnBase\s+FLVC' }))
Check 'BtnDialogNml_Invalid otherwise stock' ($s.Count -ge 2 -and $rest.Count -eq 0) (($rest | ForEach-Object { "$($_.SideIndicator)$($_.InputObject.Trim())" }) -join ' | ')
foreach ($an in 'BtnDialogNml_FocusKey', 'BtnDialogNml_UnFocusKey') {
  $f = "anim/$an.bflan"; $s = @(& $py -I $dump $stockCs $f); $n = @(& $py -I $dump $ccs $f)
  $track = @($n | Where-Object { $_ -match '^\s+pane P_BtnBase\s+FLVC \[0\] alpha\s' })
  $vals = @($track -split '\s+' | Where-Object { $_ -match '^-?[\d.]+:' } | ForEach-Object { ($_ -split ':')[1] })
  Check "$an card held at alpha 220" ($track.Count -eq 1 -and $vals.Count -ge 1 -and @($vals | Where-Object { $_ -ne '220' }).Count -eq 0) "keys=$($vals -join ',')"
  $rest = @(Compare-Object @($s | Where-Object { $_ -notmatch 'pane P_BtnBase\s+FLVC \[0\] alpha' }) @($n | Where-Object { $_ -notmatch 'pane P_BtnBase\s+FLVC \[0\] alpha' }))
  Check "$an otherwise stock" ($s.Count -ge 2 -and $rest.Count -eq 0) (($rest | ForEach-Object { "$($_.SideIndicator)$($_.InputObject.Trim())" }) -join ' | ')
}
# tap highlights (touch_patch.py, merged at build time): every touch plate in ResidentMenu.szs and common.szs
# #0974E0 with the palette off and rounded; the footer hints' plate a 50 px capsule
foreach ($t in @(@('ResidentMenu.szs', 'layout.json'), @('common.szs', 'common.json'))) {
  $out = @(& $py -I (Join-Path $root 'scripts/touch_patch.py') check (Join-Path $apply $t[0]) (Join-Path $root "build/sysdata/0100000000001000/$($t[0])") (Join-Path $root "src/themes/home/$($t[1])"))
  $out | ForEach-Object { Write-Host $_ }
  $bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
  if ($bad) { $fail += $bad } elseif ($LASTEXITCODE -ne 0) { Check "tap plates $($t[0])" $false "touch_patch.py exited $LASTEXITCODE" }
}
# accent (accent_patch.py, merged at build time): every pane in ResidentMenu.szs and common.szs that took the system
# accent (palette 18, mint) or the colour drawn on it (20) is off the palette: #0A84FF, #54A9FF text, white on the blue
foreach ($t in @(@('ResidentMenu.szs', 'layout.json'), @('common.szs', 'common.json'))) {
  $out = @(& $py -I (Join-Path $root 'scripts/accent_patch.py') check (Join-Path $apply $t[0]) (Join-Path $root "build/sysdata/0100000000001000/$($t[0])") (Join-Path $root "src/themes/home/$($t[1])"))
  $out | ForEach-Object { Write-Host $_ }
  $bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
  if ($bad) { $fail += $bad } elseif ($LASTEXITCODE -ne 0) { Check "accent $($t[0])" $false "accent_patch.py exited $LASTEXITCODE" }
}
if ($light) { Write-Host '  [status bar battery, light]'; Check-LightBattery }
# palette lock (palette_lock.py, merged after the tap plates and accent): panes still on a system palette slot with a
# known role on the theme's colours, so the Basic White / Black toggle leaves the theme alone
foreach ($t in @(@('ResidentMenu.szs', 'layout.json'), @('common.szs', 'common.json'))) {
  $out = @(& $py -I (Join-Path $root 'scripts/palette_lock.py') check (Join-Path $apply $t[0]) (Join-Path $root "build/sysdata/0100000000001000/$($t[0])") (Join-Path $root "src/themes/home/$($t[1])"))
  $out | ForEach-Object { Write-Host $_ }
  $bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
  if ($bad) { $fail += $bad } elseif ($LASTEXITCODE -ne 0) { Check "palette lock $($t[0])" $false "palette_lock.py exited $LASTEXITCODE" }
  Check-CopyLock "src/themes/home/$($t[1])" (Join-Path $apply $t[0]) (Join-Path $root "build/sysdata/0100000000001000/$($t[0])")
}

if ($fail) { Write-Host "$fail check(s) failed"; exit 1 } else { Write-Host 'all checks passed' }
