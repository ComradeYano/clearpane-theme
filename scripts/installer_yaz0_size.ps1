# What NXThemes Installer's own Yaz0 compressor makes of an archive: its size and, with -List, its SHA-256. The console
# recompresses every theme part it writes (Clearpane every archive), so a file built on the PC has the same content there
# under another size; the same predicted size or hash means the same content, for files that can't be read back (the HOME
# Menu holds ResidentMenu.szs open) and for whole installs (scripts/clearpane_check.py compares the console's install
# record). Checked 2026-11-11: predicted = console size for all 8 part archives, 7 of them also read back.
#
# The compressor is SwitchThemesNX SarcLib/Yaz0.cpp at level 3, as NxEntry.cpp SarcPack calls it: nearest candidate
# first, a strictly longer match wins, the candidate at exactly the maximum distance is never examined, output padded to
# 4 bytes. Since 2026-12-23 it finds matches through a table of three-byte hashes, as Clearpane's ClearpaneYaz0.cpp does
# (same bytes, much sooner; the fork's Linux tests compare that one with Yaz0.cpp).
#
# Usage: powershell -File scripts/installer_yaz0_size.ps1 -Tree build/bundle/Clearpane-SD [-Inventory build/bundle/console-inventory.json] [-Only <path under the tree>]
#   With -Only, prints just the predicted size of that one file.
#        powershell -File scripts/installer_yaz0_size.ps1 -List <file.json>
#   The list holds {"key", "file", "align"} objects (align: the archive's Yaz0 alignment field, scripts/patchset.py);
#   prints "<size> <sha256> <key>" for each.
param(
  [string]$Tree,
  [string]$Inventory,
  [string]$Only,
  [string]$List
)
$ErrorActionPreference = 'Stop'
if (-not ('Yaz0Installer' -as [type])) {
  Add-Type -TypeDefinition @'
using System;
using System.IO;
using System.Security.Cryptography;
using System.Threading.Tasks;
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
    const int MaxLength = 0x111, HashBits = 15, Ring = 2048; // Ring: a power of two past the farthest match
    static uint Hash(byte[] d, int p) {
        uint v = ((uint)d[p] << 16) | ((uint)d[p + 1] << 8) | d[p + 2];
        return unchecked(v * 2654435761u) >> (32 - HashBits);
    }
    public static byte[] Compress(byte[] d, int align) {
        int maxBack = (int)(0x10e0 * (3 / 9.0) - 0x0e0), length = d.Length;
        byte[] o = new byte[16 + length + length / 8 + 8];
        o[0] = (byte)'Y'; o[1] = (byte)'a'; o[2] = (byte)'z'; o[3] = (byte)'0';
        for (int i = 0; i < 4; i++) { o[4 + i] = (byte)(length >> (24 - 8 * i)); o[8 + i] = (byte)(align >> (24 - 8 * i)); }
        int n = 16, pos = 0, known = 0;              // positions below `known` are in the chains
        int[] last = new int[1 << HashBits];         // the latest position with this hash
        int[] before = new int[Ring];                // the one before it, by position
        for (int i = 0; i < last.Length; i++) last[i] = -1;
        for (int i = 0; i < Ring; i++) before[i] = -1;
        while (pos < length) {
            int header = n++, bits = 0, count = 0;
            for (; count < 8 && pos < length; count++) {
                for (; known < pos; known++) {
                    if (known + 2 >= length) continue;
                    uint h = Hash(d, known);
                    before[known % Ring] = last[h];
                    last[h] = known;
                }
                int most = Math.Min(length - pos, MaxLength), best = 2, back = 0;
                if (most > 2) {
                    int stop = pos - Math.Min(pos, maxBack);
                    for (int q = last[Hash(d, pos)]; q > stop; q = before[q % Ring]) {
                        if (d[q + best] != d[pos + best]) continue; // it can't be longer than the best one
                        int m = 0;
                        while (m < most && d[q + m] == d[pos + m]) m++;
                        if (m <= best) continue;
                        best = m;
                        back = pos - q;
                        if (m == most) break;
                    }
                }
                bits <<= 1;
                if (back == 0) { o[n++] = d[pos++]; bits |= 1; continue; }
                if (best >= 0x12) {
                    o[n++] = (byte)((back - 1) >> 8);
                    o[n++] = (byte)(back - 1);
                    o[n++] = (byte)(best - 0x12);
                } else {
                    o[n++] = (byte)(((back - 1) >> 8) | ((best - 2) << 4));
                    o[n++] = (byte)(back - 1);
                }
                pos += best;
            }
            o[header] = (byte)(bits << (8 - count));
        }
        while (n % 4 != 0) o[n++] = 0;
        Array.Resize(ref o, n);
        return o;
    }
    public static int CompressedSize(byte[] data) { return Compress(data, 0).Length; }
    // "<size> <sha256>" of each file as the console writes it, side by side
    public static string[] Describe(string[] files, int[] aligns) {
        string[] r = new string[files.Length];
        Parallel.For(0, files.Length, i => {
            byte[] o = Compress(Decompress(File.ReadAllBytes(files[i])), aligns[i]);
            using (SHA256 sha = SHA256.Create())
                r[i] = o.Length + " " + BitConverter.ToString(sha.ComputeHash(o)).Replace("-", "").ToLowerInvariant();
        });
        return r;
    }
}
'@
}
if ($List) {
  $items = @(Get-Content $List -Raw | ConvertFrom-Json | ForEach-Object { $_ })
  $lines = [Yaz0Installer]::Describe([string[]]@($items | ForEach-Object { $_.file }), [int[]]@($items | ForEach-Object { $_.align }))
  for ($i = 0; $i -lt $items.Count; $i++) { '{0} {1}' -f $lines[$i], $items[$i].key }
  return
}
if (-not $Tree) { throw 'give -Tree or -List (see the top of this file)' }
$base = (Resolve-Path $Tree).Path
if ($Only) {
  $bytes = [IO.File]::ReadAllBytes((Join-Path $base $Only))
  [Yaz0Installer]::CompressedSize([Yaz0Installer]::Decompress($bytes))
  return
}
$inv = $null
if ($Inventory) { $inv = Get-Content $Inventory -Raw | ConvertFrom-Json }
foreach ($f in Get-ChildItem $base -Recurse -Filter *.szs | Sort-Object FullName) {
  $rel = $f.FullName.Substring($base.Length).Replace('\', '/')
  $bytes = [IO.File]::ReadAllBytes($f.FullName)
  $pred = [Yaz0Installer]::CompressedSize([Yaz0Installer]::Decompress($bytes))
  $line = '{0,-62} file {1,8}  installer {2,8}' -f $rel.TrimStart('/'), $bytes.Length, $pred
  if ($inv) {
    $c = $inv.$rel
    # theme parts are recompressed by the installer; app files are copied over FTP as they are
    $line += $(if ($null -eq $c) { '  (not on the console)' } elseif ($c -eq $bytes.Length) { "  console $c = this file (copied as is)" }
               elseif ($c -eq $pred) { "  console $c = installer's compression" } else { "  console $c  DIFFERENT" })
  }
  $line
}
