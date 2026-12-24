# Reads the patched Set.szs (System Settings) back and checks every change in src/themes/set/layout.json and
# anims.json landed, and that the sidebar list is otherwise unchanged. Exits 1 on any failure.
# Usage: powershell -File scripts/verify_set.ps1
. (Join-Path $PSScriptRoot 'verify_common.ps1')
Open-Szs '0100000000001000' 'Set.szs'

Check-Cursor

# stock sidebar panel (glass is baked), header gear icon and rule, sidebar separators
# (TextH1Ex_Icon toggles P_Icon's visibility, so the scale 0 is what hides the gear)
Hidden 'BgNav_Root' 'P_NavBg'
Hidden 'TextH1Ex' 'P_Icon'
Hidden 'TextH1Ex' 'P_DataIcon'
# header rule: hidden in sub-page headers (TextH1's instance); in the main Settings header (TextH1Ex, used only
# by SetBaseHeader) it becomes a glass-coloured band over the sidebar at y 86-106, between the title and the
# first row. The header draws over the list, which the console clips at y 88 whatever B_Scissor says, so
# scrolled rows vanish behind the band and keep the 16 px gap under the title. Corner colours: least-squares
# fit of the baked glass there (mean error under 1 level); N_Line drawn first, so the title sits on top.
$p = Pane $new 'TextH1' 'L_Line'; Check 'sub-page header rule hidden' (-not $p.Visible -and $p.ScaleX -eq 0 -and $p.ScaleY -eq 0) "visible=$($p.Visible) scale=$($p.ScaleX),$($p.ScaleY)"
Check-Transform 'title band 404x20 at x 24-428, y 86-106' 'TextH1Ex' 'L_Line' -414 1 0.331148 20
$p = Pane $new 'LineHeader_Root' 'P_Line'
$band = (@('tl', 'tr', 'bl', 'br') | ForEach-Object { RoleRgba "set-band-$_" }) -join ' '
Check 'band glass colours' ($p.Visible -and (($p.VertexColors -join ' ') -eq $band) -and $p.MatBack -eq '#FFFFFFFF') "$($p.VertexColors -join ' ') white=$($p.MatBack) visible=$($p.Visible)"
PaletteOff 'LineHeader_Root' 'P_Line'
$order = @([PaneDump.Dumper]::Flatten($new['blyt/TextH1Ex.bflyt'], $new, 0) | Where-Object { $_.Name -in 'N_Line','N_Text' } | ForEach-Object Name)
Check 'band drawn behind the title' ($order.Count -eq 2 -and $order[0] -eq 'N_Line') "order: $($order -join ', ')"
foreach ($n in 'L_Line_00','L_Line_01','L_Line_02','L_Line_03') { Hidden 'SetBaseNav' $n }
# page separators: grey calibrated so the stock 27% pane alpha looks like #545458 at 65% on the wallpaper
$want = RoleRgba 'separator-line'
$p = Pane $new 'Line_Root' 'P_Line'; Check "separator grey $want" ($p.MatBack -eq $want -and $p.Alpha -eq 70) "white=$($p.MatBack) pane alpha=$($p.Alpha)"
PaletteOff 'Line_Root' 'P_Line'

# header title: the design's 42 px large title (cap height 31 px vs the stock 22 px): scaled 1.35 from its
# top-left and moved 8 px down (baseline at y 80, cap top 51.5; reference 80 / 50). Held at x 44 by
# TextH1Ex_Icon. The next-page title T_01 (centre origin) matches: scale 1.35, x held at 146.5 by TextH1Ex_Type.
Check-Transform 'title scaled 1.35, 8 px lower' 'TextH1Ex' 'T_00' -596 -4 1.35 1.35
Check-Transform 'next-page title scaled 1.35' 'TextH1Ex' 'T_01' 146.5 -4 1.35 1.35
Check-FrozenTrack 'TextH1Ex_Icon' 'T_00' 'FLPA' 0 -596
Check-FrozenTrack 'TextH1Ex_Type' 'T_01' 'FLPA' 0 146.5

# sidebar list: the console clips it at y 88-648 whatever B_Scissor says (rounds 6 and 7 moved it; neither edge
# followed), so B_Scissor stays stock. The scroll/cursor areas start at y 109 (the first row's top at rest) so
# the focused row never slides under the title band, and end at the stock 638 so the last row scrolls into view.
Check-Transform 'list clip stock (y 88-648)' 'AreaNmlNav' 'B_Scissor' 0 -8 1 1 410 560
Check-Transform 'list cursor area y 109-638' 'AreaNmlNav' 'B_Cursor' 0 -13.5 1 1 410 529
Check-Transform 'list scroll area y 109-638' 'AreaNmlNav' 'B_Scroll' 0 -13.5 1 1 410 529
Check-Transform 'list touch area stock' 'AreaNmlNav' 'B_Touch' 0 -8 1 1 410 510

