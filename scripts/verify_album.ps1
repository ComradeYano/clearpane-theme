# Reads the patched Album archives (build/out/applets/010000000000100D/PhotoViewer.szs and common.szs; build/light/out/...
# for STYLE=light, colours by role, the wallpaper Daylight) back and
# checks every change in src/themes/album/ (PhotoViewer.json / .anims.json / .parts.json, common.json /
# .anims.json / .parts.json) and the baked wallpaper landed (design/screens/Album.html, approved 2026-11-10;
# delete mode and its popup: design/proposals/AlbumDelete.html, AlbumDeletePopup.html). Exits 1 on any failure.
# Usage: powershell -File scripts/verify_album.ps1
. (Join-Path $PSScriptRoot 'verify_common.ps1')
$tid = '010000000000100D'
$script:szs = Join-Path $root "$outDir/applets/$tid/PhotoViewer.szs"
$script:stockSzs = Join-Path $root "build/applets/$tid/romfs/lyt/PhotoViewer.szs"
$script:new = [PaneDump.Dumper]::LoadSzs($script:szs, [ref]$null)
$script:old = [PaneDump.Dumper]::LoadSzs($script:stockSzs, [ref]$null)
function UsdHas($file, $pane, $patterns) {
  $u = Usd $file $pane; $miss = @($patterns | Where-Object { $u -notmatch $_ })
  Check "$file $pane usd" ($miss.Count -eq 0) $(if ($miss.Count) { "missing $($miss -join ' ') in: $($u.Trim())" } else { '' })
}
function TextColour($file, $pane, $want) {
  $p = Pane $script:new $file $pane; Check "$file $pane text $want" ($p.FontTop -eq $want -and $p.FontBottom -eq $want) "$($p.FontTop) $($p.FontBottom)"
  PaletteOff $file $pane
}
$off = 'C_W=\[0, 0, 0, 0\]'

Check-Cursor
# wallpaper (NxThemeTool's local "album" template): image pane exelixPVR added in BgNml, the stock P_Bg_00 parked
# off-screen, the texture NavBg_03^d replaced by the 1280x720 DXT1 background (the texture archive grows by about
# its 460,800 bytes), the image pane's material on that texture
Check-BgPaneAdded
$p = Pane $script:new 'BgNml' 'exelixPVR'; Check 'wallpaper pane 1280x720 at the centre' ($p.Width -eq 1280 -and $p.Height -eq 720 -and $p.PosX -eq 0 -and $p.PosY -eq 0 -and $p.Visible) "pos=$($p.PosX),$($p.PosY) size=$($p.Width)x$($p.Height)"
$p = Pane $script:new 'BgNml' 'P_Bg_00'; Check 'stock background parked' ($p.PosX -eq 5000 -and $p.PosY -eq 60000) "pos=$($p.PosX),$($p.PosY)"
$grow = & $py -I -c "import sys; sys.path.insert(0, r'$root\scripts'); from prt_patch import sarc_files; from bflan_dump import yaz0; s=[(lambda d: (lambda r: r[1]-r[0])(sarc_files(d)['timg/__Combined.bntx']))(yaz0(open(p,'rb').read())) for p in (r'$($script:stockSzs)', r'$($script:szs)')]; print(s[1]-s[0])"
Check 'background texture injected' ([int]$grow -gt 400000) "texture archive +$grow bytes"
$m = @(& $py -I (Join-Path $root 'scripts/mat_dump.py') $script:szs 'blyt/BgNml.bflyt' | Where-Object { $_ -match 'NavBg_03\^d' })
Check 'wallpaper pane material on NavBg_03^d' ($m.Count -ge 1) ($m -join ' | ').Trim()

