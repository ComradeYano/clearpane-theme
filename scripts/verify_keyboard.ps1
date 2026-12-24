# Reads the patched software keyboard (library applet 0100000000001008; build/out/applets/0100000000001008/: Swkbd.szs
# the frame, Qwerty / Sign / Numeric / 50on.szs the key sets, common.szs footer and ring) back and checks that
# src/themes/keyboard/ landed, per design/proposals/Keyboard.html (approved 2026-11-11): glass panel, rounded keys
# (letters and Space white 14%, function keys 6%, OK #0A84FF), blue ring, caret and input-mode label, secondary
# underline and counter, console icon off. Light (build/light/out/..., stage 5): colours by role (design/roles.json):
# letter keys opaque white, function keys #ACB3BC, black labels, #1C1C1E glyphs and badges, OK the accent fill with a
# white label; the input area keeps dark's colours (it sits on the keyboard's own dark dim in both styles). Exits 1 on
# any failure.
# Usage: powershell -File scripts/verify_keyboard.ps1
. (Join-Path $PSScriptRoot 'verify_overlay_common.ps1')
$tid = '0100000000001008'
$src = 'src/themes/keyboard'

function AlphaIs($file, $pane, $a) { $p = Pane $script:new $file $pane; Check "$file $pane pane alpha $a" ($p.Alpha -eq $a) "alpha=$($p.Alpha)" }
function RadiusIs($file, $pane, $r) { $u = Usd $file $pane; Check "$file $pane radius $r" ($u -match "S_RoundRadius=\[$r\.0\]") $u.Trim() }
function BorderOff($file, $pane) {
  $u = Usd $file $pane
  Check "$file $pane border off" ($u -match 'S_BorderColorSelect0=\[0\]' -and $u -match 'S_BorderColor0=\[0\.0, 0\.0, 0\.0, 0\.0\]') $u.Trim()
}
function Gone($file, $pane) { $p = Pane $script:new $file $pane; Check "$file $pane not drawn" ($p.ScaleX -eq 0 -and $p.ScaleY -eq 0) "visible=$($p.Visible) scale=$($p.ScaleX),$($p.ScaleY)" }
function Has($file) { $script:new.ContainsKey("blyt/$file.bflyt") }
# the files an archive changed are layouts plus the listed animations: no texture, no other animation
function OnlyLayouts($anims = @()) {
  $got = @(& $py -I (Join-Path $root 'scripts/sarc_changed.py') $script:stockSzs $script:szs)
  $odd = @($got | Where-Object { $_ -notmatch '^blyt/' -and $_ -notin $anims })
  Check "$(Split-Path $script:szs -Leaf): only layouts$(if ($anims.Count) { ' and ' + ($anims -join ', ') }) changed" ($LASTEXITCODE -eq 0 -and $odd.Count -eq 0 -and $got.Count -ge 1) "$($got.Count) changed; unexpected: $($odd -join ',')"
}
# a key's fill: palette off, rounded 10, the material colour and pane alpha given
function Fill($file, $pane, $white, $alpha) {
  PaletteOff $file $pane; RadiusIs $file $pane 10
  Material "$file $pane $white" $file $pane '#00000000' $white; AlphaIs $file $pane $alpha
}
# decide flash and tap plate share the key's corners; the ring hugs it at 14
function KeyShape($file) {
  RadiusIs $file 'P_BtnDecideKey' 10; RadiusIs $file 'P_BtnTouch' 10; RadiusIs $file 'N_BtnFocusKey' 14
}

# the key pop-up (hold a key: its accented letters): an opaque card in the letter keys' colour (#474C52, measured on the
# console), rounded 14, its tail the same colour, shadow kept; the focused option a blue (#0A84FF) rounded fill, the
# ring hidden inside the pop-up (it would overlap the neighbouring options), tap plate and decide flash rounded 10
# light: the key labels black, glyphs and badges #1C1C1E (Keys.json's light-only materials); dark: the stock white
function LightMat($file, $pane, $role, $darkBlack, $darkWhite) {
  if ($light) { Material "$file $pane $(RoleRgba $role)" $file $pane (RoleRgba "$role-clear") (RoleRgba $role) }
  else { Material "$file $pane stock" $file $pane $darkBlack $darkWhite }
}
$la = Role 'kbd-letter-alpha'; $fa = Role 'kbd-function-alpha'; $fk = RoleRgba 'kbd-function-key'

