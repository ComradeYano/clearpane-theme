# Reads the patched Flaunch.szs (All Software) back and checks every change in
# src/themes/apps/layout.json landed, and that FlcCntMain is otherwise unchanged. Exits 1 on any failure.
# Usage: powershell -File scripts/verify_apps.ps1
# (verify_common.ps1: the style's apply folder, Pane, Check, Usd, Role / RoleRgba)
. (Join-Path $PSScriptRoot 'verify_common.ps1')
Open-Szs '0100000000001000' 'Flaunch.szs'

# focus ring: Flaunch has its own Cursor3, patched like Home's (the accent, no glow, palette/border/shadow off)
$p = Pane $new 'Cursor3' 'P_Grow'; Check 'cursor glow hidden' (-not $p.Visible) "visible=$($p.Visible)"
$p = Pane $new 'Cursor3' 'P_Main'; Check "cursor colour $(RoleRgba 'accent')" ($p.MatBack -eq (RoleRgba 'accent') -and $p.MatFore -eq (RoleRgba 'accent-clear')) "black=$($p.MatFore) white=$($p.MatBack)"
$u = Usd 'Cursor3' 'P_Main'
Check 'cursor palette off'  ($u -match 'C_W=\[0, 0, 0, 0\]' -and $u -match 'C_B=\[0, 0, 0, 0\]') ''
Check 'cursor border off'   ($u -match 'S_BorderColorSelect0=\[0\]' -and $u -match 'S_BorderColor0=\[0\.0, 0\.0, 0\.0, 0\.0\]') ''
Check 'cursor shadow off'   ($u -match 'S_DropShadowColorSelect=\[0\]' -and $u -match 'S_DropShadowColor=\[0\.0, 0\.0, 0\.0, 0\.0\]') ''

# tiles: 10 px corners (design .gt), ring and inner frame 12 (178 px box, 2 px outside the 174 tile)
foreach ($r in @(@('P_IconGame', '10'), @('P_Blank', '10'), @('P_BtnBase', '10'), @('P_BtnDecideKey', '10'), @('P_BtnTouch', '10'), @('P_InnerCursor', '12'), @('N_BtnFocusKey', '12'))) {
  Check "tile $($r[0]) radius $($r[1])" ((Usd 'FlcBtnIconGame' $r[0]) -match "S_RoundRadius=\[$($r[1])\.0\]") ''
}

# focused-game name bubble: the card overall (dark #1C1C1E at 86%: material alpha 0xE9 x pane alpha 240)
foreach ($n in 'P_Line','P_Tip') {
  $p = Pane $new 'FlcBalloon' $n
  Check "bubble $n $(RoleRgba 'card-p240')" ($p.MatBack -eq (RoleRgba 'card-p240') -and $p.MatFore -eq (RoleRgba 'card-opaque-clear')) "black=$($p.MatFore) white=$($p.MatBack) pane alpha=$($p.Alpha)"
  Check "bubble $n palette off" ((Usd 'FlcBalloon' $n) -match 'C_W=\[0, 0, 0, 0\]') ''
}
# the bubble's name text: P_Color paints it through the text's alpha (blend dstA, 1-dstA), stock slot 43; both styles
# lock it to the label colour (white on the dark bubble, black on the white one; dark since 2026-11-15: the same fix
# as the HOME title, so no system palette colour reaches the text)
Material "bubble name $(RoleRgba 'label') (P_Color)" 'FlcBalloon' 'P_Color' (RoleRgba 'label-clear') (RoleRgba 'label')
PaletteOff 'FlcBalloon' 'P_Color'

# sort button arrow: the secondary label colour; header rule hidden
$p = Pane $new 'BtnExpand' 'P_Arw'; Check "sort arrow $(RoleRgba 'secondary')" ($p.MatBack -eq (RoleRgba 'secondary')) "white=$($p.MatBack)"
Check 'sort arrow palette off' ((Usd 'BtnExpand' 'P_Arw') -match 'C_W=\[0, 0, 0, 0\]') ''
$p = Pane $new 'LineHeader_Root' 'P_Line'; Check 'header rule hidden' (-not $p.Visible -and $p.ScaleX -eq 0 -and $p.ScaleY -eq 0) "visible=$($p.Visible) scale=$($p.ScaleX),$($p.ScaleY)"