# header: both rules off, icon off with the title held at x 70, filter title secondary; P_Bg (full-screen palette
# plate PvrVwrMain_Bg can show) scale 0 so the wallpaper always shows
Hidden 'PvrVwrMain' 'L_Line'
Hidden 'PvrVwrMain' 'P_Bg'
Hidden 'TextH1' 'L_Line'
$p = Pane $script:new 'TextH1' 'P_Icon'; Check 'header icon scale 0' ($p.ScaleX -eq 0 -and $p.ScaleY -eq 0) "scale=$($p.ScaleX),$($p.ScaleY)"
Check-FrozenTrack 'TextH1_Icon' 'T_00' 'FLPA' 0 -570
# the wallpaper (BgNml, drawn on its own) held at alpha 255 when the Album opens and closes: its fades let the app's
# clear colour (the system theme's grey) through, the grey flash on leaving (user 2026-11-11)
Check-FrozenAlpha @('BgNml_In', 'BgNml_Out')
TextColour 'PvrVwrMain' 'T_Title' (RoleRgba 'secondary')
TextColour 'PvrVwrMain' 'T_Number' (RoleRgba 'secondary')

# thumbnails: image, shadow, loading and press plates rounded 10, ring rounded 14, inner cursor off; multi-select
# tick circle #0A84FF with a white tick
foreach ($n in 'P_Picture', 'P_BtnShdw', 'P_Loading', 'P_BtnImageBaseInv', 'P_BtnDecideKey') { UsdHas 'PvrThumb' $n @('S_RoundRadius=\[10\.0\]') }
UsdHas 'PvrThumb' 'N_BtnFocusKey' @('S_RoundRadius=\[14\.0\]')
Hidden 'PvrThumb' 'P_InnerCursor'
Material "tick circle $(RoleRgba 'accent')" 'PvrThumb' 'P_CheckBaseOn' (RoleRgba 'accent-clear') (RoleRgba 'accent'); PaletteOff 'PvrThumb' 'P_CheckBaseOn'
Material 'tick white' 'PvrThumb' 'P_Check' '#FFFFFF00' '#FFFFFFFF'; PaletteOff 'PvrThumb' 'P_Check'
# the empty circles (UI review 2026-12-23): black at 45% (White1x1A0: colour from the white point, alpha from the black
# point) in a solid white 2 px ring off the palette; the pane alpha 160 -> 255 in the layout and in both tick animations,
# which are otherwise stock
Material 'empty circle black at 45%' 'PvrThumb' 'P_CheckBaseOff' '#00000073' '#000000FF'
UsdHas 'PvrThumb' 'P_CheckBaseOff' @($off, 'S_BorderColorSelect0=\[0\]', 'S_BorderColor0=\[1\.0, 1\.0, 1\.0, 1\.0\]', 'S_BorderSize=\[2\.0\]', 'S_RoundRadius=\[20\.0\]')
$p = Pane $script:new 'PvrThumb' 'P_CheckBaseOff'; Check 'empty circle 30x30, pane alpha 255' ($p.Width -eq 30 -and $p.Height -eq 30 -and $p.Alpha -eq 255) "size=$($p.Width)x$($p.Height) alpha=$($p.Alpha)"
# a track's keys replaced, every other line of the animation as stock
function KeysReplaced($anim, $pane, $from, $to) {
  $f = "anim/$anim.bflan"; $n = @(& $py -I $dump $script:szs $f); $hits = 0
  $want = @(& $py -I $dump $script:stockSzs $f | ForEach-Object { if ($_ -match "^\s+pane $pane\s+FLVC \[0\] alpha\s+$([regex]::Escape($from))\s*$") { $hits++; $_.TrimEnd().Substring(0, $_.TrimEnd().Length - $from.Length) + $to } else { $_ } })
  $track = @($n | Where-Object { $_ -match "^\s+pane $pane\s+FLVC" })
  Check "$anim $pane alpha $from -> $to, the rest stock" ($hits -eq 1 -and $want.Count -gt 2 -and (($want -join "`n").TrimEnd() -ceq ($n -join "`n").TrimEnd())) ($track -join ' | ').Trim()
}
KeysReplaced 'PvrThumb_Check' 'P_CheckBaseOff' '0:160 2:0' '0:255 2:0'
KeysReplaced 'PvrThumb_UnCheck' 'P_CheckBaseOff' '0:160' '0:255'

