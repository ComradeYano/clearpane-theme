# Shared helpers for scripts/verify_<part>.ps1 (dot-source this file, then call Open-Szs).
# Reads the patched .szs from build/out/apply (build/light/out/apply for STYLE=light) and the stock one from
# build/sysdata. $light: the style is light (CLEARPANE_STYLE, the Makefile's STYLE).
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Add-Type -Path (Join-Path $root 'src/panedump/PaneDump.cs')
$py = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
$dump = Join-Path $root 'scripts/bflan_dump.py'
$fail = 0
$light = $env:CLEARPANE_STYLE -eq 'light'
$outDir = if ($light) { 'build/light/out' } else { 'build/out' }
if ($light) { Write-Host '  (light style: build/light/out)' }

function Open-Szs($titleId, $name) {
  $script:szs = Join-Path $root "$outDir/apply/$titleId/$name"
  $script:stockSzs = Join-Path $root "build/sysdata/$titleId/$name"
  $script:new = [PaneDump.Dumper]::LoadSzs($script:szs, [ref]$null)
  $script:old = [PaneDump.Dumper]::LoadSzs($script:stockSzs, [ref]$null)
}
function Pane($layouts, $file, $name) {
  $p = [PaneDump.Dumper]::Flatten($layouts["blyt/$file.bflyt"], $layouts, 0) | Where-Object { $_.Name -eq $name }
  if (-not $p) { throw "$file/$name not found" }; $p
}
function Check($label, $ok, $detail) {
  if ($ok) { Write-Host ("  ok    {0}  {1}" -f $label, $detail) } else { Write-Host ("  FAIL  {0}  {1}" -f $label, $detail); $script:fail++ }
}
# a design/roles.json value for CLEARPANE_STYLE (scripts/style.py; the Makefile's STYLE): Role 'accent' -> 'FFFF840A'
# (layout-JSON AABBGGRR), or a number. RoleRgba gives PaneDump's '#RRGGBBAA'. Expected colours come from here as each
# verify script moves to roles (LightStyle.md, stages 2-5).
$script:roleTable = $null
function Role($name) {
  if (-not $script:roleTable) { $script:roleTable = (& $py -I (Join-Path $root 'scripts/style.py') table) | ConvertFrom-Json }
  $v = $script:roleTable.$name
  if ($null -eq $v) { throw "design/roles.json has no role $name" }
  $v
}
function RoleRgba($name) { $v = Role $name; '#' + $v.Substring(6, 2) + $v.Substring(4, 2) + $v.Substring(2, 2) + $v.Substring(0, 2) }
function Usd($file, $pane) {
  "$(& $py -I (Join-Path $root 'scripts/usd_dump.py') $script:szs "blyt/$file.bflyt" | Where-Object { $_ -match "^\s+${pane}:" })"
}
function Hidden($file, $name) {
  $p = Pane $script:new $file $name; Check "$file $name hidden" (-not $p.Visible -and $p.ScaleX -eq 0 -and $p.ScaleY -eq 0) "visible=$($p.Visible) scale=$($p.ScaleX),$($p.ScaleY)"
}
function Material($label, $file, $pane, $black, $white) {
  $p = Pane $script:new $file $pane; Check $label ($p.MatFore -eq $black -and $p.MatBack -eq $white) "black=$($p.MatFore) white=$($p.MatBack)"
}
function PaletteOff($file, $pane) { Check "$file $pane palette off" ((Usd $file $pane) -match 'C_W=\[0, 0, 0, 0\]') '' }
# every material named $name in a layout (scripts/material_dump.py): part instances that override a child with their own
# pane copy draw it with one of these parent-layout copies, which Pane / Material can't see
function Check-MaterialCopies($file, $name, $blackRole, $whiteRole) {
  $lines = @(& $py -I (Join-Path $root 'scripts/material_dump.py') $script:szs "blyt/$file.bflyt" | Where-Object { $_ -match "^\s+${name}:" })
  $want = "black=$(RoleRgba $blackRole) white=$(RoleRgba $whiteRole)"
  $bad = @($lines | Where-Object { $_ -notmatch [regex]::Escape($want) })
  Check "$file $name, all $($lines.Count) copies $(RoleRgba $whiteRole)" ($lines.Count -ge 1 -and $bad.Count -eq 0) (($lines | ForEach-Object { $_.Trim() }) -join ' | ')
}
# light only, HOME and Lock: the status bar battery as asked (user 2026-11-15): black outline and body, white charge
# level (its charging / low states keep their slots), black digits. The digits are HudBatteryNum's own three copies of
# P_GTNum_00 (its part instances draw those instead of GTNumL's), so the palette lock's GTNumL patch doesn't reach them.
function Check-LightBattery {
  Check-MaterialCopies 'HudBatteryNum' 'P_GTNum_00' 'glyph-clear' 'glyph'
  Material "battery level $(RoleRgba 'battery-level')" 'BatteryConsole' 'P_GaugeNml' (RoleRgba 'battery-level-clear') (RoleRgba 'battery-level')
  $u = Usd 'BatteryConsole' 'P_GaugeNml'; Check 'battery level palette off at rest, charge / low states kept' ($u -match 'C_W=\[0, 2, 4, 0\]') $u.Trim()
  Material "battery body $(RoleRgba 'glyph')" 'BatteryConsole' 'P_BatBase' (RoleRgba 'glyph-clear') (RoleRgba 'glyph'); PaletteOff 'BatteryConsole' 'P_BatBase'
  $p = Pane $script:new 'BatteryConsole' 'P_Ico00'; Check "battery outline $(RoleRgba 'glyph') (palette lock)" ($p.MatBack -eq (RoleRgba 'glyph')) "white=$($p.MatBack)"
  $p = Pane $script:new 'GTNumL' 'P_GTNum_00'; Check "clock digits $(RoleRgba 'glyph') (palette lock)" ($p.MatBack -eq (RoleRgba 'glyph')) "white=$($p.MatBack)"
}