# background fades held at alpha 255 (src/themes/apps/anims.json): no grey between screens
$dump = Join-Path $root 'scripts/bflan_dump.py'; $stockSzs = Join-Path $root 'build/sysdata/0100000000001000/Flaunch.szs'
foreach ($an in 'BaseBg_In','BaseBg_Out','BgNml_In','BgNml_Out') {
  $f = "anim/$an.bflan"; $s = @(& $py -I $dump $stockSzs $f); $n = @(& $py -I $dump $szs $f)
  $track = @($n | Where-Object { $_ -match '^\s+pane N_Root\s+FLVC \[0\] alpha\s' })
  $vals = @($track -split '\s+' | Where-Object { $_ -match '^-?[\d.]+:' } | ForEach-Object { ($_ -split ':')[1] })
  Check "$an background held at alpha 255" ($track.Count -eq 1 -and $vals.Count -ge 1 -and @($vals | Where-Object { $_ -ne '255' }).Count -eq 0) "keys=$($vals -join ',')"
  $rest = @(Compare-Object @($s | Where-Object { $_ -notmatch 'pane N_Root\s+FLVC \[0\] alpha' }) @($n | Where-Object { $_ -notmatch 'pane N_Root\s+FLVC \[0\] alpha' }))
  Check "$an otherwise stock" ($s.Count -ge 2 -and $rest.Count -eq 0) (($rest | ForEach-Object { "$($_.SideIndicator)$($_.InputObject.Trim())" }) -join ' | ')
}

# FlcCntMain otherwise unchanged; background pane added to BgNml
$a = [PaneDump.Dumper]::Flatten($old['blyt/FlcCntMain.bflyt'], $old, 0); $b = [PaneDump.Dumper]::Flatten($new['blyt/FlcCntMain.bflyt'], $new, 0)
$byName = @{}; foreach ($x in $b) { $byName[$x.Name] = $x }
$changed = @(); foreach ($x in $a) { $y = $byName[$x.Name]
  if (-not $y) { $changed += "$($x.Name)(missing)"; continue }
  # the header rule is scaled to 0 on purpose
  if ($x.Name -eq 'P_Line') { continue }
  if ($x.AbsX -ne $y.AbsX -or $x.AbsY -ne $y.AbsY -or $x.AbsW -ne $y.AbsW -or $x.AbsH -ne $y.AbsH -or $x.Visible -ne $y.Visible) { $changed += $x.Name } }
Check 'FlcCntMain otherwise unchanged' ($a.Count -eq $b.Count -and $changed.Count -eq 0) "$($b.Count) panes; changed: $($changed -join ',')"
$sa = [PaneDump.Dumper]::Flatten($old['blyt/BgNml.bflyt'], $old, 0); $sb = [PaneDump.Dumper]::Flatten($new['blyt/BgNml.bflyt'], $new, 0)
$added = $sb | Where-Object { -not ($sa.Name -contains $_.Name) } | ForEach-Object { $_.Name }
Check 'background pane added' ($added.Count -ge 1) ($added -join ',')

# tap highlights (touch_patch.py, merged at build time): every touch plate #0974E0 with the palette off and
# rounded (tiles keep their radius 10)
$out = @(& $py -I (Join-Path $root 'scripts/touch_patch.py') check $szs (Join-Path $root 'build/sysdata/0100000000001000/Flaunch.szs') (Join-Path $root 'src/themes/apps/layout.json'))
$out | ForEach-Object { Write-Host $_ }
$bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
if ($bad) { $fail += $bad } elseif ($LASTEXITCODE -ne 0) { Check 'tap plates' $false "touch_patch.py exited $LASTEXITCODE" }
# accent (accent_patch.py, merged at build time): every pane that took the system accent (palette 18, mint) or the
# colour drawn on it (20) is off the palette: #0A84FF, #54A9FF text and key icons, white on the blue
$out = @(& $py -I (Join-Path $root 'scripts/accent_patch.py') check $szs (Join-Path $root 'build/sysdata/0100000000001000/Flaunch.szs') (Join-Path $root 'src/themes/apps/layout.json'))
$out | ForEach-Object { Write-Host $_ }
$bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
if ($bad) { $fail += $bad } elseif ($LASTEXITCODE -ne 0) { Check 'accent' $false "accent_patch.py exited $LASTEXITCODE" }
# palette lock (palette_lock.py): panes still on a system palette slot with a known role on the theme's colours
$out = @(& $py -I (Join-Path $root 'scripts/palette_lock.py') check $szs (Join-Path $root 'build/sysdata/0100000000001000/Flaunch.szs') (Join-Path $root 'src/themes/apps/layout.json'))
$out | ForEach-Object { Write-Host $_ }
$bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
if ($bad) { $fail += $bad } elseif ($LASTEXITCODE -ne 0) { Check 'palette lock' $false "palette_lock.py exited $LASTEXITCODE" }
Check-CopyLock 'src/themes/apps/layout.json'

if ($fail) { Write-Host "$fail check(s) failed"; exit 1 } else { Write-Host 'all checks passed' }
