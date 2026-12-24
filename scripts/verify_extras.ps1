# Reads back the HOME Menu's other archives (build/out/applets/0100000000001000/: Vgc, SaveMove, DataTransfer,
# Migration, Interrupt, Gift, Eula; delivered next to Option.szs, no theme part reaches them; build/light/out/... for
# STYLE=light) and checks the generic theme passes from src/themes/extras/ landed: the ring, the wallpaper-gradient
# background with its fades held, the side panel's glass tint, header rule off, separators, the Virtual Game Cards name
# bubble, plus the accent, palette lock, copy lock (light) and tap plates; nothing but layouts and the background
# animations changed. Colours by role (design/roles.json, light stage 3). Exits 1 on any failure.
# Usage: powershell -File scripts/verify_extras.ps1
. (Join-Path $PSScriptRoot 'verify_overlay_common.ps1')
$tid = '0100000000001000'
$src = 'src/themes/extras/extras.json'
function Has($file) { $script:new.ContainsKey("blyt/$file.bflyt") }

foreach ($a in 'Vgc.szs', 'SaveMove.szs', 'DataTransfer.szs', 'Migration.szs', 'Interrupt.szs', 'Gift.szs', 'Eula.szs') {
  Write-Host "== $a"
  Open-Applet $a
  Check-Cursor
  $anims = @()
  if (Has 'BgNml') {
    # the system grey (palette 5 / 2) off; the style's wallpaper as a four-corner least-squares gradient (TL TR BL BR)
    $u = Usd 'BgNml' 'P_Bg_00'; Check 'background palette off' ($u -match 'C_W=\[0, 0, 0, 0\]' -and $u -match 'C_B=\[0, 0, 0, 0\]') $u.Trim()
    $p = Pane $script:new 'BgNml' 'P_Bg_00'
    $want = @('wall-fit-tl', 'wall-fit-tr', 'wall-fit-bl', 'wall-fit-br' | ForEach-Object { RoleRgba $_ }) -join ' '
    Check "background wallpaper gradient $want" (($p.VertexColors -join ' ') -eq $want -and $p.MatBack -eq '#FFFFFFFF') "$($p.VertexColors -join ' ') white=$($p.MatBack)"
    Check-FrozenAlpha @('BgNml_In', 'BgNml_Out')
    Check-FrozenTrack 'BgNml_Color' 'P_Bg_00' 'FLVC' 'alpha' 255
    $anims = @('anim/BgNml_In.bflan', 'anim/BgNml_Out.bflan', 'anim/BgNml_Color.bflan')
  }
  if (Has 'BgNav_Root') { PaletteOff 'BgNav_Root' 'P_NavBg'; Material "side panel glass tint $(RoleRgba 'flat-glass')" 'BgNav_Root' 'P_NavBg' (RoleRgba 'flat-glass') (RoleRgba 'flat-glass') }
  if (Has 'LineHeader_Root') { Hidden 'LineHeader_Root' 'P_Line' }
  if (Has 'Line_Root') { PaletteOff 'Line_Root' 'P_Line'; Material "separator $(RoleRgba 'separator-line')" 'Line_Root' 'P_Line' (RoleRgba 'separator-line-clear') (RoleRgba 'separator-line') }
  if (Has 'VgcBalloon') {
    # the selected card's name bubble, All Software's FlcBalloon pane for pane: its text is painted through the
    # T_Main / T_Sub alpha by P_Color (palette slot 43 in stock), locked to the label colour in both styles (no
    # Switch cyan on any text, 2026-11-15/16); light also locks the bubble (slot 31) as FlcBalloon's, white 90%
    Material "name bubble text $(RoleRgba 'label')" 'VgcBalloon' 'P_Color' (RoleRgba 'label-clear') (RoleRgba 'label'); PaletteOff 'VgcBalloon' 'P_Color'
    foreach ($n in 'P_Line', 'P_Tip') {
      if ($light) { Material "name bubble $n $(RoleRgba 'card-p240')" 'VgcBalloon' $n (RoleRgba 'card-opaque-clear') (RoleRgba 'card-p240'); PaletteOff 'VgcBalloon' $n }
      else { $u = Usd 'VgcBalloon' $n; Check "name bubble $n as stock (slot 31)" ($u -match 'C_W=\[31, 0, 0, 0\]') $u.Trim() }
    }
  }
  Check-TouchPlates $src
  # (Interrupt has no accent panes: accent_patch.py check reports "0 of 0" as a failure)
  if ($a -ne 'Interrupt.szs') { Check-Accent $src }
  Check-Lock $src
  $got = @(& $py -I (Join-Path $root 'scripts/sarc_changed.py') $script:stockSzs $script:szs)
  $odd = @($got | Where-Object { $_ -notmatch '^blyt/' -and $_ -notin $anims })
  Check "$($a): only layouts$(if ($anims.Count) { ' and the background fades' }) changed" ($LASTEXITCODE -eq 0 -and $odd.Count -eq 0 -and $got.Count -ge 1) "$($got.Count) changed; unexpected: $($odd -join ',')"
}
Finish