# focus ring: each .szs has its own Cursor3, patched like Home's (the accent, no glow, palette/border/shadow off)
function Check-Cursor {
  $p = Pane $script:new 'Cursor3' 'P_Grow'; Check 'cursor glow hidden' (-not $p.Visible) "visible=$($p.Visible)"
  Material "cursor colour $(RoleRgba 'accent')" 'Cursor3' 'P_Main' (RoleRgba 'accent-clear') (RoleRgba 'accent')
  $u = Usd 'Cursor3' 'P_Main'
  Check 'cursor palette off' ($u -match 'C_W=\[0, 0, 0, 0\]' -and $u -match 'C_B=\[0, 0, 0, 0\]') ''
  Check 'cursor border off'  ($u -match 'S_BorderColorSelect0=\[0\]' -and $u -match 'S_BorderColor0=\[0\.0, 0\.0, 0\.0, 0\.0\]') ''
  Check 'cursor shadow off'  ($u -match 'S_DropShadowColorSelect=\[0\]' -and $u -match 'S_DropShadowColor=\[0\.0, 0\.0, 0\.0, 0\.0\]') ''
}

# background fades held at alpha 255 (anims.json): the wallpaper stays solid when the screen opens/closes
function Check-FrozenAlpha($anims) {
  foreach ($an in $anims) {
    $f = "anim/$an.bflan"; $s = @(& $py -I $dump $script:stockSzs $f); $n = @(& $py -I $dump $script:szs $f)
    $track = @($n | Where-Object { $_ -match '^\s+pane N_Root\s+FLVC \[0\] alpha\s' })
    $vals = @($track -split '\s+' | Where-Object { $_ -match '^-?[\d.]+:' } | ForEach-Object { ($_ -split ':')[1] })
    Check "$an background held at alpha 255" ($track.Count -eq 1 -and $vals.Count -ge 1 -and @($vals | Where-Object { $_ -ne '255' }).Count -eq 0) "keys=$($vals -join ',')"
    $rest = @(Compare-Object @($s | Where-Object { $_ -notmatch 'pane N_Root\s+FLVC \[0\] alpha' }) @($n | Where-Object { $_ -notmatch 'pane N_Root\s+FLVC \[0\] alpha' }))
    Check "$an otherwise stock" ($s.Count -ge 2 -and $rest.Count -eq 0) (($rest | ForEach-Object { "$($_.SideIndicator)$($_.InputObject.Trim())" }) -join ' | ')
  }
}