# sidebar list: rows 42 tall with a 2 px gap (44 pitch) from y 109, the design's 107 moved 2 px down (UI review
# 2026-12-23: at 107 the thirteenth row's letters started at y 647, one pixel above the clip, a line of dots under the
# last whole row); N_Line_02 (separator) 0
Check-Sidebar 'SetBaseNav' 44 -56 17 108 @('N_Line_02')
# end padding: at full scroll the menu puts the list's end (last row + N_Btm) at the screen bottom (round 7:
# padding 40 left the last row at y 637-679, under the 648 clip). 86 puts it at 592-634.
$p = Pane $new 'SetBaseNav' 'N_Btm'; Check 'list end padding 86' ($p.Height -eq 86) "height=$($p.Height)"
Check-RowBoxes 'BtnNav_Root' 'SetBaseNav' 396 42 52

# selected row: rounded accent-fill across the glass (screen x 28-424, 42 tall, radius 14 like the design)
Check-NavRow 'BtnNav_Root' 396 42 52 14
Check-ActiveFill 'BtnNav_Root'
Check 'row subtext active slot off' ((Usd 'BtnNav_Root' 'T_Sub') -match 'C_W=\[12, 0, 12, 0\]') ''

# Themes page rows: focus plate the card (the focus anim's alpha 220 makes it 86%), square; check the accent
$want = RoleRgba 'card-opaque'
$p = Pane $new 'SetBtnListCheckTheme_' 'P_BtnBase'; Check "theme row plate $want" ($p.MatBack -eq $want) "white=$($p.MatBack)"
$u = Usd 'SetBtnListCheckTheme_' 'P_BtnBase'; Check 'theme row plate palette off, square' ($u -match 'C_W=\[0, 0, 0, 0\]' -and $u -notmatch 'S_RoundRadius') ''
Check 'theme row ring stock (square)' ((Usd 'SetBtnListCheckTheme_' 'N_BtnFocusKey') -match 'S_RoundRadius=\[0\.0\]') ''
Material "check circle $(RoleRgba 'accent')" 'SetBtnListCheckTheme_' 'P_CheckBaseOn' (RoleRgba 'accent-clear') (RoleRgba 'accent')
Material 'check mark white' 'SetBtnListCheckTheme_' 'P_Check' '#FFFFFF00' '#FFFFFFFF'
foreach ($n in 'P_CheckBaseOn','P_Check') { PaletteOff 'SetBtnListCheckTheme_' $n }
# Themes page: "Restart required after switching theme" under the two rows (notes.json; user 2026-12-24: the boot guard
# swaps the theme files at a restart), set like Settings' own notes but red (user, same day). The menu draws this page
# 190 px right of PaneDump's place: text from x 488, its box from y 321, 8 px under the last line (y 313, drawn by the
# program)
Check-Notes 'src/themes/set/notes.json'
$p = @([PaneDump.Dumper]::Flatten($new['blyt/SetCntTheme.bflyt'], $new, 0) | Where-Object { $_.Name -eq 'T_RestartNote' })
Check 'restart note in place (second reader)' ($p.Count -eq 1 -and $p[0].Text -ceq 'Restart required after switching theme' -and $p[0].EffVisible -and $p[0].AbsX -eq 298 -and $p[0].AbsY -eq 321 -and $p[0].Width -eq 684 -and $p[0].MatBack -eq (RoleRgba 'red-text')) "$(if ($p.Count) { "'$($p[0].Text)' at $($p[0].AbsX),$($p[0].AbsY) $($p[0].MatBack)" })"

# live glass rim (round 12-13 tests): the stock background pane P_Bg_00 (parked off-screen by the installer,
# drawn after the wallpaper pane) brought back over the baked sidebar glass (x 16-436, y 16-704), rounded 32
# with a 1.5 px white 35% border drawn by the console; the bake no longer carries this panel's rim. Round 12
# (material alpha 0) showed nothing; round 13: material opaque like every stock bordered pane, the fill faded
# by vertex colours to alpha 6 (about 2%, measurable) to see whether the border survives vertex alpha
Check-Transform 'live rim pane over the sidebar glass' 'BgNml' 'P_Bg_00' -414 5 1 1 420 688
# Connection Test (SetCntNetTest, a page without the list, on the baked sidebar): its content root 210 px right, so the
# results sit centred in x 436-1264 instead of overlapping the empty glass (user 2026-11-22, both styles)
Check-Transform 'Connection Test content 210 px right of stock' 'SetCntNetTest' 'N_Root' 210 0 1 1
$u = Usd 'BgNml' 'P_Bg_00'
Check 'live rim: palette off, radius 32, border 1.5 px white 35%' ($u -match 'C_W=\[0, 0, 0, 0\]' -and $u -match 'C_B=\[0, 0, 0, 0\]' -and $u -match 'S_RoundRadius=\[32\.0\]' -and $u -match 'S_BorderSize=\[1\.5\]' -and $u -match 'S_BorderColorSelect0=\[0\]' -and $u -match 'S_BorderColor0=\[1\.0, 1\.0, 1\.0, 0\.35\]' -and $u -match 'S_BorderDrawMode=\[1\]') $u.Trim()
Material 'live rim: material opaque white' 'BgNml' 'P_Bg_00' '#00000000' '#FFFFFFFF'
$p = Pane $new 'BgNml' 'P_Bg_00'; Check 'live rim: fill faded by vertex alpha 6' ((($p.VertexColors | Select-Object -Unique) -join ' ') -eq '#FFFFFF06') "$($p.VertexColors -join ' ')"
$m = "$(& $py -I (Join-Path $root 'scripts/mat_dump.py') $script:szs 'blyt/BgNml.bflyt' 'P_Bg_00')"
Check 'live rim: texture scale 1 (stock 0.1)' ($m -match 'srt \[\(0\.0, 0\.0, 0\.0, 1\.0, 1\.0\)\]') $m.Trim()
$order = @([PaneDump.Dumper]::Flatten($new['blyt/BgNml.bflyt'], $new, 0) | Where-Object { $_.Type -eq 'pic1' } | ForEach-Object Name)
Check 'live rim drawn after the wallpaper' ($order.Count -eq 2 -and $order[1] -eq 'P_Bg_00') "pics: $($order -join ', ')"

