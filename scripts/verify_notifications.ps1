# Reads the patched pop-up notification archive (build/out/applets/010000000000100C/OverlayNotification.szs, the
# overlay applet's) back and checks every change in src/themes/notifications/ (OverlayNotification.json, .anims.json,
# .parts.json) landed, per design/proposals/Notification.html + NotificationVolume.html (approved 2026-11-10, every
# popup at 90%), and that nothing else in the archive changed. Light (build/light/out/..., stage 4): colours by role,
# the card white at 90%, every text black and every glyph icon #1C1C1E with the outline colour invisible white (the
# full-colour controller and points icons, game icons, avatars and the capture stay as they are). Exits 1 on any failure.
# Usage: powershell -File scripts/verify_notifications.ps1
. (Join-Path $PSScriptRoot 'verify_overlay_common.ps1')

Write-Host "== OverlayNotification.szs"
# Screen boxes as the console places them: children count from their parent's position point, not its box centre
# (PaneDump's default). Here that matters: N_Pos and N_Base have origin left and are 30 wide, so the box-centre reading
# put everything 30 px too far right (round 1 landed at x -14 on the console, phone photo 2026-11-10).
[PaneDump.Dumper]::ChildFromParentPoint = $true
Open-Applet 'OverlayNotification.szs'
$glass = '#FFFFFFE6,#FFFFFFE6,#FFFFFFE6,#FFFFFFE6'
$slate = @((RoleRgba 'popup-opaque-clear'), (RoleRgba 'popup-opaque'))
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
  Check "$n glass $($slate[1])" ($p.MatFore -eq $slate[0] -and $p.MatBack -eq $slate[1]) "material $($p.Material) black=$($p.MatFore) white=$($p.MatBack)"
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
# light adds 25 blend edits: every pop-up text but the volume's drew additively (add(srcA, 1)), so black showed as
# light edges (console 2026-11-22); they take the ordinary blend add(srcA, 1-srcA)
PartsCheck 'src/themes/notifications/OverlayNotification.parts.json' $(if ($light) { 38 } else { 13 })
NoDarkAdditive