# sidebar list (BtnNav_Root rows in N_* holders the menu stacks by height): N_Top $top tall, every holder
# $pitch tall (except names in $zero, 0 tall), rows evenly $pitch apart at x $dx, centred in their slot,
# the first row's centre $top + $pitch/2 below N_Top's top; same panes as stock
function Check-Sidebar($layout, $pitch, $dx, $rowCount, $top, $zero = @()) {
  $a = [PaneDump.Dumper]::Flatten($script:old["blyt/$layout.bflyt"], $script:old, 0); $b = [PaneDump.Dumper]::Flatten($script:new["blyt/$layout.bflyt"], $script:new, 0)
  Check "$layout same panes" ($a.Count -eq $b.Count -and (@(Compare-Object ($a | ForEach-Object Name) ($b | ForEach-Object Name)).Count -eq 0)) "$($b.Count) panes"
  $t = $b | Where-Object { $_.Name -eq 'N_Top' }; Check "$layout top padding $top" ($t.Height -eq $top) "N_Top height=$($t.Height)"
  $slots = @($b | Where-Object { $_.Name -match '^N_' -and $_.Name -notin 'N_Root','N_Top','N_Btm' })
  $bad = @($slots | Where-Object { ($_.Name -in $zero -and $_.Height -ne 0) -or ($_.Name -notin $zero -and $_.Height -ne $pitch) } | ForEach-Object { "$($_.Name)=$($_.Height)" })
  Check "$layout row slots $pitch px" ($bad.Count -eq 0) "$($slots.Count) slots; off: $($bad -join ',')"
  $rows = @($b | Where-Object { $_.Type -eq 'prt1' -and $_.Part -eq 'BtnNav_Root' } | Sort-Object { -$_.CenterY })
  $gaps = @(for ($k = 1; $k -lt $rows.Count; $k++) { [math]::Round($rows[$k - 1].CenterY - $rows[$k].CenterY, 2) })
  Check "$layout rows evenly $pitch apart" ($rows.Count -eq $rowCount -and @($gaps | Where-Object { $_ -ne $pitch }).Count -eq 0) "$($rows.Count) rows; gaps: $(($gaps | Sort-Object -Unique) -join ',')"
  # On the console a row's offset counts from its holder's top (round 5: N_Top 120, rows at -28 -> first row
  # centre y 148), so the first row sits $top + $pitch/2 below the list top. PaneDump counts it from the
  # holder's centre (half a slot lower), so only the offsets are checked here, not PaneDump's centres.
  $off = @($rows | Where-Object { $_.PosX -ne $dx -or $_.PosY -ne -($pitch / 2) } | ForEach-Object Name)
  Check "$layout rows at x $dx, centred in slots" ($off.Count -eq 0) "off: $($off -join ',')"
}

