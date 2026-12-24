# Reads the patched applet common.szs files (build/out/applets/<titleid>/common.szs; build/light/out/... for
# STYLE=light) back and checks the footer patch (src/themes/applets/common.json) and the tap plates landed, and that
# the rest of FooterAll and FooterBtn is stock. Exits 1 on any failure.
# Usage: powershell -File scripts/verify_applets.ps1
. (Join-Path $PSScriptRoot 'verify_common.ps1')
foreach ($a in @(@('0100000000001013', 'User page'), @('0100000000001007', 'Player Select'))) {
  $tid = $a[0]
  Write-Host "== $($a[1]) ($tid)"
  $script:szs = Join-Path $root "$outDir/applets/$tid/common.szs"
  $script:stockSzs = Join-Path $root "build/applets/$tid/romfs/lyt/common.szs"
  $script:new = [PaneDump.Dumper]::LoadSzs($script:szs, [ref]$null)
  $script:old = [PaneDump.Dumper]::LoadSzs($script:stockSzs, [ref]$null)

  # footer line and console icon off (scale 0: FooterAll_ChangeCnt toggles the icon's visibility)
  foreach ($n in 'L_Line_00', 'L_Line_01', 'L_Line_02', 'L_Ctrl') {
    $p = Pane $script:new 'FooterAll' $n; Check "footer $n scale 0" ($p.ScaleX -eq 0 -and $p.ScaleY -eq 0) "visible=$($p.Visible) scale=$($p.ScaleX),$($p.ScaleY)"
  }
  # hint head spacer 6 (stock 16): hints 10 px tighter, so the menu-sized tap capsules start and end on
  # the baked hint pill's ends (x 1017 / 1238), as on the HOME Menu screens
  $p = Pane $script:new 'FooterBtn' 'N_HeadPadding'; Check 'footer hint head spacer 6' ($p.Width -eq 6 -and $p.Height -eq 6) "size=$($p.Width)x$($p.Height)"
  # hints raised 5 px like the HOME Menu's (pill bottom level with the list panel's, y 703)
  $p = Pane $script:new 'FooterAll' 'N_Right'; Check 'footer hints raised 5 px' ($p.PosX -eq 640 -and $p.PosY -eq 41) "pos=$($p.PosX),$($p.PosY)"
  # nothing else in the footer moved or changed visibility
  foreach ($l in 'FooterAll', 'FooterBtn') {
    $x = [PaneDump.Dumper]::Flatten($script:old["blyt/$l.bflyt"], $script:old, 0); $y = [PaneDump.Dumper]::Flatten($script:new["blyt/$l.bflyt"], $script:new, 0)
    $changed = @(); for ($k = 0; $k -lt $x.Count; $k++) { $s = $x[$k]; $t = $y[$k]
      if ($s.Name -in 'L_Line_00', 'L_Line_01', 'L_Line_02', 'L_Ctrl', 'N_Right', 'N_HeadPadding', 'P_TouchEff') { continue }
      if ($s.Name -ne $t.Name -or $s.Visible -ne $t.Visible -or $s.ScaleX -ne $t.ScaleX -or $s.Width -ne $t.Width -or $s.Height -ne $t.Height -or $s.PosX -ne $t.PosX -or $s.PosY -ne $t.PosY) { $changed += $s.Name } }
    Check "$l otherwise stock" ($x.Count -eq $y.Count -and $changed.Count -eq 0) "$($y.Count) panes; changed: $($changed -join ',')"
  }
  # tap highlights: every touch plate #0974E0, palette off, rounded; the hints' plate a 50 px capsule
  Check-TouchPlates 'src/themes/applets/common.json'
  # the system accent (palette 18, mint) and the colour drawn on it (20) off the palette: #0A84FF, #54A9FF text, white
  Check-Accent 'src/themes/applets/common.json'
  Check-Lock 'src/themes/applets/common.json'
  # pressing HOME to leave the page: the fader's backdrop and background show the wallpaper, not the system grey
  Check-Backdrop 'src/themes/applets/common.textures.json'
  # the archive's own focus cursor (dialogs on these pages), patched like every other: #0A84FF, no glow
  Check-Cursor
}

# the User page's own settings archive (User Settings > Profile Settings, ...; 2026-11-11, user: teal value text and a
# cyan ring there): Settings' component styles, the header mark off, the accent and palette lock as everywhere
Write-Host '== User page settings (0100000000001013 Set.szs)'
$script:szs = Join-Path $root "$outDir/applets/0100000000001013/Set.szs"
$script:stockSzs = Join-Path $root 'build/applets/0100000000001013/romfs/lyt/Set.szs'
$script:new = [PaneDump.Dumper]::LoadSzs($script:szs, [ref]$null)
$script:old = [PaneDump.Dumper]::LoadSzs($script:stockSzs, [ref]$null)
Check-Cursor
Hidden 'BgNav_Root' 'P_NavBg'
Hidden 'TextH2' 'P_Mark'
Material "separator grey $(RoleRgba 'separator-line')" 'Line_Root' 'P_Line' (RoleRgba 'separator-line-clear') (RoleRgba 'separator-line'); PaletteOff 'Line_Root' 'P_Line'
foreach ($l in 'BtnListInput', 'BtnListSelBox') {
  $want = RoleRgba 'accent-text'
  $u = Usd $l 'T_Value'; Check "$l value off the accent slot ($want)" ($u -match 'C_W=\[0, 21, 0, 0\]') $u.Trim()
  Material "$l value $want" $l 'T_Value' '#00000000' $want
}
Check-TouchPlates 'src/themes/applets/Set.json'
Check-Accent 'src/themes/applets/Set.json'
Check-Lock 'src/themes/applets/Set.json'
Finish
