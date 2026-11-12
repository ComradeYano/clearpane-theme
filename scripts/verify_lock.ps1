# Reads the patched Entrance.szs back and checks every change in src/themes/lock/layout.json
# landed, and that EntMain is otherwise unchanged. Exits 1 on any failure.
# Usage: powershell -File scripts/verify_lock.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Add-Type -Path (Join-Path $root 'src/panedump/PaneDump.cs')
$szs = Join-Path $root 'build/out/apply/0100000000001000/Entrance.szs'
$new = [PaneDump.Dumper]::LoadSzs($szs, [ref]$null)
$old = [PaneDump.Dumper]::LoadSzs((Join-Path $root 'build/sysdata/0100000000001000/Entrance.szs'), [ref]$null)
$fail = 0
function Pane($layouts, $file, $name) {
  $p = [PaneDump.Dumper]::Flatten($layouts["blyt/$file.bflyt"], $layouts, 0) | Where-Object { $_.Name -eq $name }
  if (-not $p) { throw "$file/$name not found" }; $p
}
function Check($label, $ok, $detail) {
  if ($ok) { Write-Host ("  ok    {0}  {1}" -f $label, $detail) } else { Write-Host ("  FAIL  {0}  {1}" -f $label, $detail); $script:fail++ }
}

$p = Pane $new 'EntMain' 'N_News';   Check 'news cards hidden' (-not $p.Visible) "visible=$($p.Visible)"
# Featured News: the menu turns its visibility back on in code, so it's also scaled to 0
$p = Pane $new 'EntMain' 'L_BtnNtf'; Check 'Featured News hidden + scale 0' (-not $p.Visible -and $p.ScaleX -eq 0 -and $p.ScaleY -eq 0) "visible=$($p.Visible) scale=$($p.ScaleX),$($p.ScaleY)"
# HOME resume button, its lock copy and Start: N_CntR is held at x 180 (anims below), so the children move -180
$p = Pane $new 'EntMain' 'N_CntRMain';              Check 'HOME button centred' ($p.PosX -eq -180 -and $p.PosY -eq 0) "pos=$($p.PosX),$($p.PosY)"
$p = Pane $new 'EntMain' 'N_AlarmCtrlSystemApplet'; Check 'HOME lock copy centred' ($p.PosX -eq -180 -and $p.PosY -eq 0) "pos=$($p.PosX),$($p.PosY)"
$p = Pane $new 'EntMain' 'N_AlarmCtrlResume';       Check 'Start centred' ($p.PosX -eq -180 -and $p.PosY -eq -300) "pos=$($p.PosX),$($p.PosY)"
$p = Pane $new 'Cursor3' 'P_Grow';   Check 'cursor glow hidden' (-not $p.Visible) "visible=$($p.Visible)"
$p = Pane $new 'Cursor3' 'P_Main';   Check 'cursor colour #0A84FF' ($p.MatBack -eq '#0A84FFFF' -and $p.MatFore -eq '#0A84FF00') "black=$($p.MatFore) white=$($p.MatBack)"
# Big clock dropped (2026-11-08): the status-bar clock must be stock again
$p = Pane $new 'Hud' 'L_Time';       Check 'clock stock size and place' ($p.ScaleX -eq 1 -and $p.ScaleY -eq 1 -and $p.PosX -eq 0 -and $p.PosY -eq 0) "scale=$($p.ScaleX),$($p.ScaleY) pos=$($p.PosX),$($p.PosY)"
foreach ($n in 'P_A','P_M','P_P') { $p = Pane $new 'HudTime' $n; Check "AM/PM $n stock" ($p.VertexColors[0] -eq '#FFFFFFFF') ($p.VertexColors -join ' ') }

$py = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
$usd = & $py -I (Join-Path $root 'scripts/usd_dump.py') $szs 'blyt/Cursor3.bflyt' | Out-String
$main = ($usd -split "`n" | Where-Object { $_ -match '^\s+P_Main:' }) -join ''
Check 'cursor palette off'  ($main -match 'C_W=\[0, 0, 0, 0\]' -and $main -match 'C_B=\[0, 0, 0, 0\]') ''
Check 'cursor border off'   ($main -match 'S_BorderColorSelect0=\[0\]') ''
Check 'cursor shadow off'   ($main -match 'S_DropShadowColorSelect=\[0\]') ''

