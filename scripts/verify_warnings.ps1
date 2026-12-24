# Reads the patched warning-screen archive (build/out/applets/010000000000100C/Curtain.szs, the overlay applet's) back
# and checks every change in src/themes/warnings/ (Curtain.json, .parts.json, .textures.json) landed, per
# design/proposals/CurtainLowBattery.html + CurtainVR.html (approved 2026-11-10; the high-temperature screen stays
# stock), and that nothing else in the archive changed. Exits 1 on any failure.
# Usage: powershell -File scripts/verify_warnings.ps1
. (Join-Path $PSScriptRoot 'verify_overlay_common.ps1')

Write-Host "== Curtain.szs"
[PaneDump.Dumper]::ChildFromParentPoint = $true   # screen boxes as the console places them
Open-Applet 'Curtain.szs'

# battery depleted: the charge bar in the tokens' red (stock #FF0000), Nintendo's battery outline as it is
Material "battery charge bar $(RoleRgba 'red')" 'CtnCntLowBattery' 'P_BatteryRest' '#00000000' (RoleRgba 'red')
Material 'battery outline stock white' 'CtnCntLowBattery' 'P_Battery' '#00000000' '#FFFFFFFF'
# VR exit: the separator under the text in the theme's grey, #545458 at 65% (stock white)
Material 'VR separator #545458 at 65%' 'CtnCntTakeOff' 'P_Line' '#00000000' '#545458A6'

# Close button: P_BtnFrame over the rounded mask (OvlBtnFrame^s replaced, coordinates 0-2 as stock) is the card,
# #2D3038 at 90%; the second frame hidden, its material the tap plate's #0974E0; the tap plate drawn with it
SizeIs 'CtnBtnNml' 'P_BtnFrame' 162 52
Material 'Close card #2D3038' 'CtnBtnNml' 'P_BtnFrame' '#2D303800' '#2D3038FF'
$p = Pane $script:new 'CtnBtnNml' 'P_BtnFrame'
Check 'Close card at 90%: vertex alpha 230, pane alpha 255, shown' ((@($p.VertexColors) -join ',') -eq '#FFFFFFE6,#FFFFFFE6,#FFFFFFE6,#FFFFFFE6' -and $p.Alpha -eq 255 -and $p.EffVisible) "$($p.VertexColors -join ',') alpha=$($p.Alpha) visible=$($p.EffVisible)"
Hidden 'CtnBtnNml' 'P_BtnFrameBold'
Material "tap plate material (P_BtnFrameBold) $(RoleRgba 'accent-fill')" 'CtnBtnNml' 'P_BtnFrameBold' (RoleRgba 'accent-fill-clear') (RoleRgba 'accent-fill')
$p = Pane $script:new 'CtnBtnNml' 'P_BtnTouch'; Check 'tap plate drawn with the rounded mask material' ($p.Material -eq 'P_BtnFrameBold') "material=$($p.Material)"
Material 'Close label white, outline colour black' 'CtnBtnNml' 'T_00' '#00000000' '#FFFFFFFF'
TextColour 'CtnBtnNml' 'T_00' '#FFFFFFFF'
PartsCheck 'src/themes/warnings/Curtain.parts.json' 2
MasksCheck 'src/themes/warnings/Curtain.textures.json' 1
# the tap plate (touch_patch.py): #0974E0 with the palette off (here through P_BtnFrameBold's material)
Check-TouchPlates 'src/themes/warnings/Curtain.json'
NoDarkAdditive
OnlyChanged @('blyt/CtnCntLowBattery.bflyt', 'blyt/CtnBtnNml.bflyt', 'blyt/CtnCntTakeOff.bflyt', 'timg/__Combined.bntx')
Finish
