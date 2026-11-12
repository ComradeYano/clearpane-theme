# Reads the patched Notification.szs (News) back and checks every change in src/themes/news/layout.json
# and anims.json landed. Exits 1 on any failure.
# Usage: powershell -File scripts/verify_news.ps1
. (Join-Path $PSScriptRoot 'verify_common.ps1')
Open-Szs '0100000000001000' 'Notification.szs'

Check-Cursor
Hidden 'LineHeader_Root' 'P_Line'
Hidden 'TextH2' 'P_Mark'
Material 'separator grey #A4A4AA' 'Line_Root' 'P_Line' '#A4A4AA00' '#A4A4AAFF'; PaletteOff 'Line_Root' 'P_Line'
# channel pages' nav column: flat glass tint #242428 at 30% (no baked sidebar on News)
Material 'nav column glass tint' 'BgNav_Root' 'P_NavBg' '#2424284C' '#2424284C'; PaletteOff 'BgNav_Root' 'P_NavBg'

# story cards: base alpha comes from its black colour (texture White1x1A0) -> #1C1C1E at 86% (0xDB);
# the text area P_Bg the same; focus anims hold that alpha (FLMC target 3) instead of 80 <-> 180
Material 'card base #1C1C1E 86%' 'NtfBtnSquareList' 'P_BtnCardBase' '#1C1C1EDB' '#1C1C1EFF'; PaletteOff 'NtfBtnSquareList' 'P_BtnCardBase'
Material 'card text area #1C1C1E 86%' 'NtfBtnSquareList' 'P_Bg' '#1C1C1E00' '#1C1C1EDB'; PaletteOff 'NtfBtnSquareList' 'P_Bg'
foreach ($an in 'NtfBtnSquareList_FocusKey','NtfBtnSquareList_UnFocusKey') {
  $f = "anim/$an.bflan"; $s = @(& $py -I $dump $stockSzs $f); $n = @(& $py -I $dump $szs $f)
  $track = @($n | Where-Object { $_ -match '^\s+mat\s+P_BtnCardBase\s+FLMC \[0\] 3\s' })
  $vals = @($track -split '\s+' | Where-Object { $_ -match '^-?[\d.]+:' } | ForEach-Object { ($_ -split ':')[1] })
  Check "$an card alpha held at 219" ($track.Count -eq 1 -and $vals.Count -ge 2 -and @($vals | Where-Object { $_ -ne '219' }).Count -eq 0) "keys=$($vals -join ',')"
  $rest = @(Compare-Object @($s | Where-Object { $_ -notmatch 'P_BtnCardBase\s+FLMC' }) @($n | Where-Object { $_ -notmatch 'P_BtnCardBase\s+FLMC' }))
  Check "$an otherwise stock" ($s.Count -ge 2 -and $rest.Count -eq 0) (($rest | ForEach-Object { "$($_.SideIndicator)$($_.InputObject.Trim())" }) -join ' | ')
}

# Find Channels (main page): card-colour plate (stock pane alpha 220 = 86%), no outline, #54A9FF text and icon
Material 'find-channels plate #1C1C1E' 'NtfBtnLineAddChannel' 'P_BtnBase' '#1C1C1E00' '#1C1C1EFF'; PaletteOff 'NtfBtnLineAddChannel' 'P_BtnBase'
Hidden 'NtfBtnLineAddChannel' 'P_BtnLine'
$t = Pane $new 'NtfBtnLineAddChannel' 'T_00'; Check 'find-channels text #54A9FF' ($t.FontTop -eq '#54A9FFFF' -and $t.FontBottom -eq '#54A9FFFF') "$($t.FontTop) $($t.FontBottom)"
PaletteOff 'NtfBtnLineAddChannel' 'T_00'
Material 'find-channels icon #54A9FF' 'NtfBtnLineAddChannel' 'P_Image' '#54A9FF00' '#54A9FFFF'; PaletteOff 'NtfBtnLineAddChannel' 'P_Image'
# plus icon left of the (centred) text, on its cap-height middle: stock (134, 10) put it right and 10 px high;
# x -90 leaves a 13 px gap before "Find Channels" (console text x 1001-1138, centre 1070)
Check-Transform 'find-channels icon left of the text' 'NtfBtnLineAddChannel' 'P_Image' -90 0 1 1

# channel pages' nav rows: rounded #0974E0 fill (P_BtnBase, retargeted like Settings) across the 310 px row,
# text white (channel) / #54A9FF (add); the focus ring stays
foreach ($r in @(@('NtfBtnNavChannel', '#FFFFFFFF'), @('NtfBtnNavAddChannel', '#54A9FFFF'))) {
  Write-Host "  [$($r[0])]"
  Check-NavRow $r[0] 310 48 0 14 $true $r[1]
  Check-ActiveFill $r[0]
}

Check-FrozenAlpha @('BaseBg_In','BaseBg_Out','BgNml_In','BgNml_Out','NtfBase_In','NtfBase_Out')
Check-BgPaneAdded
# tap highlights: every touch plate blue, palette off, rounded
Check-TouchPlates 'src/themes/news/layout.json'
# every pane that took the system accent (palette 18, mint) or the colour drawn on it (20): #0A84FF, #54A9FF text and
# inline icons, white on the blue (the "More news" label and the add-channel icon on the selected row's fill too)
Check-Accent 'src/themes/news/layout.json'
# everything else still on a system palette slot with a known role: the theme's colours (Basic White leaves it alone)
Check-Lock 'src/themes/news/layout.json'
Finish