# volume bar: fill #0A84FF; the stock black track shown at the bar's 138x12 in #5A5D67 / #C7C7CC (UI review 2026-12-23;
# 1.0.0's dark hid it, light had #E5E5EA). The bar's empty part is transparent (its material alpha), so
# volume-track-clear never shows and without the track there is no empty part (console 2026-11-16)
foreach ($n in 'P_MaterBaseL', 'P_MaterBaseR') {
  $p = Pane $script:new 'OvnVolume' $n
  Check "OvnVolume $n shown 138x12" ($p.Visible -and $p.ScaleX -eq 1 -and $p.ScaleY -eq 1 -and [math]::Abs($p.Width - 138) -lt 0.01 -and [math]::Abs($p.Height - 12) -lt 0.01) "visible=$($p.Visible) scale=$($p.ScaleX),$($p.ScaleY) size=$($p.Width)x$($p.Height)"
  Material "volume track ${n} $(RoleRgba 'volume-track')" 'OvnVolume' $n (RoleRgba 'volume-track-clear') (RoleRgba 'volume-track')
}
foreach ($n in 'P_MaterL', 'P_MaterR') {
  Material "volume ${n}: rest $(RoleRgba 'volume-track-clear'), fill $(RoleRgba 'accent')" 'OvnVolume' $n (RoleRgba 'volume-track-clear') (RoleRgba 'accent')
  $a = RoleRgba 'accent'; $rgb = @([Convert]::ToInt32($a.Substring(1, 2), 16), [Convert]::ToInt32($a.Substring(3, 2), 16), [Convert]::ToInt32($a.Substring(5, 2), 16))
  foreach ($k in 0, 1, 2) { KeysAre 'OvnVolume_Pict' 'mat' $n 'FLMC' (4 + $k) @(150, 150, $rgb[$k]) }
}
# friends: 'Online' and its lamp in the tokens green #30D158 (glyph outline colour black as stock); light: the text
# black like every pop-up text (user 2026-11-22; light's green #34C759 reads 2.2:1 on the white card), the lamp green
$g = RoleRgba 'green'; $grgb = @([Convert]::ToInt32($g.Substring(1, 2), 16), [Convert]::ToInt32($g.Substring(3, 2), 16), [Convert]::ToInt32($g.Substring(5, 2), 16))
if (-not $light) { Material "friend 'Online' $g" 'OvnFriend' 'T_02' (RoleRgba 'green-outline') $g }
Material "online lamp $g" 'OvnFriend' 'P_OnlineLamp' '#00000000' $g
foreach ($k in 0, 1, 2) { KeysAre 'OvnFriend_Attention' 'mat' 'P_OnlineLamp' 'FLMC' (4 + $k) @(173, $grgb[$k]) }
if (-not $light) { Material "invite 'Online' $g" 'OvnFriendInvitation' 'T_02' (RoleRgba 'green-outline') $g }
# HOME icon on the invite / hearing-protection / Platinum Points pop-ups: white disc, house #0A84FF (was #002DB4)
foreach ($l in 'OvnFriendInvitation', 'OvnHearingProtection', 'OvnLhubPoint') { Material "$l HOME icon: disc $(RoleRgba 'ovl-glyph'), house $(RoleRgba 'ovl-glyph-clear')" $l 'P_Home' (RoleRgba 'ovl-glyph-clear') (RoleRgba 'ovl-glyph') }
# light: the content layouts' texts and glyph icons on the white card
$lightPanes = [ordered]@{
  'AlarmBell' = @('P_Bell:glyph', 'P_Mark_00:glyph', 'P_Mark_01:glyph'); 'OvnAdvice' = @('T_00:label', 'P_Ico:glyph'); 'OvnAlarm' = @('T_Time:label', 'P_Bell:glyph')
  'OvnApp' = @('T_00:label', 'T_01:label', 'P_IcoNotice:glyph'); 'OvnBatteryConsole' = @('P_Ico00:glyph', 'T_00:label')
  'OvnBatteryState' = @('P_Charging:glyph', 'P_Err:glyph')
  'OvnCapture' = @('P_Shot:glyph', 'P_IcoX_00:glyph', 'P_IcoX_01:glyph', 'T_00:label', 'T_01:label', 'T_02:label'); 'OvnController' = @('P_CtrlUnknown:glyph', 'T_00:label')
  'OvnFriend' = @('T_00:label', 'T_01:label', 'T_02:label'); 'OvnFriendInvitation' = @('T_01:label', 'T_02:label'); 'OvnHearingProtection' = @('P_Pic:glyph', 'T_00:label'); 'OvnHome' = @('P_Ico:glyph', 'T_00:label')
  'OvnIndi' = @('P_Invalid_00:glyph', 'P_Invalid_01:glyph', 'P_Invalid_02:glyph', 'P_Invalid_03:glyph'); 'OvnLhubPoint' = @('T_00:label')
  'OvnMovie' = @('P_Shot:glyph', 'P_IcoX_00:glyph', 'P_IconMovie:glyph', 'T_00:label', 'T_01:label', 'T_02:label', 'T_03:label'); 'OvnPlayTimer' = @('T_00:label', 'P_Ico:glyph')
  'OvnVoicechat' = @('P_Phone:glyph', 'T_00:label', 'T_01:label', 'T_02:label', 'P_pict_00:glyph', 'P_pict_01:glyph', 'P_pict_02:glyph', 'P_pict_03:glyph')
  'OvnVolume' = @('P_PicActive:glyph', 'P_PictMute:glyph', 'P_00:glyph', 'T_Device:label'); 'WaiticonSOvl' = @('P_Wait:glyph') }
if ($light) {
  foreach ($l in $lightPanes.Keys) { foreach ($e in $lightPanes[$l]) { $pn, $role = $e -split ':'; Check-MaterialCopies $l $pn 'overlay-text-outline' $role } }
  # the battery pop-up's blink keys its outline colour: light blinks #1C1C1E to a light grey
  foreach ($k in 4, 5) { KeysAre 'OvnBatteryConsole_Blink' 'mat' 'P_Ico00' 'FLMC' $k @(28, 28, 160) }; KeysAre 'OvnBatteryConsole_Blink' 'mat' 'P_Ico00' 'FLMC' 6 @(30, 30, 165)
}
# no tap plates here (touch_patch.py plans none: the pop-ups take no touch), so no Check-TouchPlates
OnlyChanged @('blyt/OvnBaseNml.bflyt', 'blyt/OvnVolume.bflyt', 'blyt/OvnFriend.bflyt', 'blyt/OvnFriendInvitation.bflyt',
  'blyt/OvnHearingProtection.bflyt', 'blyt/OvnLhubPoint.bflyt', 'anim/OvnBaseNml_BaseSize.bflan', 'anim/OvnBaseNml_Style.bflan',
  'anim/OvnVolume_Pict.bflan', 'anim/OvnFriend_Attention.bflan'
  $(if ($light) { $lightPanes.Keys | Where-Object { $_ -notin 'OvnFriend', 'OvnFriendInvitation', 'OvnHearingProtection', 'OvnLhubPoint', 'OvnVolume' } | ForEach-Object { "blyt/$_.bflyt" }; 'anim/OvnBatteryConsole_Blink.bflan' }))
Finish