# background fades held at alpha 255 (anims.json): the wallpaper stays solid when leaving/entering Settings
Check-FrozenAlpha @('BaseBg_In','BaseBg_Out','BgNml_In','BgNml_Out')
Check-BgPaneAdded
# tap highlights: every touch plate blue, palette off, rounded (the sidebar's own 396x42 radius 14 included)
Check-TouchPlates 'src/themes/set/layout.json'

# brightness slider like Quick Settings' (2026-11-10, user: Settings' teal controls blue): fill #0A84FF (stock palette
# 18, mint #00FFC9) with a blue cut edge (C_B was slot 5; the material black keeps alpha 0), track (120,120,128) at the
# stock pane alpha 80 (was white at 31%), knob a white 28 px disc (stock 42 px #505050 with a 2 px border): border off,
# soft drop shadow kept; focused, P_BtnFocusKey (the same colour) replaces it and the cursor ring hugs N_BtnFocusKey.
# Light (UI review 2026-12-23): knob #1C1C1E, track #64646D
Material "slider fill $(RoleRgba 'accent')" 'SetSlider' 'P_Meter' (RoleRgba 'accent-clear') (RoleRgba 'accent')
$u = Usd 'SetSlider' 'P_Meter'; Check 'slider fill palette off (white and black)' ($u -match 'C_W=\[0, 0, 0, 0\]' -and $u -match 'C_B=\[0, 0, 0, 0\]') $u.Trim()
Material "slider track $(RoleRgba 'track-p80')" 'SetSlider' 'P_MeterBg' '#00000000' (RoleRgba 'track-p80')
PaletteOff 'SetSlider' 'P_MeterBg'
$p = Pane $new 'SetSlider' 'P_MeterBg'; Check 'slider track pane alpha 80 (stock)' ($p.Alpha -eq 80) "alpha=$($p.Alpha)"
foreach ($n in 'P_BtnBase', 'P_BtnFocusKey') {
  $p = Pane $new 'SetSliderBtn' $n; Check "knob $n 28x28" ($p.Width -eq 28 -and $p.Height -eq 28) "size=$($p.Width)x$($p.Height)"
  Material "knob $n $(RoleRgba 'slider-knob')" 'SetSliderBtn' $n (RoleRgba 'slider-knob-clear') (RoleRgba 'slider-knob')
  $u = Usd 'SetSliderBtn' $n; Check "knob $n palette off, radius 14" ($u -match 'C_W=\[0, 0, 0, 0\]' -and $u -match 'S_RoundRadius=\[14\.0\]') $u.Trim()
}
$u = Usd 'SetSliderBtn' 'P_BtnBase'; Check 'knob border off, shadow kept' ($u -match 'S_BorderColorSelect0=\[0\]' -and $u -match 'S_BorderColor0=\[0\.0, 0\.0, 0\.0, 0\.0\]' -and $u -match 'S_DropShadowColorSelect=\[64\]') $u.Trim()
$p = Pane $new 'SetSliderBtn' 'N_BtnFocusKey'; $u = Usd 'SetSliderBtn' 'N_BtnFocusKey'
Check 'knob ring 28x28, radius 14' ($p.Width -eq 28 -and $p.Height -eq 28 -and $u -match 'S_RoundRadius=\[14\.0\]') "size=$($p.Width)x$($p.Height) $($u.Trim())"
# every other pane that took the system accent (palette 18) or the colour drawn on it (20): the theme's blue / white
Check-Accent 'src/themes/set/layout.json'
# everything else still on a system palette slot with a known role: the theme's colours (Basic White leaves it alone)
Check-Lock 'src/themes/set/layout.json'
Finish