# selected sidebar row ($layout, e.g. BtnNav_Root): the fill is P_BtnBase (texture coordinates 0-1, so its
# corner radius draws), accent-fill (#0974E0 / #0070EB), $w x $h, centre $cx right of the row centre (N_Root), radius
# $radius; P_Active (coordinates 0-2: a radius folds) and P_BtnDecideKey (the focus plate's new target) hidden.
# $ring: $true if the sidebar focus ring stays, else N_BtnFocusKey scale 0. $textRole: the row text's role.
# nav-label rows: font colours white, the label in T_00's material (white point, nav-label-material); in dark the
# palette is off. In light the rows are stock's structure: a white material on the palette, C_W [9, 20, 0, 0], so
# under Basic Light the system's text grey and white (slot 20) on the selected fill. The palette tints the material
# rather than replacing it: rounds 1 and 2 (black material) drew black in both states (console, 2026-11-15).
# Other roles: font colours.
function Check-NavRow($layout, $w, $h, $cx, $radius, $ring = $false, $textRole = 'nav-label') {
  # ($rowRoot, not $root: Usd and the other helpers read the script-level $root)
  $f = Pane $script:new $layout 'P_BtnBase'; $rowRoot = Pane $script:new $layout 'N_Root'
  Material "selected fill $(RoleRgba 'accent-fill')" $layout 'P_BtnBase' (RoleRgba 'accent-fill-clear') (RoleRgba 'accent-fill')
  Check "selected fill ${w}x$h" ([math]::Abs($f.Width - $w) -lt 0.01 -and [math]::Abs($f.Height - $h) -lt 0.01 -and $f.AccScaleX -eq 1 -and [math]::Abs($f.CenterX - $rowRoot.CenterX - $cx) -lt 0.5 -and [math]::Abs($f.CenterY - $rowRoot.CenterY) -lt 0.5) "size=$($f.Width)x$($f.Height) centre=$($f.CenterX),$($f.CenterY) row=$($rowRoot.CenterX),$($rowRoot.CenterY)"
  $u = Usd $layout 'P_BtnBase'
  Check "selected fill palette off, radius $radius" ($u -match 'C_W=\[0, 0, 0, 0\]' -and $u -match "S_RoundRadius=\[$radius\.0\]") $u.Trim()
  Hidden $layout 'P_Active'
  $p = Pane $script:new $layout 'P_BtnDecideKey'; Check "$layout P_BtnDecideKey hidden" (-not $p.Visible) "visible=$($p.Visible)"
  $t = Pane $script:new $layout 'T_00'
  if ($textRole -eq 'nav-label') {
    $want = RoleRgba 'nav-label-material'
    Check "row text $want (material), font colours white" ($t.FontTop -eq '#FFFFFFFF' -and $t.FontBottom -eq '#FFFFFFFF' -and $t.MatBack -eq $want) "$($t.FontTop) $($t.FontBottom) $($t.MatBack)"
    if ($light) { Check "$layout T_00 on the palette: text grey, slot 20 selected (white on the fill)" ((Usd $layout 'T_00') -match 'C_W=\[9, 20, 0, 0\]') "$(Usd $layout 'T_00')".Trim() }
    else { PaletteOff $layout 'T_00' }
  } else {
    $want = RoleRgba $textRole
    Check "row text $want" ($t.FontTop -eq $want -and $t.FontBottom -eq $want -and $t.MatBack -eq '#FFFFFFFF') "$($t.FontTop) $($t.FontBottom) $($t.MatBack)"
    PaletteOff $layout 'T_00'
  }
  $p = Pane $script:new $layout 'N_BtnFocusKey'
  if ($ring) { Check 'sidebar ring kept' ($p.ScaleX -eq 1 -and $p.ScaleY -eq 1) "scale=$($p.ScaleX),$($p.ScaleY)" }
  else { Check 'sidebar ring hidden (scale 0)' ($p.ScaleX -eq 0 -and $p.ScaleY -eq 0) "scale=$($p.ScaleX),$($p.ScaleY)" }
}

# the row animations behind Check-NavRow: <layout>_Active/_Inactive drive P_BtnBase (was P_Active) through the
# added group G_ActiveFill (the stock G_Active panes + P_BtnBase); _FocusKey/_UnFocusKey drive P_BtnDecideKey
# (was P_BtnBase); every other track and animation as stock
function Check-ActiveFill($layout) {
  $g = Join-Path $root 'scripts/anim_groups.py'
  $s = @(& $py -I $g $script:stockSzs $layout); $n = @(& $py -I $g $script:szs $layout)
  $stockActive = (($s | Where-Object { $_ -match '^group G_Active: ' }) -replace '^group G_Active: ', '') -split ','
  $fill = (($n | Where-Object { $_ -match '^group G_ActiveFill: ' }) -replace '^group G_ActiveFill: ', '') -split ','
  Check "$layout group G_ActiveFill" (@(Compare-Object $fill ($stockActive + 'P_BtnBase')).Count -eq 0) ($fill -join ',')
  $want = @{}
  foreach ($line in $s) {
    if ($line -notmatch '^anim (\S+) groups=(\S*) entries=(\S*)$') { continue }
    $name, $grp, $ent = $Matches[1], $Matches[2], $Matches[3]
    if ($name -match '_(Active|Inactive)$') { $grp = 'G_ActiveFill'; $ent = $ent -replace '(^|,)P_Active:0', '$1P_BtnBase:0' }
    if ($name -match '_(FocusKey|UnFocusKey)$') { $ent = $ent -replace '(^|,)P_BtnBase:0', '$1P_BtnDecideKey:0' }
    $want[$name] = "groups=$grp entries=$ent"
  }
  $got = @{}; foreach ($line in $n) { if ($line -match '^anim (\S+) (groups=.*)$') { $got[$Matches[1]] = $Matches[2] } }
  $bad = @($want.Keys | Where-Object { $got[$_] -ne $want[$_] } | ForEach-Object { "$_ : $($got[$_])" })
  Check "$layout anims retargeted, rest stock" ($want.Count -ge 8 -and $got.Count -eq $want.Count -and $bad.Count -eq 0) ("$($want.Count) anims " + ($bad -join ' | '))
  $k = @(& $py -I $dump $script:szs "anim/${layout}_Active.bflan" | Where-Object { $_ -match '^\s+pane P_BtnBase\s+FLVC \[0\] alpha\s' })
  Check "$layout Active shows the fill (alpha to 255)" ($k.Count -eq 1 -and $k[0] -match '1:255\s*$') "$($k -join '')".Trim()
}

