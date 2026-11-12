# Predicts the size NXThemes Installer's own Yaz0 compressor gives an archive: decompresses each .szs, recompresses
# it with a C# port of SwitchThemesNX SarcLib/Yaz0.cpp (level 3, as NxEntry.cpp SarcPack calls it: nearest candidate
# first, a strictly longer match wins, the candidate at exactly the maximum distance is never examined, output padded to
# 4 bytes) and prints the size, next to the console's size when an inventory (scripts/console_inventory.py --json) is
# given. The console's installer recompresses every theme part it writes, so a part built by NxThemeTool on the PC
# (same content, other compressor) has another size there; the same predicted size means the same content, for files
# that can't be read back (the HOME Menu holds ResidentMenu.szs open). Checked 2026-11-11: predicted = console size for
# all 8 part archives, 7 of them also read back with the same content.
# Usage: powershell -File scripts/installer_yaz0_size.ps1 -Tree build/bundle/Clearpane-SD [-Inventory build/bundle/console-inventory.json] [-Only <path under the tree>]
# With -Only, prints just the predicted size of that one file.
param(
  [Parameter(Mandatory = $true)][string]$Tree,
  [string]$Inventory,
  [string]$Only
)
$ErrorActionPreference = 'Stop'
if (-not ('Yaz0Installer' -as [type])) {
  Add-Type -TypeDefinition @'
using System;
public static class Yaz0Installer {
    public static byte[] Decompress(byte[] d) {
        int leng = (d[4] << 24) | (d[5] << 16) | (d[6] << 8) | d[7];
        byte[] r = new byte[leng];
        int offs = 16, dst = 0;
        while (true) {
            byte h = d[offs++];
            for (int i = 0; i < 8; i++) {
                if ((h & 0x80) != 0) r[dst++] = d[offs++];
                else {
                    byte b = d[offs++];
                    int back = (((b & 0xF) << 8) | d[offs++]) + 1;
                    int n = (b >> 4) + 2;
                    if (n == 2) n = d[offs++] + 0x12;
                    for (int j = 0; j < n; j++) { r[dst] = r[dst - back]; dst++; }
                }
                if (dst >= leng) return r;
                h <<= 1;
            }
        }
    }
    static int At(byte[] d, int i) { return i < d.Length ? d[i] : -1; }
    public static int CompressedSize(byte[] data, int level) {
        level = Math.Min(Math.Max(level, 1), 9);
        int maxBackLevel = (int)(0x10e0 * (level / 9.0) - 0x0e0);
        int length = data.Length, dst = 16, offs = 0;
        while (true) {
            dst++;
            for (int i = 0; i < 8; i++) {
                int nr = 2;
                if (offs != 0) {
                    int maxnum = Math.Min(length - offs, 0x111);
                    int lo = offs - Math.Min(offs, maxBackLevel);
                    for (int p = offs - 1; p > lo; p--) {
                        // past the end (last two bytes) a match can only give a literal, as in the C++ code
                        if (data[p] == data[offs] && At(data, p + 1) == At(data, offs + 1) && At(data, p + 2) == At(data, offs + 2)) {
                            int t = 3;
                            while (t < maxnum && data[p + t] == data[offs + t]) t++;
                            if (t > nr) {
                                if (offs + t > length) { nr = length - offs; break; }
                                nr = t;
                                if (nr == maxnum) break;
                            }
                        }
                    }
                }
                if (nr > 2) { offs += nr; dst += nr >= 0x12 ? 3 : 2; } else { dst++; offs++; }
                if (offs >= length) break;
            }
            if (offs >= length) break;
        }
        while (dst % 4 != 0) dst++;
        return dst;
    }
}
'@
}
$base = (Resolve-Path $Tree).Path
if ($Only) {
  $bytes = [IO.File]::ReadAllBytes((Join-Path $base $Only))
  [Yaz0Installer]::CompressedSize([Yaz0Installer]::Decompress($bytes), 3)
  return
}
$inv = $null
if ($Inventory) { $inv = Get-Content $Inventory -Raw | ConvertFrom-Json }
foreach ($f in Get-ChildItem $base -Recurse -Filter *.szs | Sort-Object FullName) {
  $rel = $f.FullName.Substring($base.Length).Replace('\', '/')
  $bytes = [IO.File]::ReadAllBytes($f.FullName)
  $pred = [Yaz0Installer]::CompressedSize([Yaz0Installer]::Decompress($bytes), 3)
  $line = '{0,-62} file {1,8}  installer {2,8}' -f $rel.TrimStart('/'), $bytes.Length, $pred
  if ($inv) {
    $c = $inv.$rel
    # theme parts are recompressed by the installer; app files are copied over FTP as they are
    $line += $(if ($null -eq $c) { '  (not on the console)' } elseif ($c -eq $bytes.Length) { "  console $c = this file (copied as is)" }
               elseif ($c -eq $pred) { "  console $c = installer's compression" } else { "  console $c  DIFFERENT" })
  }
  $line
}