function Check-Balloon($balloon) {
  # the base samples White1x1_64 and the tip BalloonTip_64 (grey 64): they draw 25% of the way from the material's black
  # to its white. Light: both points the pop-up colour, pale blue #CEE4FC (console 2026-11-16: black stock point, a
  # #404040 pop-up; UI review 2026-12-23: white didn't stand out from the white keys), the tip's black point at alpha 0:
  # its shape is in the texture's alpha, and an opaque black point drew the square around it. Dark keeps 1.0.0's black
  # point (its pop-up draws near black)
  foreach ($p in 'P_BalloonBase', 'P_Tri') {
    $black = if (-not $light) { '#00000000' } elseif ($p -eq 'P_Tri') { RoleRgba 'kbd-popup-clear' } else { RoleRgba 'kbd-popup' }
    $u = Usd $balloon $p; Check "$balloon $p palette off" ($u -match 'C_W=\[0, 0, 0, 0\]' -and $u -match 'C_B=\[0, 0, 0, 0\]') $u.Trim()
    Material "$balloon $p $black / $(RoleRgba 'kbd-popup')" $balloon $p $black (RoleRgba 'kbd-popup')
  }
  RadiusIs $balloon 'P_BalloonBase' 14
  PaletteOff 'SwkbdBtnBalloon2' 'P_BtnBase'; RadiusIs 'SwkbdBtnBalloon2' 'P_BtnBase' 10
  Material "pop-up focused option $(RoleRgba 'accent-button')" 'SwkbdBtnBalloon2' 'P_BtnBase' '#00000000' (RoleRgba 'accent-button')
  RadiusIs 'SwkbdBtnBalloon2' 'P_BtnTouch' 10; RadiusIs 'SwkbdBtnBalloon2' 'P_BtnDecideKey' 10
  Gone 'SwkbdBtnBalloon2' 'N_BtnFocusKey'
}

