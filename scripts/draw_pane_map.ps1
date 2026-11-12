# Draws a pane map next to the reference image.
#   left: design/reference/<Screen>.png
#   right: the same image, dimmed, with stock pane rects (solid) and design rects (dashed),
#          coloured by fidelity: green exact, amber near, red gap.
# Usage: powershell -File scripts/draw_pane_map.ps1 [-Screen Home]
#   -Base bake|preview   draw over build/bake or build/preview instead of the reference (left stays the reference)
param([string]$Screen = 'Home', [string]$Base = '')
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$root = Split-Path -Parent $PSScriptRoot
$map = Get-Content (Join-Path $root "design/panes/$Screen.map.json") -Raw | ConvertFrom-Json
$ref = [System.Drawing.Image]::FromFile((Join-Path $root "design/reference/$Screen.png"))

$pad = 24; $head = 56; $W = 1280; $H = 720
$bmp = New-Object System.Drawing.Bitmap (($W * 2) + $pad * 3), ($H + $head + $pad)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.SmoothingMode = 'AntiAlias'; $g.TextRenderingHint = 'ClearTypeGridFit'
$g.Clear([System.Drawing.Color]::FromArgb(255, 18, 18, 20))
$font = New-Object System.Drawing.Font('Segoe UI Semibold', 13)
$big = New-Object System.Drawing.Font('Segoe UI Semibold', 20)
$white = [System.Drawing.Brushes]::White

$g.DrawString("$Screen - approved reference", $big, $white, $pad, 14)
$right = $ref; $label = 'stock panes'
if ($Base) { $right = [System.Drawing.Image]::FromFile((Join-Path $root "build/$Base/$Screen.png")); $label = "build/$Base + stock panes" }
$g.DrawString("$Screen - $label (fw $($map.firmware))   solid = stock pane, dashed = design", $big, $white, ($W + $pad * 2), 14)
$g.DrawImage($ref, $pad, $head, $W, $H)
$ox = $W + $pad * 2; $oy = $head
$g.DrawImage($right, $ox, $oy, $W, $H)
$dim = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(150, 0, 0, 0))
$g.FillRectangle($dim, $ox, $oy, $W, $H)
$g.SetClip((New-Object System.Drawing.Rectangle $ox, $oy, $W, $H))

$colors = @{
  exact = [System.Drawing.Color]::FromArgb(255, 48, 209, 88)
  near  = [System.Drawing.Color]::FromArgb(255, 255, 196, 0)
  gap   = [System.Drawing.Color]::FromArgb(255, 255, 69, 58)
}
$i = 0
foreach ($e in $map.elements) {
  $i++
  $c = $colors[$e.fidelity]
  $solid = New-Object System.Drawing.Pen $c, 3
  $dash = New-Object System.Drawing.Pen $c, 2; $dash.DashStyle = 'Dash'
  $fill = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(40, $c.R, $c.G, $c.B))
  if ($e.designRect) { $r = $e.designRect; $g.DrawRectangle($dash, $ox + $r[0], $oy + $r[1], $r[2], $r[3]) }
  $label = $e.designRect
  if ($e.stockRect -and $e.element -notlike 'Wallpaper*') {
    $r = $e.stockRect
    $g.FillRectangle($fill, $ox + $r[0], $oy + $r[1], $r[2], $r[3])
    $g.DrawRectangle($solid, $ox + $r[0], $oy + $r[1], $r[2], $r[3])
    $label = $r
  }
  if ($label) {
    # numbered tag at the rect's top-left, kept on screen
    $tx = [math]::Max(4, [math]::Min($W - 30, $label[0])); $ty = [math]::Max(4, [math]::Min($H - 26, $label[1] - 24))
    $tb = New-Object System.Drawing.SolidBrush $c
    $g.FillEllipse($tb, $ox + $tx, $oy + $ty, 24, 24)
    $s = "$i"; $sz = $g.MeasureString($s, $font)
    $g.DrawString($s, $font, [System.Drawing.Brushes]::Black, $ox + $tx + 12 - $sz.Width / 2, $oy + $ty + 12 - $sz.Height / 2)
  }
}
$g.ResetClip()

$outDir = Join-Path $root 'build/panemap'
New-Item -ItemType Directory -Force $outDir | Out-Null
$out = Join-Path $outDir ($(if ($Base) { "$Screen-$Base.png" } else { "$Screen.png" }))
$bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose(); $ref.Dispose(); if ($Base) { $right.Dispose() }
Write-Host $out