# sidebar row boxes (user, 2026-11-09: D-pad skipped every other row, taps showed the old square box): the
# stock rows are 70 tall, so with rows 44 apart their hit areas overlapped and "down" jumped to the first row
# fully below. B_Hit, the touch plate, the decide plate and the ring anchor take the fill's $w x $h at +$cx,
# as do the row parts in $list; the touch plate is the fill's blue with its radius (its anim fades it in).
# $rowW x $rowH: the row parts' own size when it differs (a part instance's magnify scales its panes' sizes, so
# the part layout carries the drawn size divided by it: Option.szs OptNav)
function Check-RowBoxes($layout, $list, $w, $h, $cx, $minRows = 7, $rowW = $null, $rowH = $null) {
  if ($null -eq $rowW) { $rowW = $w; $rowH = $h }
  $rowRoot = Pane $script:new $layout 'N_Root'
  foreach ($n in 'B_Hit','P_BtnTouch','P_BtnDecideKey','N_BtnFocusKey') {
    $p = Pane $script:new $layout $n
    Check "$layout $n ${w}x$h at +$cx" ([math]::Abs($p.Width - $w) -lt 0.01 -and [math]::Abs($p.Height - $h) -lt 0.01 -and $p.PosX -eq $cx -and $p.PosY -eq 0) "size=$($p.Width)x$($p.Height) pos=$($p.PosX),$($p.PosY)"
  }
  Material "touch plate $(RoleRgba 'accent-fill')" $layout 'P_BtnTouch' (RoleRgba 'accent-fill-clear') (RoleRgba 'accent-fill')
  $u = Usd $layout 'P_BtnTouch'; Check 'touch plate palette off, radius 14' ($u -match 'C_W=\[0, 0, 0, 0\]' -and $u -match 'S_RoundRadius=\[14\.0\]') $u.Trim()
  $rows = @([PaneDump.Dumper]::Flatten($script:new["blyt/$list.bflyt"], $script:new, 0) | Where-Object { $_.Type -eq 'prt1' -and $_.Part -eq $layout })
  $off = @($rows | Where-Object { [math]::Abs($_.Width - $rowW) -ge 0.01 -or [math]::Abs($_.Height - $rowH) -ge 0.01 } | ForEach-Object { "$($_.Name)=$($_.Width)x$($_.Height)" })
  Check "$list row parts ${rowW}x$rowH" ($rows.Count -ge $minRows -and $off.Count -eq 0) "$($rows.Count) rows; off: $($off -join ',')"
}

# one animation track frozen at $value (anims.json "Tracks"); the rest of that animation stock
function Check-FrozenTrack($anim, $pane, $tag, $target, $value) {
  $f = "anim/$anim.bflan"; $s = @(& $py -I $dump $script:stockSzs $f); $n = @(& $py -I $dump $script:szs $f)
  $re = "^\s+pane $pane\s+$tag \[0\] $target\s"
  $track = @($n | Where-Object { $_ -match $re })
  $vals = @($track -split '\s+' | Where-Object { $_ -match '^-?[\d.]+:' } | ForEach-Object { ($_ -split ':')[1] })
  Check "$anim $pane $tag[$target] held at $value" ($track.Count -eq 1 -and $vals.Count -ge 1 -and @($vals | Where-Object { $_ -ne "$value" }).Count -eq 0) "keys=$($vals -join ',')"
  $rest = @(Compare-Object @($s | Where-Object { $_ -notmatch $re }) @($n | Where-Object { $_ -notmatch $re }))
  Check "$anim otherwise stock" ($s.Count -gt 2 -and $rest.Count -eq 0) (($rest | ForEach-Object { "$($_.SideIndicator)$($_.InputObject.Trim())" }) -join ' | ')
}