function Check-KeySet($archive) {
  Write-Host "== $archive"
  Open-Applet $archive
  if (Has 'SwkbdBtn_Root') {
    Fill 'SwkbdBtn_Root' 'P_BtnBase' '#FFFFFFFF' $la; Gone 'SwkbdBtn_Root' 'P_BtnFocus'; KeyShape 'SwkbdBtn_Root'
    LightMat 'SwkbdBtn_Root' 'T_00' 'label' '#00000000' '#FFFFFFFF'
  }
  if (Has 'SwkbdBtnOptRpt') {
    Fill 'SwkbdBtnOptRpt' 'P_BtnBase' '#FFFFFFFF' $la; Gone 'SwkbdBtnOptRpt' 'P_BtnFocus'; KeyShape 'SwkbdBtnOptRpt'
    foreach ($p in 'P_Dummy', 'T_00', 'T_Key') { PaletteOff 'SwkbdBtnOptRpt' $p }
    LightMat 'SwkbdBtnOptRpt' 'T_00' 'label' '#00000000' '#FFFFFFFF'; LightMat 'SwkbdBtnOptRpt' 'T_Key' 'glyph' '#00000000' '#FFFFFFFF'; LightMat 'SwkbdBtnOptRpt' 'P_Dummy' 'glyph' '#00000000' '#FFFFFFFF'
  }
  if (Has 'SwkbdBtnBS') {
    Fill 'SwkbdBtnBS' 'P_BtnBase' $fk $fa; BorderOff 'SwkbdBtnBS' 'P_BtnBase'
    Fill 'SwkbdBtnBS' 'P_BtnBaseInv' $fk $fa; KeyShape 'SwkbdBtnBS'
    foreach ($p in 'P_00', 'T_00', 'T_Key') { PaletteOff 'SwkbdBtnBS' $p }
    LightMat 'SwkbdBtnBS' 'P_00' 'glyph' '#00000032' '#FFFFFFE6'; LightMat 'SwkbdBtnBS' 'T_00' 'label' '#00000000' '#FFFFFFFF'; LightMat 'SwkbdBtnBS' 'T_Key' 'glyph' '#00000000' '#FFFFFFFF'
  }
  if (Has 'SwkbdBtnEnter') {
    Fill 'SwkbdBtnEnter' 'P_BtnBase_00' (RoleRgba 'accent-button') 255; BorderOff 'SwkbdBtnEnter' 'P_BtnBase_00'
    Fill 'SwkbdBtnEnter' 'P_BtnBase_01' $fk $fa; BorderOff 'SwkbdBtnEnter' 'P_BtnBase_01'
    Fill 'SwkbdBtnEnter' 'P_BtnBaseInv' $fk $fa; Gone 'SwkbdBtnEnter' 'P_BtnFocus'; KeyShape 'SwkbdBtnEnter'
    # the OK label on the accent fill white in both styles; the other state's label (on a function-key fill) as the key labels
    foreach ($p in 'T_00', 'T_Key_00') { PaletteOff 'SwkbdBtnEnter' $p; Material "OK $p white" 'SwkbdBtnEnter' $p '#00000000' '#FFFFFFFF' }
    PaletteOff 'SwkbdBtnEnter' 'T_01'; LightMat 'SwkbdBtnEnter' 'T_01' 'label' '#00000000' '#FFFFFFFF'
    PaletteOff 'SwkbdBtnEnter' 'T_Key_01'; LightMat 'SwkbdBtnEnter' 'T_Key_01' 'glyph' '#00000000' '#FFFFFFFF'
  }
  if (Has 'SwkbdBtnOptNml') {
    Fill 'SwkbdBtnOptNml' 'P_BtnBase' $fk $fa; Gone 'SwkbdBtnOptNml' 'P_BtnFocus'; KeyShape 'SwkbdBtnOptNml'
    foreach ($p in 'P_Image', 'T_00', 'T_01', 'T_02') { PaletteOff 'SwkbdBtnOptNml' $p }
    LightMat 'SwkbdBtnOptNml' 'P_Image' 'glyph' '#00000032' '#FFFFFFFF'; foreach ($p in 'T_00', 'T_01', 'T_02') { LightMat 'SwkbdBtnOptNml' $p 'label' '#00000000' '#FFFFFFFF' }
  }
  if (Has 'SwkbdBtnOptCheck') {
    Fill 'SwkbdBtnOptCheck' 'P_BtnBase' $fk $fa; Gone 'SwkbdBtnOptCheck' 'P_BtnFocus'; KeyShape 'SwkbdBtnOptCheck'
    # the selected input mode (stock slot 77, the mint) #54A9FF, the others keep slot 71 (white)
    $u = Usd 'SwkbdBtnOptCheck' 'T_00'; Check 'input-mode label: selected state off the palette, other on 71' ($u -match 'C_W=\[0, 71, 0, 0\]') $u.Trim()
    Material "selected input mode $(RoleRgba 'kbd-mode-label')" 'SwkbdBtnOptCheck' 'T_00' '#00000000' (RoleRgba 'kbd-mode-label')
    PaletteOff 'SwkbdBtnOptCheck' 'P_Active_00'; Material "input-mode underline $(RoleRgba 'accent')" 'SwkbdBtnOptCheck' 'P_Active_00' '#00000000' (RoleRgba 'accent')
  }
  if (Has 'SwkbdBtnShift') {
    Fill 'SwkbdBtnShift' 'P_BtnBase' $fk $fa; Gone 'SwkbdBtnShift' 'P_BtnFocus'; KeyShape 'SwkbdBtnShift'
    PaletteOff 'SwkbdBtnShift' 'P_GlowOn'; BorderOff 'SwkbdBtnShift' 'P_GlowOn'; Material "caps lock dot $(RoleRgba 'accent')" 'SwkbdBtnShift' 'P_GlowOn' '#00000000' (RoleRgba 'accent')
    foreach ($p in 'P_ShiftOn', 'P_ShiftOff') { PaletteOff 'SwkbdBtnShift' $p; LightMat 'SwkbdBtnShift' $p 'glyph' '#00000032' '#FFFFFFDC' }
  }
  if (Has 'SwkbdBaseKeytopQwerty') { foreach ($n in 'N_Line_00', 'N_Line_01', 'N_Line_02') { Gone 'SwkbdBaseKeytopQwerty' $n } }
  Check-Cursor
  PartsCheck "$src/$([IO.Path]::GetFileNameWithoutExtension($archive)).parts.json" 5
  # (no accent check here: the key sets have no slot 18 / 20 panes, accent_patch.py check reports "0 of 0" as a
  # failure; their mint is slot 77, which Keys.json and the palette lock take care of)
  Check-TouchPlates "$src/Keys.json"; Check-Lock "$src/Keys.json"
  OnlyLayouts
}

