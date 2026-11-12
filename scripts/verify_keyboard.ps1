# Reads the patched software keyboard (library applet 0100000000001008; build/out/applets/0100000000001008/: Swkbd.szs
# the frame, Qwerty / Sign / Numeric / 50on.szs the key sets, common.szs footer and ring) back and checks that
# src/themes/keyboard/ landed, per design/proposals/Keyboard.html (approved 2026-11-11): glass panel, rounded keys
# (letters and Space white 14%, function keys 6%, OK #0A84FF), blue ring, caret and input-mode label, secondary
# underline and counter, console icon off. Exits 1 on any failure.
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
function Check-Balloon($balloon) {
  foreach ($p in 'P_BalloonBase', 'P_Tri') {
    $u = Usd $balloon $p; Check "$balloon $p palette off" ($u -match 'C_W=\[0, 0, 0, 0\]' -and $u -match 'C_B=\[0, 0, 0, 0\]') $u.Trim()
    Material "$balloon $p key colour #474C52" $balloon $p '#00000000' '#474C52FF'
  }
  RadiusIs $balloon 'P_BalloonBase' 14
  PaletteOff 'SwkbdBtnBalloon2' 'P_BtnBase'; RadiusIs 'SwkbdBtnBalloon2' 'P_BtnBase' 10
  Material 'pop-up focused option #0A84FF' 'SwkbdBtnBalloon2' 'P_BtnBase' '#00000000' '#0A84FFFF'
  RadiusIs 'SwkbdBtnBalloon2' 'P_BtnTouch' 10; RadiusIs 'SwkbdBtnBalloon2' 'P_BtnDecideKey' 10
  Gone 'SwkbdBtnBalloon2' 'N_BtnFocusKey'
}

