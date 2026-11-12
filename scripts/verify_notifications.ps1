# Reads the patched pop-up notification archive (build/out/applets/010000000000100C/OverlayNotification.szs, the
# overlay applet's) back and checks every change in src/themes/notifications/ (OverlayNotification.json, .anims.json,
# .parts.json) landed, per design/proposals/Notification.html + NotificationVolume.html (approved 2026-11-10, every
# popup at 90%), and that nothing else in the archive changed. Exits 1 on any failure.
# Usage: powershell -File scripts/verify_notifications.ps1
. (Join-Path $PSScriptRoot 'verify_overlay_common.ps1')

Write-Host "== OverlayNotification.szs"
# Screen boxes as the console places them: children count from their parent's position point, not its box centre
# (PaneDump's default). Here that matters: N_Pos and N_Base have origin left and are 30 wide, so the box-centre reading
# put everything 30 px too far right (round 1 landed at x -14 on the console, phone photo 2026-11-10).
[PaneDump.Dumper]::ChildFromParentPoint = $true
Open-Applet 'OverlayNotification.szs'
$glass = '#FFFFFFE6,#FFFFFFE6,#FFFFFFE6,#FFFFFFE6'
$slate = @('#2D303800', '#2D3038FF')
# frame: N_Base 16 right and 16 down, so the card sits at x 16-436, y 16-103 (stock box x 0-420, y 0-87: flush with the
# top-left corner); the content follows (N_Content's centre (226, 58), stock (210, 42))
Check-Transform 'card moved 16 right, 16 down' 'OvnBaseNml' 'N_Base' 16 -16 1 1
$s = Pane $script:old 'OvnBaseNml' 'P_Base'; Check 'stock box at x 0-420, y 0-87 (console placement)' ($s.AbsX -eq 0 -and $s.AbsY -eq 0 -and $s.AbsW -eq 420 -and $s.AbsH -eq 87) "abs=$($s.AbsX),$($s.AbsY) $($s.AbsW)x$($s.AbsH)"
$c = Pane $script:new 'OvnBaseNml' 'N_Content'; Check 'content centre (226, 58)' ($c.AbsX + $c.AbsW / 2 -eq 226 -and $c.AbsY + $c.AbsH / 2 -eq 58) "centre=$($c.AbsX + $c.AbsW / 2),$($c.AbsY + $c.AbsH / 2)"
# five pieces at rest (the 420 state), seams on whole pixels: corners 29 px wide, split at y 60
$pieces = [ordered]@{
  'P_LineL' = @(16, 16, 29, 44, 'top-left corner'); 'P_LineD' = @(16, 60, 29, 43, 'bottom-left corner')
  'P_LineU' = @(45, 16, 362, 86, 'middle'); 'P_LineR' = @(407, 16, 29, 44, 'top-right corner'); 'P_Base' = @(407, 60, 29, 43, 'bottom-right corner')
}
foreach ($n in $pieces.Keys) {
  $w = $pieces[$n]; $p = Pane $script:new 'OvnBaseNml' $n
  Check "$($w[4]) $n at x $($w[0]), y $($w[1]), $($w[2])x$($w[3])" ($p.AbsX -eq $w[0] -and $p.AbsY -eq $w[1] -and $p.AbsW -eq $w[2] -and $p.AbsH -eq $w[3] -and $p.EffVisible) "abs=$($p.AbsX),$($p.AbsY) $($p.AbsW)x$($p.AbsH) visible=$($p.EffVisible)"
  Check "$n at 90%: vertex alpha 230, pane alpha 255" (($p.VertexColors -join ',') -eq $glass -and $p.Alpha -eq 255) "$($p.VertexColors -join ',') alpha=$($p.Alpha)"
  Check "$n glass #2D3038" ($p.MatFore -eq $slate[0] -and $p.MatBack -eq $slate[1]) "material $($p.Material) black=$($p.MatFore) white=$($p.MatBack)"
}
$b = Pane $script:new 'OvnBaseNml' 'P_Base'; Check 'bottom-right corner draws with P_LineR''s material' ($b.Material -eq 'P_LineR') "material=$($b.Material)"
$u = Usd 'OvnBaseNml' 'P_Base'; Check 'P_Base user data S_Type renamed X_Type' ($u -match 'X_Type=\[1\]' -and $u -notmatch 'S_Type') $u.Trim()
$t = Pane $script:new 'OvnBaseNml' 'P_BaseInvitation'; Check 'invite tab scale 0' ($t.ScaleX -eq 0 -and $t.ScaleY -eq 0) "scale=$($t.ScaleX),$($t.ScaleY)"
# states: 420 / 328 / invite; the right-hand pieces follow the right edge, the middle spans between the corners
KeysAre 'OvnBaseNml_BaseSize' 'pane' 'P_LineU' 'FLPA' 8 @(362, 362, 270, 270, 362)
KeysAre 'OvnBaseNml_BaseSize' 'pane' 'P_LineD' 'FLPA' 8 29
KeysAre 'OvnBaseNml_BaseSize' 'pane' 'P_Base' 'FLPA' 0 @(405.5, 405.5, 313.5, 313.5, 405.5)
KeysAre 'OvnBaseNml_BaseSize' 'pane' 'P_Base' 'FLPA' 8 29
KeysAre 'OvnBaseNml_BaseSize' 'pane' 'P_LineR' 'FLPA' 0 @(92, 92, 0, 0, 92)
KeysAre 'OvnBaseNml_BaseSize' 'pane' 'N_Content' 'FLPA' 0 @(210, 210, 160, 160, 210)
KeysAre 'OvnBaseNml_Style' 'pane' 'N_LineRSvPos' 'FLPA' 0 299
foreach ($n in 'N_LineLSvPos', 'N_LineUSvPos', 'N_LineDSvPos') { KeysAre 'OvnBaseNml_Style' 'pane' $n 'FLPA' 0 0 }
Check-Transform 'right holder 29 px left' 'OvnBaseNml' 'N_LineRSvPos' 299 -44 1 1
PartsCheck 'src/themes/notifications/OverlayNotification.parts.json' 13