# delete mode's side panel (design/proposals/AlbumDelete.html, user: top level with the header text, bottom with
# the gallery's edge): BgNav_Root P_NavBg glass 304x541 (bottom-anchored at y 648: y 107-648), its instance at
# x -168 (x 960-1264); content centred in it (N_Delete -168, -22). PhotoViewer.parts.json: the instance's stock
# size override (440x562, which won on the console in round 1) cleared, magnify 1, and P_NavBg's texture
# coordinates 0..1 (stock v -1..1; the corner radius is computed from them): prt_patch prints one line for the
# instance, one for the coordinates and one for the empty selection circle's pane alpha
$p = Pane $script:new 'BgNav_Root' 'P_NavBg'; Check 'panel 304x541' ($p.Width -eq 304 -and $p.Height -eq 541 -and $p.PosY -eq -288) "size=$($p.Width)x$($p.Height) pos=$($p.PosX),$($p.PosY)"
Check "panel glass $(RoleRgba 'popup') (every popup, user 2026-11-10)" (($p.VertexColors -join ',') -eq (@(1..4 | ForEach-Object { RoleRgba 'popup' }) -join ',')) ($p.VertexColors -join ',')
UsdHas 'BgNav_Root' 'P_NavBg' @($off, 'S_RoundRadius=\[28\.0\]')
$m = @(& $py -I (Join-Path $root 'scripts/mat_dump.py') $script:szs 'blyt/BgNav_Root.bflyt' | Where-Object { $_ -match '^P_NavBg' })
Check 'panel texture White1x1^r (wallpaper template fallback)' (($m -join ' ') -match "White1x1\^r" -and ($m -join ' ') -notmatch 'NavBg_03') ($m -join ' ').Trim()
Check-Transform 'panel instance at x -168' 'PvrVwrMain' 'L_NavBg' -168 0 -1 1
Check-Transform 'panel content centred' 'PvrVwrMain' 'N_Delete' -168 -22 1 1
$out = @(& $py -I (Join-Path $root 'scripts/prt_patch.py') check $script:szs $script:stockSzs (Join-Path $root 'src/themes/album/PhotoViewer.parts.json'))
$out | ForEach-Object { Write-Host $_ }
$bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
if ($bad) { $script:fail += $bad } elseif ($LASTEXITCODE -ne 0 -or $out.Count -lt 3) { Check 'panel instance overrides, circle alpha' $false "prt_patch.py exited $LASTEXITCODE, $($out.Count) lines" }
# storage meters: track rgba(118,118,128,.32) rounded, border off; fills white / #0A84FF rounded; labels and counts'
# names secondary, counts white, the size after deleting #54A9FF
Material "meter track $(RoleRgba 'track')" 'MeterPrvVwrSide' 'P_MeterBase' (RoleRgba 'track') (RoleRgba 'track')
UsdHas 'MeterPrvVwrSide' 'P_MeterBase' @($off, 'S_RoundRadius=\[8\.0\]', 'S_BorderColorSelect0=\[0\]', 'S_BorderColor0=\[0\.0, 0\.0, 0\.0, 0\.0\]')
Material "meter fill $(RoleRgba 'meter-used')" 'MeterPrvVwrSide' 'P_MeterF' (RoleRgba 'meter-used-clear') (RoleRgba 'meter-used'); UsdHas 'MeterPrvVwrSide' 'P_MeterF' @($off, 'S_RoundRadius=\[5\.0\]')
Material "meter fill $(RoleRgba 'accent')" 'MeterPrvVwrSide' 'P_MeterB' (RoleRgba 'accent-clear') (RoleRgba 'accent'); UsdHas 'MeterPrvVwrSide' 'P_MeterB' @($off, 'S_RoundRadius=\[5\.0\]')
foreach ($n in 'T_FreeSpace', 'T_Picture', 'T_Movie') { TextColour 'MeterPrvVwrSide' $n (RoleRgba 'secondary') }
foreach ($n in 'T_PNum', 'T_MNum') { TextColour 'MeterPrvVwrSide' $n (RoleRgba 'label') }
foreach ($n in 'T_SizeAfter', 'T_UnitAfter') { TextColour 'MeterPrvVwrSide' $n (RoleRgba 'accent-text-popup') }
# island buttons (Delete; also the send-to-phone End and post-mode buttons): #0A84FF rounded 14, shadow off, white
# text; disabled plate rgba(118,118,128,.24), light #8E8E93 with its label left at alpha 255 (stock 80; UI review
# 2026-12-23); ring rounded 16, inner cursor off
Material "island button $(RoleRgba 'accent-button')" 'BtnIslandNml' 'P_BtnBase' (RoleRgba 'accent-button-clear') (RoleRgba 'accent-button')
UsdHas 'BtnIslandNml' 'P_BtnBase' @($off, 'S_RoundRadius=\[14\.0\]', 'S_DropShadowColorSelect=\[0\]')
Material "island button disabled $(RoleRgba 'button-disabled')" 'BtnIslandNml' 'P_BtnInvalid' (RoleRgba 'button-disabled') (RoleRgba 'button-disabled'); UsdHas 'BtnIslandNml' 'P_BtnInvalid' @($off, 'S_RoundRadius=\[14\.0\]')
TextColour 'BtnIslandNml' 'T_00' '#FFFFFFFF'
if ($light) {
  Check-FrozenTracks 'BtnIslandNml_Invalid' @(@('N_BtnCnt', 'FLVC', 'alpha', 255), @('N_BtnCntF', 'FLVC', 'alpha', 255))
} else {
  $s = @(& $py -I $dump $script:stockSzs 'anim/BtnIslandNml_Invalid.bflan') -join "`n"; $n = @(& $py -I $dump $script:szs 'anim/BtnIslandNml_Invalid.bflan') -join "`n"
  Check 'disabled button animation stock' ($s.Length -gt 100 -and $s -ceq $n) ''
}
PaletteOff 'BtnIslandNml' 'P_Image'
UsdHas 'BtnIslandNml' 'N_BtnFocusKey' @('S_RoundRadius=\[16\.0\]')
Hidden 'BtnIslandNml' 'P_InnerCursor'

