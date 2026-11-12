# Dumps pane names, types, positions and sizes from systemData into JSON.
#   design/panes/<Screen>.json   key layouts per screen, part layouts expanded (committed)
#   build/panes/<szs>/<layout>.json   every layout in every szs, unexpanded (git-ignored)
# Usage: powershell -File scripts/dump_panes.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Add-Type -Path (Join-Path $root 'src/panedump/PaneDump.cs')

$sd = Join-Path $root 'systemData/extracted'
$fw = (Get-Content (Join-Path $sd 'ver.cfg') -Raw).Trim()

# Screen -> szs and the layouts that make up what you see. Part layouts are expanded 2 levels.
$screens = [ordered]@{
  Home           = @{ szs = 'qlaunch/lyt/ResidentMenu.szs'; layouts = @('RdtBase') }
  LockScreen     = @{ szs = 'qlaunch/lyt/Entrance.szs';     layouts = @('EntMain') }
  AllSoftware    = @{ szs = 'qlaunch/lyt/Flaunch.szs';      layouts = @('BaseTop','FlcCntMain','FlcGrpMain') }
  SystemSettings = @{ szs = 'qlaunch/lyt/Set.szs';          layouts = @('BaseTop','SetBaseNav','SetBaseHeader') }
  News           = @{ szs = 'qlaunch/lyt/Notification.szs'; layouts = @('BaseTop','NtfBase') }
  UserPage       = @{ szs = 'mypage/lyt/MyPage.szs';        layouts = @('BaseTop','FrdCntMain') }
  PlayerSelect   = @{ szs = 'playerselect/lyt/Psl.szs';     layouts = @('PslSelectSinglePlayer') }
}

$designDir = Join-Path $root 'design/panes'
New-Item -ItemType Directory -Force $designDir | Out-Null
$utf8 = New-Object System.Text.UTF8Encoding($false)
$cache = @{}

foreach ($name in $screens.Keys) {
  $s = $screens[$name]
  $path = Join-Path $sd $s.szs
  if (-not $cache.ContainsKey($path)) {
    $files = $null
    $cache[$path] = [PaneDump.Dumper]::LoadSzs($path, [ref]$files)
    # full raw dump of this szs
    $rawDir = Join-Path $root ('build/panes/' + [IO.Path]::GetFileNameWithoutExtension($path))
    New-Item -ItemType Directory -Force $rawDir | Out-Null
    foreach ($k in $cache[$path].Keys) {
      $fresh = [PaneDump.Dumper]::LoadSzs($path, [ref]$files)[$k]
      $panes = [PaneDump.Dumper]::Flatten($fresh, $cache[$path], 0)
      $out = Join-Path $rawDir ([IO.Path]::GetFileName($k) + '.json')
      [IO.File]::WriteAllText($out, [PaneDump.Dumper]::ToJson($s.szs, $fresh, $panes), $utf8)
    }
  }
  $parts = @()
  foreach ($l in $s.layouts) {
    $files = $null
    $all = [PaneDump.Dumper]::LoadSzs($path, [ref]$files)   # fresh objects per expansion
    $key = "blyt/$l.bflyt"
    if (-not $all.ContainsKey($key)) { throw "$name : $key not found in $($s.szs)" }
    $panes = [PaneDump.Dumper]::Flatten($all[$key], $all, 2)
    $parts += [PaneDump.Dumper]::ToJson($s.szs, $all[$key], $panes).TrimEnd()
  }
  $json = "{`n""screen"": ""$name"",`n""firmware"": ""$fw"",`n""generatedBy"": ""scripts/dump_panes.ps1"",`n""layouts"": [`n" + ($parts -join ",`n") + "`n]`n}`n"
  [IO.File]::WriteAllText((Join-Path $designDir "$name.json"), $json, $utf8)
  Write-Host ("{0,-15} {1}" -f $name, ($s.layouts -join ', '))
}