# volume bar: black track off, fill #0A84FF over the Quick Settings track colour (69,71,79); muted keys stay grey
foreach ($n in 'P_MaterBaseL', 'P_MaterBaseR') { Hidden 'OvnVolume' $n }
foreach ($n in 'P_MaterL', 'P_MaterR') {
  Material "volume ${n}: rest (69,71,79), fill #0A84FF" 'OvnVolume' $n '#45474F00' '#0A84FFFF'
  KeysAre 'OvnVolume_Pict' 'mat' $n 'FLMC' 4 @(150, 150, 10)
  KeysAre 'OvnVolume_Pict' 'mat' $n 'FLMC' 5 @(150, 150, 132)
  KeysAre 'OvnVolume_Pict' 'mat' $n 'FLMC' 6 @(150, 150, 255)
}
# friends: 'Online' and its lamp in the tokens green #30D158 (glyph outline colour black as stock)
Material "friend 'Online' #30D158" 'OvnFriend' 'T_02' '#00000000' '#30D158FF'
Material 'online lamp #30D158' 'OvnFriend' 'P_OnlineLamp' '#00000000' '#30D158FF'
KeysAre 'OvnFriend_Attention' 'mat' 'P_OnlineLamp' 'FLMC' 4 @(173, 48)
KeysAre 'OvnFriend_Attention' 'mat' 'P_OnlineLamp' 'FLMC' 5 @(173, 209)
KeysAre 'OvnFriend_Attention' 'mat' 'P_OnlineLamp' 'FLMC' 6 @(173, 88)
Material "invite 'Online' #30D158" 'OvnFriendInvitation' 'T_02' '#00000000' '#30D158FF'
# HOME icon on the invite / hearing-protection / Platinum Points pop-ups: white disc, house #0A84FF (was #002DB4)
foreach ($l in 'OvnFriendInvitation', 'OvnHearingProtection', 'OvnLhubPoint') { Material "$l HOME icon house #0A84FF" $l 'P_Home' '#0A84FF00' '#FFFFFFFF' }
# no tap plates here (touch_patch.py plans none: the pop-ups take no touch), so no Check-TouchPlates
OnlyChanged @('blyt/OvnBaseNml.bflyt', 'blyt/OvnVolume.bflyt', 'blyt/OvnFriend.bflyt', 'blyt/OvnFriendInvitation.bflyt',
  'blyt/OvnHearingProtection.bflyt', 'blyt/OvnLhubPoint.bflyt', 'anim/OvnBaseNml_BaseSize.bflan', 'anim/OvnBaseNml_Style.bflan',
  'anim/OvnVolume_Pict.bflan', 'anim/OvnFriend_Attention.bflan')
Finish