function Check-KeySet($archive) {
  Write-Host "== $archive"
  Open-Applet $archive
  if (Has 'SwkbdBtn_Root') {
    Fill 'SwkbdBtn_Root' 'P_BtnBase' '#FFFFFFFF' 36; Gone 'SwkbdBtn_Root' 'P_BtnFocus'; KeyShape 'SwkbdBtn_Root'
  }
  if (Has 'SwkbdBtnOptRpt') {
    Fill 'SwkbdBtnOptRpt' 'P_BtnBase' '#FFFFFFFF' 36; Gone 'SwkbdBtnOptRpt' 'P_BtnFocus'; KeyShape 'SwkbdBtnOptRpt'
    foreach ($p in 'P_Dummy', 'T_00', 'T_Key') { PaletteOff 'SwkbdBtnOptRpt' $p }
  }
  if (Has 'SwkbdBtnBS') {
    Fill 'SwkbdBtnBS' 'P_BtnBase' '#FFFFFFFF' 15; BorderOff 'SwkbdBtnBS' 'P_BtnBase'
    Fill 'SwkbdBtnBS' 'P_BtnBaseInv' '#FFFFFFFF' 15; KeyShape 'SwkbdBtnBS'
    foreach ($p in 'P_00', 'T_00', 'T_Key') { PaletteOff 'SwkbdBtnBS' $p }
    Material 'backspace glyph white (90%)' 'SwkbdBtnBS' 'P_00' '#00000032' '#FFFFFFE6'
  }
  if (Has 'SwkbdBtnEnter') {
    Fill 'SwkbdBtnEnter' 'P_BtnBase_00' '#0A84FFFF' 255; BorderOff 'SwkbdBtnEnter' 'P_BtnBase_00'
    Fill 'SwkbdBtnEnter' 'P_BtnBase_01' '#FFFFFFFF' 15; BorderOff 'SwkbdBtnEnter' 'P_BtnBase_01'
    Fill 'SwkbdBtnEnter' 'P_BtnBaseInv' '#FFFFFFFF' 15; Gone 'SwkbdBtnEnter' 'P_BtnFocus'; KeyShape 'SwkbdBtnEnter'
    foreach ($p in 'T_00', 'T_01', 'T_Key_00', 'T_Key_01') { PaletteOff 'SwkbdBtnEnter' $p; Material "OK $p white" 'SwkbdBtnEnter' $p '#00000000' '#FFFFFFFF' }
  }
  if (Has 'SwkbdBtnOptNml') {
    Fill 'SwkbdBtnOptNml' 'P_BtnBase' '#FFFFFFFF' 15; Gone 'SwkbdBtnOptNml' 'P_BtnFocus'; KeyShape 'SwkbdBtnOptNml'
    foreach ($p in 'P_Image', 'T_00', 'T_01', 'T_02') { PaletteOff 'SwkbdBtnOptNml' $p }
  }
  if (Has 'SwkbdBtnOptCheck') {
    Fill 'SwkbdBtnOptCheck' 'P_BtnBase' '#FFFFFFFF' 15; Gone 'SwkbdBtnOptCheck' 'P_BtnFocus'; KeyShape 'SwkbdBtnOptCheck'
    # the selected input mode (stock slot 77, the mint) #54A9FF, the others keep slot 71 (white)
    $u = Usd 'SwkbdBtnOptCheck' 'T_00'; Check 'input-mode label: selected state off the palette, other on 71' ($u -match 'C_W=\[0, 71, 0, 0\]') $u.Trim()
    Material 'selected input mode #54A9FF' 'SwkbdBtnOptCheck' 'T_00' '#00000000' '#54A9FFFF'
    PaletteOff 'SwkbdBtnOptCheck' 'P_Active_00'; Material 'input-mode underline #0A84FF' 'SwkbdBtnOptCheck' 'P_Active_00' '#00000000' '#0A84FFFF'
  }
  if (Has 'SwkbdBtnShift') {
    Fill 'SwkbdBtnShift' 'P_BtnBase' '#FFFFFFFF' 15; Gone 'SwkbdBtnShift' 'P_BtnFocus'; KeyShape 'SwkbdBtnShift'
    PaletteOff 'SwkbdBtnShift' 'P_GlowOn'; BorderOff 'SwkbdBtnShift' 'P_GlowOn'; Material 'caps lock dot #0A84FF' 'SwkbdBtnShift' 'P_GlowOn' '#00000000' '#0A84FFFF'
    foreach ($p in 'P_ShiftOn', 'P_ShiftOff') { PaletteOff 'SwkbdBtnShift' $p }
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
foreach ($p in 'P_BaseD', 'P_BaseU', 'P_BaseF', 'P_BaseDMargin', 'P_InlineMarginBtm') { PaletteOff 'SwkbdBgKeytop' $p; Material "panel $p glass #2D3038 92%" 'SwkbdBgKeytop' $p '#00000000' '#2D3038EB' }
foreach ($p in 'N_Shdw', 'P_FShdwU', 'P_FShdwL', 'P_FShdwR', 'P_FShdwD', 'P_InlineMarginBtmShdwL', 'P_InlineMarginBtmShdwR', 'P_InlineMarginBtmD') { Gone 'SwkbdBgKeytop' $p }
Material 'underline #EBEBF5 60%' 'SwkbdBaseTextAreaLine' 'P_Line' '#00000000' '#EBEBF599'
Material 'multi-line box #1C1C1E 86%' 'SwkbdBaseTextAreaMulti' 'P_Frame' '#00000000' '#1C1C1EDB'
RadiusIs 'SwkbdBaseTextAreaMulti' 'P_Frame' 14
$u = Usd 'SwkbdBaseTextAreaMulti' 'P_Frame'; Check 'multi-line box outline off' ($u -match 'S_BorderColor0=\[0\.0, 0\.0, 0\.0, 0\.0\]') $u.Trim()
$u = Usd 'SwkbdCaret' 'P_Cursor'; Check 'caret palette off' ($u -match 'C_W=\[0, 0, 0, 0\]' -and $u -match 'C_B=\[0, 0, 0, 0\]') $u.Trim()
Material 'caret #0A84FF' 'SwkbdCaret' 'P_Cursor' '#00000000' '#0A84FFFF'
Material 'counter #EBEBF5' 'SwkbdCounter' 'T_TextLimit' '#FFFFFF00' '#EBEBF5FF'
AlphaIs 'SwkbdCounter' 'N_Root' 153
KeysAre 'SwkbdCounter_Limit' 'pane' 'N_Root' 'FLVC' 'alpha' @(153, 153, 255)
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