# Unlock animations: N_CntR held at 180 (src/themes/lock/anims.json); every other track stock
$dump = Join-Path $root 'scripts/bflan_dump.py'
$stockSzs = Join-Path $root 'build/sysdata/0100000000001000/Entrance.szs'
foreach ($an in 'LockHomeIn','LockHomeOut','LockMainIn','LockMainOut') {
  $f = "anim/EntMain_$an.bflan"
  $s = @(& $py -I $dump $stockSzs $f); $n = @(& $py -I $dump $szs $f)
  $track = @($n | Where-Object { $_ -match '^\s+pane N_CntR\s+FLPA' })
  $vals = @($track -split '\s+' | Where-Object { $_ -match '^-?[\d.]+:' } | ForEach-Object { ($_ -split ':')[1] })
  Check "anim ${an}: N_CntR held at 180" ($track.Count -eq 1 -and $vals.Count -ge 2 -and @($vals | Where-Object { $_ -ne '180' }).Count -eq 0) "keys=$($vals -join ',')"
  $rest = @(Compare-Object @($s | Where-Object { $_ -notmatch 'pane N_CntR\s+FLPA' }) @($n | Where-Object { $_ -notmatch 'pane N_CntR\s+FLPA' }))
  Check "anim ${an}: other tracks stock" ($s.Count -gt 2 -and $rest.Count -eq 0) (($rest | ForEach-Object { "$($_.SideIndicator)$($_.InputObject.Trim())" }) -join ' | ')
}

# EntMain otherwise unchanged (apart from N_News and the background pane the tool adds)
$a = [PaneDump.Dumper]::Flatten($old['blyt/EntMain.bflyt'], $old, 0); $b = [PaneDump.Dumper]::Flatten($new['blyt/EntMain.bflyt'], $new, 0)
$byName = @{}; foreach ($x in $b) { $byName[$x.Name] = $x }
# P_BgL/P_BgR: the background patch moves them off-screen and adds a full-screen pane (exelixLK)
$moved = 'N_CntRMain','N_AlarmCtrlRGameSysApp','N_Game','L_BtnGame','N_Home','L_BtnHome','N_SystemApplet','L_BtnSystemApplet',
         'N_AlarmCtrlSystemApplet','L_BtnSystemAppletLock','N_AlarmCtrlResume','L_BtnResume'
# L_BtnNtf (Featured News) is checked above: hidden and scaled to 0
$changed = @(); foreach ($x in ($a | Where-Object { $_.Name -notin 'P_BgL','P_BgR','L_BtnNtf' })) { $y = $byName[$x.Name]
  if (-not $y) { $changed += "$($x.Name)(missing)"; continue }
  $dx = if ($x.Name -in $moved) { -180 } else { 0 }
  if ($x.AbsX + $dx -ne $y.AbsX -or $x.AbsY -ne $y.AbsY -or $x.AbsW -ne $y.AbsW -or $x.AbsH -ne $y.AbsH -or ($x.Visible -ne $y.Visible -and $x.Name -ne 'N_News')) { $changed += $x.Name } }
Check 'EntMain otherwise unchanged' ($changed.Count -eq 0) "changed: $($changed -join ',')"
$added = $b | Where-Object { -not ($a.Name -contains $_.Name) } | ForEach-Object { $_.Name }
Check 'background panes added' ($added.Count -ge 1) ($added -join ',')

# tap highlights (touch_patch.py, merged at build time): every touch plate #0974E0 with the palette off and
# rounded; the unlock prompt's "B Back" (EntBtnBack) a 50 px capsule; the parental-controls ripple without glow
$out = @(& $py -I (Join-Path $root 'scripts/touch_patch.py') check $szs (Join-Path $root 'build/sysdata/0100000000001000/Entrance.szs') (Join-Path $root 'src/themes/lock/layout.json'))
$out | ForEach-Object { Write-Host $_ }
$bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
if ($bad) { $fail += $bad } elseif ($LASTEXITCODE -ne 0) { Check 'tap plates' $false "touch_patch.py exited $LASTEXITCODE" }
# palette lock (palette_lock.py, merged at build time): panes still on a system palette slot with a known role on the
# theme's colours, so the Basic White / Black toggle leaves the lock screen alone
$out = @(& $py -I (Join-Path $root 'scripts/palette_lock.py') check $szs (Join-Path $root 'build/sysdata/0100000000001000/Entrance.szs') (Join-Path $root 'src/themes/lock/layout.json'))
$out | ForEach-Object { Write-Host $_ }
$bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
if ($bad) { $fail += $bad } elseif ($LASTEXITCODE -ne 0) { Check 'palette lock' $false "palette_lock.py exited $LASTEXITCODE" }

if ($fail) { Write-Host "$fail check(s) failed"; exit 1 } else { Write-Host 'all checks passed' }
