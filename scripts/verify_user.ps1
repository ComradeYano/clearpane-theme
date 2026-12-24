# Reads the patched MyPage.szs (User page, title 0100000000001013) back and checks every change in
# src/themes/user/layout.json and anims.json landed. Exits 1 on any failure.
# Usage: powershell -File scripts/verify_user.ps1
. (Join-Path $PSScriptRoot 'verify_common.ps1')
Open-Szs '0100000000001013' 'MyPage.szs'

Check-Cursor
# stock sidebar panel (glass is baked), header rule, heading accent bar, sidebar separators
Hidden 'BgNav_Root' 'P_NavBg'
Hidden 'LineHeader_Root' 'P_Line'
Hidden 'TextH2' 'P_Mark'
Hidden 'MypNav' 'L_Line_00'; Hidden 'MypNav' 'L_Line_02'

# header (design: 48 px avatar centred at 64,64, 35 px title from x 102): user icon scaled 0.8 to 48 px;
# title scaled 1.15 (cap height 25 vs the stock 22) from its top-left at y 41 (baseline 76.7, cap top 52.5),
# held at x 102 by TextH1_Icon; next-page title T_01 (centre origin) to match
Check-Transform 'header avatar 48 px at 64,64' 'TextH1' 'P_Icon' -576 -30 0.8 0.8
Check-Transform 'header title scaled 1.15 from y 41' 'TextH1' 'T_00' -538 -7 1.15 1.15
Check-Transform 'next-page title scaled 1.15' 'TextH1' 'T_01' 94.5 -7 1.15 1.15
Check-FrozenTrack 'TextH1_Icon' 'T_00' 'FLPA' 0 -538

# sidebar: the Settings list design (user, 2026-11-09): rows 42 tall with a 2 px gap (44 pitch) from y 107,
# text at screen x 44; badges follow their rows
Check-Sidebar 'MypNav' 44 -56 7 106
foreach ($n in 'L_NewList','L_NewInv','L_New') { $p = Pane $new 'MypNav' $n; Check "badge $n beside its row" ($p.PosX -eq 78 -and $p.PosY -eq -22) "pos=$($p.PosX),$($p.PosY)" }
# selected row: rounded 356x42 fill across the glass (design x 28-384; rows at x 24-324, so +32 from the row centre)
Check-NavRow 'BtnNav_Root' 356 42 32 14
Check-RowBoxes 'BtnNav_Root' 'MypNav' 356 42 32
Check-ActiveFill 'BtnNav_Root'
Check 'row subtext active slot off' ((Usd 'BtnNav_Root' 'T_Sub') -match 'C_W=\[12, 0, 12, 0\]') ''

# profile: round avatar (pane 396, ring 400); the name field keeps its stock lines (user, 2026-11-09: without
# them the pencil floated at the right edge)
foreach ($n in 'P_Image','P_BtnShdw','P_BtnImageBaseInv','P_BtnDecideKey','P_BtnTouch') { Check "avatar $n round" ((Usd 'MypBtnUserIcon' $n) -match 'S_RoundRadius=\[198\.0\]') '' }
foreach ($n in 'P_InnerCursor','N_BtnFocusKey') { Check "avatar $n round" ((Usd 'MypBtnUserIcon' $n) -match 'S_RoundRadius=\[200\.0\]') '' }
foreach ($n in 'L_Line_03','L_Line_04','L_Line_05') { $p = Pane $new 'MypMyStatus' $n; Check "name field line $n kept" ($p.Visible -and $p.ScaleX -eq 1 -and $p.ScaleY -eq 1) "visible=$($p.Visible) scale=$($p.ScaleX),$($p.ScaleY)" }
# buttons (BtnLineNml, e.g. Link Nintendo Account): filled #1C1C1E 86% card, no outline, radius 14; the card's
# holder N_BtnLine drawn first (PullFrontPanes), behind the label (round 6 drew it over the text and dimmed it)
$order = @([PaneDump.Dumper]::Flatten($new['blyt/BtnLineNml.bflyt'], $new, 0) | Where-Object { $_.Name -in 'N_BtnLine','N_BtnBase','N_BtnCnt' } | ForEach-Object Name)
Check 'button card drawn behind the label' ($order.Count -eq 3 -and $order[0] -eq 'N_BtnLine') "order: $($order -join ', ')"
$u = Usd 'BtnLineNml' 'P_BtnLine'
Check 'button card: palette and border off, radius 14' ($u -match 'C_W=\[0, 0, 0, 0\]' -and $u -match 'S_BorderColorSelect0=\[0\]' -and $u -match 'S_BorderColor0=\[0\.0, 0\.0, 0\.0, 0\.0\]' -and $u -match 'S_RoundRadius=\[14\.0\]') $u.Trim()
Material "button card $(RoleRgba 'card')" 'BtnLineNml' 'P_BtnLine' (RoleRgba 'card') (RoleRgba 'card')
foreach ($n in 'P_BtnBase','P_BtnBaseInv','P_BtnDecideKey','P_BtnTouch','N_BtnFocusKey') { Check "button $n radius 14" ((Usd 'BtnLineNml' $n) -match 'S_RoundRadius=\[14\.0\]') '' }

# page: separators calibrated grey (stock 27% pane alpha), badge red, friend code secondary,
# Play Activity row focus plate the card (the focus anim's 220 = 86%)
Material "separator grey $(RoleRgba 'separator-line')" 'Line_Root' 'P_Line' (RoleRgba 'separator-line-clear') (RoleRgba 'separator-line'); PaletteOff 'Line_Root' 'P_Line'
$want = RoleRgba 'red'
$p = Pane $new 'IconNew' 'P_Base_00'; Check "badge $want" ($p.VertexColors[0] -eq $want -and $p.MatBack -eq '#FFFFFFFF') "$($p.VertexColors -join ' ') white=$($p.MatBack)"
PaletteOff 'IconNew' 'P_Base_00'
$want = RoleRgba 'secondary'
$p = Pane $new 'MypMyStatus' 'T_MyCode'; Check "friend code $want" ($p.FontTop -eq $want -and $p.FontBottom -eq $want) "$($p.FontTop) $($p.FontBottom)"
PaletteOff 'MypMyStatus' 'T_MyCode'
Material "activity row plate $(RoleRgba 'card-opaque')" 'MypBtnGame' 'P_BtnBase' (RoleRgba 'card-opaque-clear') (RoleRgba 'card-opaque'); PaletteOff 'MypBtnGame' 'P_BtnBase'

Check-FrozenAlpha @('BaseBg_In','BaseBg_Out','BgNml_In','BgNml_Out')
Check-BgPaneAdded
# tap highlights: every touch plate blue, palette off, rounded (the page's own footer is in the applet's
# common.szs, which themes can't reach, so its Back/OK keep the stock box)
Check-TouchPlates 'src/themes/user/layout.json'
# every pane that took the system accent (palette 18, mint) or the colour drawn on it (20): #0A84FF, #54A9FF text and
# icons beside their labels, white on the blue ("New" badges, check marks, the centre-icon button's label)
Check-Accent 'src/themes/user/layout.json'
# everything else still on a system palette slot with a known role: the theme's colours (Basic White leaves it alone)
Check-Lock 'src/themes/user/layout.json'
Finish
