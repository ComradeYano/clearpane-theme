# Reads the patched Notification.szs (News) back and checks every change in src/themes/news/layout.json
# and anims.json landed. Exits 1 on any failure.
# Usage: powershell -File scripts/verify_news.ps1
. (Join-Path $PSScriptRoot 'verify_common.ps1')
Open-Szs '0100000000001000' 'Notification.szs'

Check-Cursor
Hidden 'LineHeader_Root' 'P_Line'
Hidden 'TextH2' 'P_Mark'
Material "separator grey $(RoleRgba 'separator-line')" 'Line_Root' 'P_Line' (RoleRgba 'separator-line-clear') (RoleRgba 'separator-line'); PaletteOff 'Line_Root' 'P_Line'
# channel pages' nav column: flat glass tint (#242428 at 30% / white at 56%; no baked sidebar on News)
Material 'nav column glass tint' 'BgNav_Root' 'P_NavBg' (RoleRgba 'flat-glass') (RoleRgba 'flat-glass'); PaletteOff 'BgNav_Root' 'P_NavBg'

# story cards: base alpha comes from its black colour (texture White1x1A0) -> the card (#1C1C1E at 86% / white at
# 90%); the text area P_Bg the same; focus anims hold that alpha (FLMC target 3) instead of 80 <-> 180
$cardAlpha = Role 'news-card-alpha'
Material "card base $(RoleRgba 'card')" 'NtfBtnSquareList' 'P_BtnCardBase' (RoleRgba 'card') (RoleRgba 'card-opaque'); PaletteOff 'NtfBtnSquareList' 'P_BtnCardBase'
Material "card text area $(RoleRgba 'card')" 'NtfBtnSquareList' 'P_Bg' (RoleRgba 'card-opaque-clear') (RoleRgba 'card'); PaletteOff 'NtfBtnSquareList' 'P_Bg'
foreach ($an in 'NtfBtnSquareList_FocusKey','NtfBtnSquareList_UnFocusKey') {
  $f = "anim/$an.bflan"; $s = @(& $py -I $dump $stockSzs $f); $n = @(& $py -I $dump $szs $f)
  $track = @($n | Where-Object { $_ -match '^\s+mat\s+P_BtnCardBase\s+FLMC \[0\] 3\s' })
  $vals = @($track -split '\s+' | Where-Object { $_ -match '^-?[\d.]+:' } | ForEach-Object { ($_ -split ':')[1] })
  Check "$an card alpha held at $cardAlpha" ($track.Count -eq 1 -and $vals.Count -ge 2 -and @($vals | Where-Object { $_ -ne "$cardAlpha" }).Count -eq 0) "keys=$($vals -join ',')"
  $rest = @(Compare-Object @($s | Where-Object { $_ -notmatch 'P_BtnCardBase\s+FLMC' }) @($n | Where-Object { $_ -notmatch 'P_BtnCardBase\s+FLMC' }))
  Check "$an otherwise stock" ($s.Count -ge 2 -and $rest.Count -eq 0) (($rest | ForEach-Object { "$($_.SideIndicator)$($_.InputObject.Trim())" }) -join ' | ')
}

# Find Channels (main page): card-colour plate (stock pane alpha 220 = 86%), no outline, accent-text text and icon
Material "find-channels plate $(RoleRgba 'card-opaque')" 'NtfBtnLineAddChannel' 'P_BtnBase' (RoleRgba 'card-opaque-clear') (RoleRgba 'card-opaque'); PaletteOff 'NtfBtnLineAddChannel' 'P_BtnBase'
Hidden 'NtfBtnLineAddChannel' 'P_BtnLine'
$want = RoleRgba 'accent-text'
$t = Pane $new 'NtfBtnLineAddChannel' 'T_00'; Check "find-channels text $want" ($t.FontTop -eq $want -and $t.FontBottom -eq $want) "$($t.FontTop) $($t.FontBottom)"
PaletteOff 'NtfBtnLineAddChannel' 'T_00'
Material "find-channels icon $want" 'NtfBtnLineAddChannel' 'P_Image' (RoleRgba 'accent-text-clear') $want; PaletteOff 'NtfBtnLineAddChannel' 'P_Image'
# plus icon left of the (centred) text, on its cap-height middle: stock (134, 10) put it right and 10 px high;
# x -90 leaves a 13 px gap before "Find Channels" (console text x 1001-1138, centre 1070)
Check-Transform 'find-channels icon left of the text' 'NtfBtnLineAddChannel' 'P_Image' -90 0 1 1

# channel pages' nav rows: rounded accent-fill (P_BtnBase, retargeted like Settings) across the 310 px row,
# text the nav label (channel) / accent text (add); the focus ring stays
foreach ($r in @(@('NtfBtnNavChannel', 'nav-label'), @('NtfBtnNavAddChannel', 'accent-text'))) {
  Write-Host "  [$($r[0])]"
  Check-NavRow $r[0] 310 48 0 14 $true $r[1]
  Check-ActiveFill $r[0]
}

if ($light) {
  # the article page: its side column (BgNavNoHeader's own P_NavBg copy, stock white) hidden, as Player Select does;
  # the body text (slot 100, near-white under Basic Dark) black through the palette lock's light table
  $p = Pane $new 'BgNavNoHeader' 'L_NavBg'; Check 'article side column hidden' (-not $p.Visible -and $p.ScaleX -eq 0 -and $p.ScaleY -eq 0) "visible=$($p.Visible) scale=$($p.ScaleX),$($p.ScaleY)"
  $p = Pane $new 'NtfTextBody' 'T_Body'; Check "article body $(RoleRgba 'label')" ($p.MatBack -eq (RoleRgba 'label')) "white=$($p.MatBack)"
  PaletteOff 'NtfTextBody' 'T_Body'
  # read stories' titles #62626A (UI review 2026-12-23: the palette's grey, slot 107, was 3.5:1 on the white card): the
  # palette for unread titles only. ModeReaded switches C_Id from entry 0 to entry 1 on these two panes
  foreach ($n in 'T_Title', 'T_TitleFilter') {
    Material "read title $n $(RoleRgba 'news-read-title')" 'NtfBtnSquareList' $n '#00000000' (RoleRgba 'news-read-title')
    $u = Usd 'NtfBtnSquareList' $n; Check "$n palette for unread titles only" ($u -match 'C_W=\[91, 0, 0, 0\]' -and $u -match 'C_Id=\[0\]' -and $u -match 'C_B=\[0, 0, 0, 0\]') $u.Trim()
  }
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