# tap highlights: every touch plate #0974E0, palette off, rounded
Check-TouchPlates 'src/themes/album/PhotoViewer.json'
# the system accent (palette 18, mint) and the colour drawn on it (20) off the palette (filter checks, illustrations, the
# grid's text); the full-screen view and video trimming stay stock (accent_patch.py SKIP_LAYOUTS)
Check-Accent 'src/themes/album/PhotoViewer.json'
Check-Lock 'src/themes/album/PhotoViewer.json'

Write-Host '== common.szs'
$script:szs = Join-Path $root "$outDir/applets/$tid/common.szs"
$script:stockSzs = Join-Path $root "build/applets/$tid/romfs/lyt/common.szs"
$script:new = [PaneDump.Dumper]::LoadSzs($script:szs, [ref]$null)
$script:old = [PaneDump.Dumper]::LoadSzs($script:stockSzs, [ref]$null)
Check-Cursor
# footer as on the User page and Player Select
foreach ($n in 'L_Line_00', 'L_Line_01', 'L_Line_02', 'L_Ctrl') { $p = Pane $script:new 'FooterAll' $n; Check "footer $n scale 0" ($p.ScaleX -eq 0 -and $p.ScaleY -eq 0) "scale=$($p.ScaleX),$($p.ScaleY)" }
Check-Transform 'footer hints raised 5 px' 'FooterAll' 'N_Right' 640 41 1 1
$p = Pane $script:new 'FooterBtn' 'N_HeadPadding'; Check 'footer hint head spacer 6' ($p.Width -eq 6 -and $p.Height -eq 6) "size=$($p.Width)x$($p.Height)"
# popups: the Controllers patch with the theme's popup glass (#2D3038 at 90%, user 2026-11-10), lines off
# (incl. the stacked three-button popup), cards, ring, buttons 36 px up, two-button layout
Check-Transform 'popup plate stock box' 'DBaseNml' 'P_Base' 0 0 1 1 770 600
$p = Pane $script:new 'DBaseNml' 'P_Base'; Check "popup box $(RoleRgba 'popup')" (($p.VertexColors -join ',') -eq (@(1..4 | ForEach-Object { RoleRgba 'popup' }) -join ',')) ($p.VertexColors -join ',')
UsdHas 'DBaseNml' 'P_Base' (@($off, 'S_RoundRadius=\[28\.0\]', 'S_DropShadowColorSelect=\[0\]'))
Hidden 'DBtnNml1' 'L_Line_00'
foreach ($n in 'L_Line_00', 'L_Line_01') { Hidden 'DBtnNml2' $n }
foreach ($n in 'L_Line_00', 'L_Line_01', 'L_Line_02') { Hidden 'DBtnVertical3' $n }
Check-Transform 'two-button popup: left button' 'DBtnNml2' 'L_Btn_01' -130 -37 1 1
Check-Transform 'two-button popup: right button' 'DBtnNml2' 'L_Btn_00' 130 -37 1 1
Check-Transform 'popup buttons 36 px up' 'BtnDialogNml' 'N_Root' 0 36 1 1
# the grid's scroll indicator in the gap right of the delete-mode panel (x 1270-1274; stock 1263-1267)
Check-Transform 'scroll indicator 7 px right' 'ScrollIndicator' 'L_ScrollIndicator' 632 -8 1 1
Material "popup button card $(RoleRgba 'popup-row-p220')" 'BtnDialogNml' 'P_BtnBase' (RoleRgba 'popup-row-p220-clear') (RoleRgba 'popup-row-p220')
UsdHas 'BtnDialogNml' 'P_BtnBase' @($off, 'S_RoundRadius=\[14\.0\]')
foreach ($n in 'P_BtnBase', 'P_BtnFocusKeyInv', 'P_BtnDecideKey', 'P_BtnTouch', 'N_BtnFocusKey', 'B_Hit') { $p = Pane $script:new 'BtnDialogNml' $n; Check "BtnDialogNml $n 541.09x56.57" ([math]::Abs($p.Width - 541.0909) -lt 0.01 -and [math]::Abs($p.Height - 56.5714) -lt 0.01) "size=$($p.Width)x$($p.Height)" }
TextColour 'BtnDialogNml' 'T_00' (RoleRgba 'label')
Check-FrozenTrack 'BtnDialogNml_FocusKey' 'P_BtnBase' 'FLVC' 'alpha' 220
Check-FrozenTrack 'BtnDialogNml_UnFocusKey' 'P_BtnBase' 'FLVC' 'alpha' 220
$out = @(& $py -I (Join-Path $root 'scripts/prt_patch.py') check $script:szs $script:stockSzs (Join-Path $root 'src/themes/album/common.parts.json'))
$out | ForEach-Object { Write-Host $_ }
$bad = @($out | Where-Object { $_ -match '^\s+FAIL' }).Count
if ($bad) { $script:fail += $bad } elseif ($LASTEXITCODE -ne 0 -or $out.Count -lt 2) { Check 'two-button magnify' $false "prt_patch.py exited $LASTEXITCODE, $($out.Count) lines" }
Check-TouchPlates 'src/themes/album/common.json'
Check-Accent 'src/themes/album/common.json'
Check-Lock 'src/themes/album/common.json'
# pressing HOME to leave the Album: the fader's backdrop and background show the wallpaper, not the system grey
Check-Backdrop 'src/themes/album/common.textures.json'
Finish