# the frame: glass panel (#2D3038 at 92%) from y 320 to the bottom, its shadows gone; text field, caret, counter
Write-Host '== Swkbd.szs'
Open-Applet 'Swkbd.szs'
foreach ($p in 'P_BaseD', 'P_BaseU', 'P_BaseF', 'P_BaseDMargin', 'P_InlineMarginBtm') { PaletteOff 'SwkbdBgKeytop' $p; Material "panel $p $(RoleRgba 'kbd-tray')" 'SwkbdBgKeytop' $p '#00000000' (RoleRgba 'kbd-tray') }
foreach ($p in 'N_Shdw', 'P_FShdwU', 'P_FShdwL', 'P_FShdwR', 'P_FShdwD', 'P_InlineMarginBtmShdwL', 'P_InlineMarginBtmShdwR', 'P_InlineMarginBtmD') { Gone 'SwkbdBgKeytop' $p }
Material "underline $(RoleRgba 'kbd-input-line')" 'SwkbdBaseTextAreaLine' 'P_Line' '#00000000' (RoleRgba 'kbd-input-line')
Material "multi-line box $(RoleRgba 'kbd-input-card')" 'SwkbdBaseTextAreaMulti' 'P_Frame' '#00000000' (RoleRgba 'kbd-input-card')
RadiusIs 'SwkbdBaseTextAreaMulti' 'P_Frame' 14
$u = Usd 'SwkbdBaseTextAreaMulti' 'P_Frame'; Check 'multi-line box outline off' ($u -match 'S_BorderColor0=\[0\.0, 0\.0, 0\.0, 0\.0\]') $u.Trim()
$u = Usd 'SwkbdCaret' 'P_Cursor'; Check 'caret palette off' ($u -match 'C_W=\[0, 0, 0, 0\]' -and $u -match 'C_B=\[0, 0, 0, 0\]') $u.Trim()
Material "caret $(RoleRgba 'accent')" 'SwkbdCaret' 'P_Cursor' '#00000000' (RoleRgba 'accent')
Material "counter $(RoleRgba 'kbd-counter')" 'SwkbdCounter' 'T_TextLimit' '#FFFFFF00' (RoleRgba 'kbd-counter')
$ca = Role 'kbd-counter-alpha'
AlphaIs 'SwkbdCounter' 'N_Root' $ca
KeysAre 'SwkbdCounter_Limit' 'pane' 'N_Root' 'FLVC' 'alpha' @($ca, $ca, 255)
Check-Balloon 'SwkbdBalloonInline'
Check-Cursor
PartsCheck "$src/Swkbd.parts.json" 1
Check-TouchPlates "$src/Swkbd.json"; Check-Accent "$src/Swkbd.json"; Check-Lock "$src/Swkbd.json"
OnlyLayouts @('anim/SwkbdCounter_Limit.bflan')

foreach ($a in 'Qwerty.szs', 'Sign.szs', 'Numeric.szs', '50on.szs') { Check-KeySet $a }

# footer: lines and console icon off, head spacer 6 (as the other screens); the backdrop (blur, BgNml, fader) stock
Write-Host '== common.szs'
Open-Applet 'common.szs'
foreach ($n in 'L_Line_00', 'L_Line_01', 'L_Line_02') { Gone 'FooterAll' $n }
Hidden 'FooterAll' 'L_Ctrl'
SizeIs 'FooterBtn' 'N_HeadPadding' 6 6
Check-Balloon 'SwkbdBalloon2'
Check-Cursor
Check-TouchPlates "$src/common.json"; Check-Accent "$src/common.json"; Check-Lock "$src/common.json"
$changed = @(& $py -I (Join-Path $root 'scripts/sarc_changed.py') $script:stockSzs $script:szs)
$kept = @('blyt/BaseBlurBg.bflyt', 'blyt/BlurBg.bflyt', 'blyt/BgNml.bflyt', 'blyt/BgMask.bflyt', 'blyt/SystemAppletFader.bflyt')
Check 'backdrop layouts stock (blur, BgNml, mask, fader)' (@($changed | Where-Object { $_ -in $kept }).Count -eq 0) ($changed -join ',')
OnlyLayouts
Finish