# several tracks of one animation frozen (anims.json "Tracks"): $tracks = @(@(pane, tag, target as bflan_dump prints
# it, value), ...); the rest of that animation stock
function Check-FrozenTracks($anim, $tracks) {
  $f = "anim/$anim.bflan"; $s = @(& $py -I $dump $script:stockSzs $f); $n = @(& $py -I $dump $script:szs $f)
  $res = @()
  foreach ($t in $tracks) {
    $re = "^\s+pane $($t[0])\s+$($t[1]) \[0\] $($t[2])\s"; $res += $re
    $track = @($n | Where-Object { $_ -match $re })
    $vals = @($track -split '\s+' | Where-Object { $_ -match '^-?[\d.]+:' } | ForEach-Object { ($_ -split ':')[1] })
    Check "$anim $($t[0]) $($t[1])[$($t[2])] held at $($t[3])" ($track.Count -eq 1 -and $vals.Count -ge 1 -and @($vals | Where-Object { $_ -ne "$($t[3])" }).Count -eq 0) "keys=$($vals -join ',')"
  }
  $other = { param($l) @($res | Where-Object { $l -match $_ }).Count -eq 0 }
  $rest = @(Compare-Object @($s | Where-Object { & $other $_ }) @($n | Where-Object { & $other $_ }))
  Check "$anim otherwise stock" ($s.Count -ge 2 -and $rest.Count -eq 0) (($rest | ForEach-Object { "$($_.SideIndicator)$($_.InputObject.Trim())" }) -join ' | ')
}

# pane transform: position (x, y), scale, optional size
function Check-Transform($label, $file, $pane, $x, $y, $sx, $sy, $w = $null, $h = $null) {
  $p = Pane $script:new $file $pane
  $ok = ($p.PosX -eq $x -and $p.PosY -eq $y -and [math]::Abs($p.ScaleX - $sx) -lt 1e-4 -and [math]::Abs($p.ScaleY - $sy) -lt 1e-4)
  if ($null -ne $w) { $ok = $ok -and $p.Width -eq $w -and $p.Height -eq $h }
  Check $label $ok "pos=$($p.PosX),$($p.PosY) scale=$($p.ScaleX),$($p.ScaleY) size=$($p.Width)x$($p.Height)"
}

function Check-BgPaneAdded {
  $sa = [PaneDump.Dumper]::Flatten($script:old['blyt/BgNml.bflyt'], $script:old, 0); $sb = [PaneDump.Dumper]::Flatten($script:new['blyt/BgNml.bflyt'], $script:new, 0)
  $added = $sb | Where-Object { -not ($sa.Name -contains $_.Name) } | ForEach-Object { $_.Name }
  Check 'background pane added' ($added.Count -ge 1) ($added -join ',')
}

# tap highlights (touch_patch.py, merged at build time): every touch plate in the archive #0974E0 with the
# palette off and rounded; footer-hint plates a 50 px capsule. $src: the part's layout JSON under src/themes
function Check-TouchPlates($src, $patched = $script:szs, $stock = $script:stockSzs) {
  $out = @(& $py -I (Join-Path $root 'scripts/touch_patch.py') check $patched $stock (Join-Path $root $src))
  $out | ForEach-Object { Write-Host $_ }
  $bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
  if ($bad) { $script:fail += $bad } elseif ($LASTEXITCODE -ne 0) { Check 'tap plates' $false "touch_patch.py exited $LASTEXITCODE" }
}

# notes added to stock pages (layout_note.py, put in by build_theme.py): read back from the built archive
function Check-Notes($src) {
  $out = @(& $py -I (Join-Path $root 'scripts/layout_note.py') check $script:szs $script:stockSzs (Join-Path $root $src))
  $out | ForEach-Object { Write-Host $_ }
  $bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
  if ($bad) { $script:fail += $bad } elseif ($LASTEXITCODE -ne 0 -or -not $out) { Check 'notes' $false "layout_note.py exited $LASTEXITCODE" }
}

# accent recolour (accent_patch.py, merged at build time for build_theme.py's ACCENT_PARTS): every pane that took the
# system accent (palette 18) or the colour drawn on it (20) is off the palette, in #0A84FF, #54A9FF (text) or white
function Check-Accent($src, $patched = $script:szs, $stock = $script:stockSzs) {
  $out = @(& $py -I (Join-Path $root 'scripts/accent_patch.py') check $patched $stock (Join-Path $root $src))
  $out | ForEach-Object { Write-Host $_ }
  $bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
  if ($bad) { $script:fail += $bad } elseif ($LASTEXITCODE -ne 0) { Check 'accent' $false "accent_patch.py exited $LASTEXITCODE" }
}

