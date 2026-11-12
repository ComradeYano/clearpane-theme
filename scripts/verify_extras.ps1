# Reads back the HOME Menu's other archives (build/out/applets/0100000000001000/: Vgc, SaveMove, DataTransfer,
# Migration, Interrupt, Gift, Eula; delivered next to Option.szs, no theme part reaches them) and checks the generic
# theme passes from src/themes/extras/ landed: blue ring, wallpaper-gradient background with its fades held, side
# panel glass tint, header rule off, grey separators, plus the accent, palette lock and tap plates; nothing but
# layouts and the background animations changed. Exits 1 on any failure.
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
    # the system grey (palette 5 / 2) off; the wallpaper as a four-corner least-squares gradient (TL TR BL BR)
    $u = Usd 'BgNml' 'P_Bg_00'; Check 'background palette off' ($u -match 'C_W=\[0, 0, 0, 0\]' -and $u -match 'C_B=\[0, 0, 0, 0\]') $u.Trim()
    $p = Pane $script:new 'BgNml' 'P_Bg_00'
    Check 'background wallpaper gradient' (($p.VertexColors -join ' ') -eq '#000B13FF #220D35FF #273597FF #002951FF' -and $p.MatBack -eq '#FFFFFFFF') "$($p.VertexColors -join ' ') white=$($p.MatBack)"
    Check-FrozenAlpha @('BgNml_In', 'BgNml_Out')
    Check-FrozenTrack 'BgNml_Color' 'P_Bg_00' 'FLVC' 'alpha' 255
    $anims = @('anim/BgNml_In.bflan', 'anim/BgNml_Out.bflan', 'anim/BgNml_Color.bflan')
  }
  if (Has 'BgNav_Root') { PaletteOff 'BgNav_Root' 'P_NavBg'; Material 'side panel glass tint #242428 30%' 'BgNav_Root' 'P_NavBg' '#2424284C' '#2424284C' }
  if (Has 'LineHeader_Root') { Hidden 'LineHeader_Root' 'P_Line' }
  if (Has 'Line_Root') { PaletteOff 'Line_Root' 'P_Line'; Material 'separator grey #A4A4AA' 'Line_Root' 'P_Line' '#A4A4AA00' '#A4A4AAFF' }
  Check-TouchPlates $src
  # (Interrupt has no accent panes: accent_patch.py check reports "0 of 0" as a failure)
  if ($a -ne 'Interrupt.szs') { Check-Accent $src }
  Check-Lock $src
  $got = @(& $py -I (Join-Path $root 'scripts/sarc_changed.py') $script:stockSzs $script:szs)
  $odd = @($got | Where-Object { $_ -notmatch '^blyt/' -and $_ -notin $anims })
  Check "$($a): only layouts$(if ($anims.Count) { ' and the background fades' }) changed" ($LASTEXITCODE -eq 0 -and $odd.Count -eq 0 -and $got.Count -ge 1) "$($got.Count) changed; unexpected: $($odd -join ',')"
}
Finish
