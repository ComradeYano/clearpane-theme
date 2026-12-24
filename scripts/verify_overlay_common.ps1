# Shared helpers for the overlay applet's verify scripts (verify_quicksettings.ps1, verify_powermenu.ps1): the
# overlay (010000000000100C) archives are patched outside the theme (build_applets.py), stock files in
# build/applets/<tid>/romfs/lyt/, patched ones in build/out/applets/<tid>/ (build/light/out/... for STYLE=light).
# Dot-source this file; scripts for other apps set $tid after it.
. (Join-Path $PSScriptRoot 'verify_common.ps1')
$tid = '010000000000100C'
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
function SizeIs($file, $pane, $w, $h) {
  $p = Pane $script:new $file $pane; Check "$file $pane ${w}x$h" ([math]::Abs($p.Width - $w) -lt 0.01 -and [math]::Abs($p.Height - $h) -lt 0.01) "size=$($p.Width)x$($p.Height)"
}
function TextColour($file, $pane, $want, $mat = '#FFFFFFFF') {
  $p = Pane $script:new $file $pane
  Check "$file $pane text $want" ($p.FontTop -eq $want -and $p.FontBottom -eq $want -and $p.MatBack -eq $mat) "$($p.FontTop) $($p.FontBottom) material $($p.MatBack)"
}
function DrawOrder($file, $names) {
  $all = @([PaneDump.Dumper]::Flatten($script:new["blyt/$file.bflyt"], $script:new, 0) | ForEach-Object { $_.Name })
  $idx = @($names | ForEach-Object { [array]::IndexOf($all, $_) })
  $ok = @($idx | Where-Object { $_ -lt 0 }).Count -eq 0
  for ($k = 1; $k -lt $idx.Count; $k++) { $ok = $ok -and $idx[$k - 1] -lt $idx[$k] }
  Check "$file draws $($names -join ' < ')" $ok "order $($idx -join ',')"
}
# every key of one track: $kind 'pane' or 'mat', $values one value (all keys) or a list (one per key)
function KeysAre($anim, $kind, $pane, $tag, $target, $values) {
  $f = "anim/$anim.bflan"; $n = @(& $py -I $dump $script:szs $f)
  $track = @($n | Where-Object { $_ -match "^\s+$kind\s+$pane\s+$tag \[\d\] $target\s" })
  $vals = @($track -split '\s+' | Where-Object { $_ -match '^-?[\d.]+:' } | ForEach-Object { [double]($_ -split ':')[1] })
  $want = @($values)
  if ($want.Count -eq 1) { $want = @(1..[math]::Max(1, $vals.Count) | ForEach-Object { $values }) }
  $ok = $track.Count -eq 1 -and $vals.Count -eq $want.Count
  for ($k = 0; $ok -and $k -lt $vals.Count; $k++) { $ok = [math]::Abs($vals[$k] - [double]$want[$k]) -lt 1e-3 }
  Check "$anim $pane $tag[$target] = $($want -join ',')" $ok "keys=$($vals -join ',')"
}
# a retargeted animation: the patched track list equals stock with panes renamed and the edited tracks' keys
# replaced ($held: 'pane tag target' -> value, or a list with one value per key) -- frames and every other key as stock
function Retargeted($anim, $rename, $held = @{}) {
  $f = "anim/$anim.bflan"; $s = @(& $py -I $dump $script:stockSzs $f | Where-Object { $_ -match '^\s+(pane|mat)\s' }); $n = @(& $py -I $dump $script:szs $f | Where-Object { $_ -match '^\s+(pane|mat)\s' })
  $bad = @()
  for ($k = 0; $k -lt [math]::Max($s.Count, $n.Count); $k++) {
    $a = "$($s[$k])".Trim() -split '\s+'; $b = "$($n[$k])".Trim() -split '\s+'
    if ($a.Count -lt 5 -or $b.Count -lt 5) { $bad += "track $k missing"; continue }
    $name = $a[1]; if ($rename.ContainsKey($name)) { $name = $rename[$name] }
    $key = "$name $($a[2]) $($a[4])"
    if ($b[1] -ne $name -or $b[2] -ne $a[2] -or $b[4] -ne $a[4]) { $bad += "track $k is $($b[1]) $($b[2]) $($b[4]), want $key"; continue }
    $ka = @($a[5..($a.Count - 1)]); $kb = @($b[5..($b.Count - 1)])
    if ($ka.Count -ne $kb.Count) { $bad += "$key key count"; continue }
    for ($j = 0; $j -lt $ka.Count; $j++) {
      $fa, $va = $ka[$j] -split ':'; $fb, $vb = $kb[$j] -split ':'
      $want = $va
      if ($held.ContainsKey($key)) { $h = @($held[$key]); $want = if ($h.Count -gt 1) { $h[$j] } else { $h[0] } }
      if ($fa -ne $fb -or [math]::Abs([double]$vb - [double]$want) -gt 1e-3) { $bad += "$key key $j $($kb[$j]) (want ${fa}:$want)" }
    }
  }
  Check "$anim retargeted ($(($rename.GetEnumerator() | ForEach-Object { "$($_.Key)->$($_.Value)" }) -join ', '))" ($s.Count -ge 1 -and $s.Count -eq $n.Count -and $bad.Count -eq 0) ($bad -join ' | ')
}
function GroupsAre($layout, $want) {
  $n = @(& $py -I (Join-Path $root 'scripts/anim_groups.py') $script:szs $layout | Where-Object { $_ -match '^anim ' })
  $got = @{}; foreach ($line in $n) { if ($line -match '^anim (\S+) (groups=.*)$') { $got[$Matches[1]] = $Matches[2] } }
  $bad = @($want.Keys | Where-Object { $got[$_] -ne $want[$_] } | ForEach-Object { "$_ : $($got[$_])" })
  Check "$layout animation groups and entries" ($bad.Count -eq 0 -and $got.Count -ge $want.Count) ($bad -join ' | ')
}
function OnlyChanged($expect) {
  $got = @(& $py -I (Join-Path $root 'scripts/sarc_changed.py') $script:stockSzs $script:szs)
  $extra = @($got | Where-Object { $_ -notin $expect }); $miss = @($expect | Where-Object { $_ -notin $got })
  Check "$(Split-Path $script:szs -Leaf): only the patched files changed" ($LASTEXITCODE -eq 0 -and $extra.Count -eq 0 -and $miss.Count -eq 0) "$($got.Count) changed; unexpected: $($extra -join ','); unchanged: $($miss -join ',')"
}
# prt_patch.py check (in-place edits) for a parts spec under src/themes; at least $min lines expected
function PartsCheck($spec, $min) {
  $out = @(& $py -I (Join-Path $root 'scripts/prt_patch.py') check $script:szs $script:stockSzs (Join-Path $root $spec))
  $out | ForEach-Object { Write-Host $_ }
  $bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
  if ($bad) { $script:fail += $bad } elseif ($LASTEXITCODE -ne 0 -or $out.Count -lt $min) { Check "in-place edits ($spec)" $false "prt_patch.py exited $LASTEXITCODE, $($out.Count) lines" }
}
# mask textures (masks.py + NxThemeTool texrep) decoded from the patched archive and compared with the spec
function MasksCheck($spec, $min) {
  $out = @(& $py -I (Join-Path $root 'scripts/check_masks.py') $script:szs (Join-Path $root $spec))
  $out | ForEach-Object { Write-Host $_ }
  $bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
  if ($bad) { $script:fail += $bad } elseif ($LASTEXITCODE -ne 0 -or $out.Count -lt $min) { Check "mask textures ($spec)" $false "check_masks.py exited $LASTEXITCODE, $($out.Count) lines" }
}
# no text or icon draws a dark colour additively (blend_check.py): add(srcA, 1) can only lighten, so the overlay's stock
# text blend showed light's black texts as light edges (pop-ups, console 2026-11-22; fixed by parts.json MaterialBlend)
function NoDarkAdditive {
  $out = @(& $py -I (Join-Path $root 'scripts/blend_check.py') $script:szs)
  $out | ForEach-Object { Write-Host $_ }
  $bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
  if ($bad) { $script:fail += $bad } elseif ($LASTEXITCODE -ne 0 -or $out.Count -lt 1) { Check 'no dark colour drawn additively' $false "blend_check.py exited $LASTEXITCODE" }
}
$off = 'C_W=\[0, 0, 0, 0\]'
$blue = @((RoleRgba 'accent-clear'), (RoleRgba 'accent'))   # the accent for STYLE (dark #0A84FF)
# light: an overlay text or icon on the light panels: the material's black point (the glyph outline) invisible white, the
# white point the role given (label, glyph, secondary)
function OvlMat($file, $pane, $role) { Material "$file $pane $(RoleRgba $role), outline $(RoleRgba 'overlay-text-outline')" $file $pane (RoleRgba 'overlay-text-outline') (RoleRgba $role) }