# palette lock (palette_lock.py, merged at build time after the tap plates and accent): every pane still on a system
# palette slot with a known role is on the theme's colour, so the Basic White / Black toggle leaves the theme alone
function Check-Lock($src, $patched = $script:szs, $stock = $script:stockSzs) {
  $out = @(& $py -I (Join-Path $root 'scripts/palette_lock.py') check $patched $stock (Join-Path $root $src))
  $out | ForEach-Object { Write-Host $_ }
  $bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
  if ($bad) { $script:fail += $bad } elseif ($LASTEXITCODE -ne 0) { Check 'palette lock' $false "palette_lock.py exited $LASTEXITCODE" }
  Check-CopyLock $src $patched $stock
}
# light only (copy_lock.py, merged after the palette lock): part instances that draw their own copy of a child pane
# take the colour the part draws, through the parent layout's material of that name (dark: nothing to check)
function Check-CopyLock($src, $patched = $script:szs, $stock = $script:stockSzs) {
  $out = @(& $py -I (Join-Path $root 'scripts/copy_lock.py') check $patched $stock (Join-Path $root $src))
  $out | ForEach-Object { Write-Host $_ }
  $bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
  if ($bad) { $script:fail += $bad } elseif ($LASTEXITCODE -ne 0) { Check 'copy lock' $false "copy_lock.py exited $LASTEXITCODE" }
}

# screen-change backdrop in an applet's own common.szs (2026-11-11): the SystemAppletFader backdrop P_Base and the
# background BgNml P_Bg_00 (the fader's L_Bg part) draw the wallpaper: White1x1_180^r replaced by it ($spec, a
# textures.json), both palette off (stock slot 5, the system theme's grey), material white, BgNml's texture renamed to it
function Check-Backdrop($spec) {
  foreach ($i in @(@('SystemAppletFader', 'P_Base'), @('BgNml', 'P_Bg_00'))) {
    $u = Usd $i[0] $i[1]; $p = Pane $script:new $i[0] $i[1]
    Check "$($i[0]) $($i[1]) palette off, white (draws the wallpaper)" ($u -match 'C_W=\[0, 0, 0, 0\]' -and $u -match 'C_B=\[0, 0, 0, 0\]' -and $p.MatBack -eq '#FFFFFFFF') "$($u.Trim()) white=$($p.MatBack)"
  }
  $tx = $script:new['blyt/BgNml.bflyt'].Textures -join ','; Check 'BgNml samples White1x1_180^r (the wallpaper)' ($tx -eq 'White1x1_180^r') $tx
  # the whole wallpaper, once: clamped (wrap 4), texture scale 1 (BgNml's stock material repeats its 1x1 white at
  # scale 0.1, which would draw a 10x zoomed corner of the wallpaper); P_Base's material already samples it so
  foreach ($i in @(@('SystemAppletFader', 'P_Base'), @('BgNml', 'P_Bg_00'))) {
    $m = (@(& $py -I (Join-Path $root 'scripts/mat_dump.py') $script:szs "blyt/$($i[0]).bflyt" $i[1]) -join ' ').Trim()
    Check "$($i[0]) $($i[1]) samples the whole wallpaper (clamped, scale 1)" ($m -match [regex]::Escape("['White1x1_180^r(wrap 4,4)']") -and $m -match [regex]::Escape('srt [(0.0, 0.0, 0.0, 1.0, 1.0)]')) ($m -replace '^.*textures', 'textures')
  }
  # that background never fades to the app's clear colour (common.anims.json)
  Check-FrozenAlpha @('BgNml_In', 'BgNml_Out')
  Check-FrozenTrack 'BgNml_Color' 'P_Bg_00' 'FLVC' 'alpha' 255
  # flash test 3: the fader's exit cover (SystemAppletFader_In, full-screen P_Capture fading in as the app closes)
  # held at alpha 0; the opening reveal (SystemAppletFader_Out) stock
  Check-FrozenTrack 'SystemAppletFader_In' 'N_Root' 'FLVC' 'alpha' 0
  $out = @(& $py -I (Join-Path $root 'scripts/check_masks.py') $script:szs (Join-Path $root $spec))
  $out | ForEach-Object { Write-Host $_ }
  $bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
  if ($bad) { $script:fail += $bad } elseif ($LASTEXITCODE -ne 0) { Check 'backdrop texture' $false "check_masks.py exited $LASTEXITCODE" }
}

function Finish { if ($script:fail) { Write-Host "$($script:fail) check(s) failed"; exit 1 } else { Write-Host 'all checks passed' } }
