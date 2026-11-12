// Reads Switch HOME Menu .szs files (Yaz0 > SARC > BFLYT) and lists every pane with its
// absolute screen rectangle (1280x720, top-left origin). Field offsets follow
// SwitchThemesCommon (tools/SwitchThemeInjector). Written in C# 5 so Windows PowerShell's
// Add-Type can compile it without a .NET SDK. Rotation is recorded but not applied to rects.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;

namespace PaneDump
{
    public class Pane
    {
        public string Name, Type, Parent, Layout, Part, Material, Text, UserInfo;
        public bool Visible, InfluenceAlpha;
        public int Alpha, Depth, Order, OriginByte;
        public string OriginX, OriginY, ParentOriginX, ParentOriginY;
        public float PosX, PosY, PosZ, RotZ, ScaleX, ScaleY, Width, Height;
        public float AbsX, AbsY, AbsW, AbsH;     // screen space, top-left origin
        public float AccScaleX, AccScaleY, CenterX, CenterY; // layout space, centre origin, y up
        public float PointX, PointY;             // layout space: the pane's position point (where its origin sits)
        public bool EffVisible;                  // false if this pane or any parent is hidden / zero-scale
        public string[] VertexColors;            // pic1: TL TR BL BR
        public string FontTop, FontBottom;       // txt1
        public string MatFore, MatBack;
        public List<Pane> Children = new List<Pane>();
    }

    public class Layout
    {
        public string FileName;
        public uint Version;
        public List<string> Textures = new List<string>();
        public List<string> MatNames = new List<string>();
        public List<string> MatFore = new List<string>();
        public List<string> MatBack = new List<string>();
        public Pane Root;
        public Dictionary<string, List<string>> Groups = new Dictionary<string, List<string>>();
    }

    public static class Dumper
    {
        // Bit order of the origin byte: X origin in bits 0-1, Y in 2-3, parent X in 4-5, parent Y in 6-7.
        // SwitchThemesCommon's Pan1Pane reads it the other way round; on fw 21.0.0 that puts 34 of 81
        // full-screen panes off-screen, while this order leaves only 13, all deliberately oversized
        // (masks, hit boxes, footer bleed). Set false to reproduce SwitchThemesCommon's reading.
        public static bool OriginLowBitsFirst = true;
        // Where a child's position counts from. false (default, as before): the centre of the parent's box. true: the
        // parent's own position point, which is what the console draws. The two differ only under a parent whose origin
        // isn't its centre: OvnBaseNml's N_Pos and N_Base (origin left, 30 wide) put the pop-up 30 px further left than
        // the box-centre reading (phone photo 2026-11-10), and Settings' nav holders (origin top) count their rows from
        // the holder's top. Off by default so the other verify scripts keep the numbers they were written against.
        public static bool ChildFromParentPoint = false;
        static readonly string[] OX = { "center", "left", "right", "?" };
        static readonly string[] OY = { "center", "top", "bottom", "?" };

        public static byte[] Yaz0(byte[] src)
        {
            if (src.Length < 16 || src[0] != 'Y' || src[1] != 'a' || src[2] != 'z' || src[3] != '0') return src;
            int size = (src[4] << 24) | (src[5] << 16) | (src[6] << 8) | src[7];
            byte[] dst = new byte[size];
            int s = 16, d = 0;
            while (d < size)
            {
                byte code = src[s++];
                for (int i = 0; i < 8 && d < size; i++, code <<= 1)
                {
                    if ((code & 0x80) != 0) { dst[d++] = src[s++]; continue; }
                    int b1 = src[s++], b2 = src[s++];
                    int dist = ((b1 & 0x0F) << 8) | b2;
                    int copy = d - dist - 1;
                    int n = b1 >> 4;
                    if (n == 0) n = src[s++] + 0x12; else n += 2;
                    for (int k = 0; k < n; k++) dst[d++] = dst[copy++];
                }
            }
            return dst;
        }

        static ushort U16(byte[] b, int o) { return BitConverter.ToUInt16(b, o); }
        static uint U32(byte[] b, int o) { return BitConverter.ToUInt32(b, o); }
        static float F32(byte[] b, int o) { return BitConverter.ToSingle(b, o); }
        static string FixStr(byte[] b, int o, int max)
        {
            int e = o; while (e < o + max && e < b.Length && b[e] != 0) e++;
            return Encoding.ASCII.GetString(b, o, e - o);
        }
        static string Rgba(byte[] b, int o)
        {
            return string.Format("#{0:X2}{1:X2}{2:X2}{3:X2}", b[o], b[o + 1], b[o + 2], b[o + 3]);
        }

        public static Dictionary<string, byte[]> Sarc(byte[] d)
        {
            var res = new Dictionary<string, byte[]>();
            if (Encoding.ASCII.GetString(d, 0, 4) != "SARC") throw new Exception("not SARC");
            if (U16(d, 6) != 0xFEFF) throw new Exception("big-endian SARC not supported");
            uint dataStart = U32(d, 0x0C);
            int sfat = 0x14;
            int count = U16(d, sfat + 6);
            int nodes = sfat + 0x0C;
            int sfnt = nodes + count * 0x10;
            int names = sfnt + 8;
            for (int i = 0; i < count; i++)
            {
                int n = nodes + i * 0x10;
                uint attr = U32(d, n + 4);
                uint start = U32(d, n + 8), end = U32(d, n + 12);
                string name = ((attr >> 24) == 1)
                    ? FixStr(d, names + (int)(attr & 0xFFFF) * 4, 256)
                    : U32(d, n).ToString("X8");
                byte[] f = new byte[end - start];
                Buffer.BlockCopy(d, (int)(dataStart + start), f, 0, f.Length);
                res[name] = f;
            }
            return res;
        }

        public static Layout ParseLayout(string fileName, byte[] d)
        {
            if (Encoding.ASCII.GetString(d, 0, 4) != "FLYT") throw new Exception("not FLYT: " + fileName);
            var lyt = new Layout { FileName = fileName, Version = U32(d, 8) };
            int sections = U16(d, 0x10);
            int pos = U16(d, 6); // header size
            Pane last = null, parent = null;
            var stack = new Stack<Pane>();
            int order = 0;
            var grpStack = new Stack<string>();
            for (int i = 0; i < sections && pos + 8 <= d.Length; i++)
            {
                string magic = Encoding.ASCII.GetString(d, pos, 4);
                int size = (int)U32(d, pos + 4);
                int b = pos + 8; // body
                switch (magic)
                {
                    case "txl1":
                    {
                        int n = U16(d, b);
                        for (int k = 0; k < n; k++)
                            lyt.Textures.Add(FixStr(d, b + 4 + (int)U32(d, b + 4 + k * 4), 256));
                        break;
                    }
                    case "mat1":
                    {
                        int n = U16(d, b);
                        for (int k = 0; k < n; k++)
                        {
                            int m = pos + (int)U32(d, b + 4 + k * 4);
                            lyt.MatNames.Add(FixStr(d, m, 28));
                            int c = lyt.Version >= 0x08000000 ? m + 28 + 8 : m + 28;
                            lyt.MatFore.Add(Rgba(d, c));
                            lyt.MatBack.Add(Rgba(d, c + 4));
                        }
                        break;
                    }
                    case "pan1": case "pic1": case "txt1": case "wnd1": case "prt1": case "bnd1": case "scr1": case "ali1":
                    {
                        var p = ReadPane(lyt, magic, d, b, pos, size);
                        p.Order = order++;
                        if (parent != null) { p.Parent = parent.Name; parent.Children.Add(p); }
                        else if (lyt.Root == null) lyt.Root = p;
                        last = p;
                        break;
                    }
                    case "pas1": if (last != null) { stack.Push(parent); parent = last; } break;
                    case "pae1": parent = stack.Count > 0 ? stack.Pop() : null; break;
                    case "grp1":
                    {
                        string gname = FixStr(d, b, 0x21);
                        int n = U16(d, b + 0x22);
                        var list = new List<string>();
                        for (int k = 0; k < n; k++) list.Add(FixStr(d, b + 0x24 + k * 0x18, 0x18));
                        lyt.Groups[gname] = list;
                        break;
                    }
                }
                pos += size;
            }
            return lyt;
        }

        static Pane ReadPane(Layout lyt, string magic, byte[] d, int b, int sectionStart, int sectionSize)
        {
            byte f1 = d[b], f2 = d[b + 1];
            var p = new Pane
            {
                Type = magic, Layout = lyt.FileName,
                Visible = (f1 & 1) != 0, InfluenceAlpha = (f1 & 2) != 0,
                OriginX = OX[OriginLowBitsFirst ? f2 & 3 : (f2 >> 6) & 3],
                OriginY = OY[OriginLowBitsFirst ? (f2 >> 2) & 3 : (f2 >> 4) & 3],
                ParentOriginX = OX[OriginLowBitsFirst ? (f2 >> 4) & 3 : (f2 >> 2) & 3],
                ParentOriginY = OY[OriginLowBitsFirst ? (f2 >> 6) & 3 : f2 & 3],
                Alpha = d[b + 2], OriginByte = f2,
                Name = FixStr(d, b + 4, 0x18),
                UserInfo = FixStr(d, b + 0x1C, 8),
                PosX = F32(d, b + 0x24), PosY = F32(d, b + 0x28), PosZ = F32(d, b + 0x2C),
                RotZ = F32(d, b + 0x38),
                ScaleX = F32(d, b + 0x3C), ScaleY = F32(d, b + 0x40),
                Width = F32(d, b + 0x44), Height = F32(d, b + 0x48),
            };
            int x = b + 0x4C; // = 0x54 - 8
            int end = sectionStart + sectionSize;
            if (magic == "pic1" && x + 18 <= end)
            {
                p.VertexColors = new[] { Rgba(d, x), Rgba(d, x + 4), Rgba(d, x + 8), Rgba(d, x + 12) };
                SetMat(lyt, p, U16(d, x + 16));
            }
            else if (magic == "txt1" && x + 0x1C <= end)
            {
                int len = U16(d, x);
                SetMat(lyt, p, U16(d, x + 4));
                uint textOff = U32(d, x + 0x10);
                p.FontTop = Rgba(d, x + 0x14);
                p.FontBottom = Rgba(d, x + 0x18);
                if (textOff != 0 && len > 0)
                {
                    int t = sectionStart + (int)textOff;
                    if (t + len <= end) p.Text = Encoding.Unicode.GetString(d, t, len).TrimEnd('\0');
                }
            }
            else if (magic == "wnd1" && x + 0x1C <= end)
            {
                // wnd1: inflation(4x s16), frameSize(2x u16), frameCount u8, flag u8, pad u16,
                // contentOffset u32, frameOffsetTable u32; content: 4 vertex colors, material u16
                uint contentOff = U32(d, x + 0x10);
                int c = sectionStart + (int)contentOff;
                if (c + 18 <= end)
                {
                    p.VertexColors = new[] { Rgba(d, c), Rgba(d, c + 4), Rgba(d, c + 8), Rgba(d, c + 12) };
                    SetMat(lyt, p, U16(d, c + 16));
                }
            }
            else if (magic == "prt1" && x + 12 <= end)
            {
                uint n = U32(d, x);
                int nameAt = x + 12 + (int)n * 0x28;
                if (lyt.Version >= 0x08000000 && nameAt < end) p.Part = FixStr(d, nameAt, 0x18);
            }
            return p;
        }

        static void SetMat(Layout lyt, Pane p, int idx)
        {
            if (idx < lyt.MatNames.Count)
            {
                p.Material = lyt.MatNames[idx];
                p.MatFore = lyt.MatFore[idx];
                p.MatBack = lyt.MatBack[idx];
            }
        }

        // Walks the tree and fills absolute rects. Part panes pull in their part layout's children.
        public static List<Pane> Flatten(Layout lyt, Dictionary<string, Layout> all, int maxPartDepth)
        {
            var outList = new List<Pane>();
            if (lyt.Root == null) return outList;
            var root = lyt.Root;
            root.AccScaleX = root.ScaleX; root.AccScaleY = root.ScaleY;
            root.CenterX = 0; root.CenterY = 0;
            Place(root, null, true);
            Walk(root, 0, outList, all, maxPartDepth, "");
            return outList;
        }

        static void Place(Pane p, Pane parent, bool parentVisible)
        {
            float ax = 0, ay = 0, psx = 1, psy = 1;
            if (parent != null)
            {
                psx = parent.AccScaleX; psy = parent.AccScaleY;
                float pw = parent.Width * psx, ph = parent.Height * psy;
                float bx = ChildFromParentPoint ? parent.PointX : parent.CenterX;
                float by = ChildFromParentPoint ? parent.PointY : parent.CenterY;
                ax = bx + (p.ParentOriginX == "left" ? -pw / 2 : p.ParentOriginX == "right" ? pw / 2 : 0);
                ay = by + (p.ParentOriginY == "top" ? ph / 2 : p.ParentOriginY == "bottom" ? -ph / 2 : 0);
            }
            p.AccScaleX = psx * p.ScaleX; p.AccScaleY = psy * p.ScaleY;
            float w = p.Width * p.AccScaleX, h = p.Height * p.AccScaleY;
            float px = ax + p.PosX * psx, py = ay + p.PosY * psy;
            p.PointX = px; p.PointY = py;
            p.CenterX = px + (p.OriginX == "left" ? w / 2 : p.OriginX == "right" ? -w / 2 : 0);
            p.CenterY = py + (p.OriginY == "top" ? -h / 2 : p.OriginY == "bottom" ? h / 2 : 0);
            p.AbsW = Math.Abs(w); p.AbsH = Math.Abs(h);
            p.AbsX = 640 + p.CenterX - p.AbsW / 2;
            p.AbsY = 360 - p.CenterY - p.AbsH / 2;
            p.EffVisible = parentVisible && p.Visible && p.ScaleX != 0 && p.ScaleY != 0;
        }

        static void Walk(Pane p, int depth, List<Pane> outList, Dictionary<string, Layout> all, int partDepth, string prefix)
        {
            p.Depth = depth;
            if (prefix.Length > 0 && !p.Name.StartsWith(prefix)) p.Name = prefix + p.Name;
            outList.Add(p);
            foreach (var c in p.Children)
            {
                Place(c, p, p.EffVisible);
                Walk(c, depth + 1, outList, all, partDepth, prefix);
            }
            if (p.Type == "prt1" && p.Part != null && partDepth > 0)
            {
                Layout sub;
                if (all.TryGetValue("blyt/" + p.Part + ".bflyt", out sub) && sub.Root != null)
                {
                    // Re-parse so each part instance gets its own pane objects.
                    var copy = sub; // part trees are re-placed per instance below
                    foreach (var c in CloneTree(copy.Root).Children)
                    {
                        Place(c, p, p.EffVisible);
                        Walk(c, depth + 1, outList, all, partDepth - 1, p.Name + "/");
                    }
                }
            }
        }

        static Pane CloneTree(Pane p)
        {
            var c = (Pane)p.GetType().GetMethod("MemberwiseClone", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic).Invoke(p, null);
            c.Children = new List<Pane>();
            foreach (var ch in p.Children) { var cc = CloneTree(ch); cc.Parent = c.Name; c.Children.Add(cc); }
            return c;
        }

        static string J(string s)
        {
            if (s == null) return "null";
            var sb = new StringBuilder("\"");
            foreach (char ch in s)
            {
                if (ch == '"' || ch == '\\') sb.Append('\\').Append(ch);
                else if (ch < 0x20) sb.AppendFormat("\\u{0:x4}", (int)ch);
                else sb.Append(ch);
            }
            return sb.Append('"').ToString();
        }
        static string N(float f) { return Math.Round(f, 2).ToString(CultureInfo.InvariantCulture); }

        public static string ToJson(string szs, Layout lyt, List<Pane> panes)
        {
            var sb = new StringBuilder();
            sb.Append("{\n  \"szs\": ").Append(J(szs)).Append(",\n  \"layout\": ").Append(J(lyt.FileName));
            sb.Append(",\n  \"bflytVersion\": ").Append(J("0x" + lyt.Version.ToString("X8")));
            sb.Append(",\n  \"coords\": \"abs = screen px, top-left origin, 1280x720; pos/size = raw layout values\"");
            sb.Append(",\n  \"panes\": [\n");
            for (int i = 0; i < panes.Count; i++)
            {
                var p = panes[i];
                sb.Append("    {\"name\": ").Append(J(p.Name)).Append(", \"type\": ").Append(J(p.Type))
                  .Append(", \"parent\": ").Append(J(p.Parent)).Append(", \"depth\": ").Append(p.Depth)
                  .Append(", \"visible\": ").Append(p.Visible ? "true" : "false")
                  .Append(", \"effVisible\": ").Append(p.EffVisible ? "true" : "false")
                  .Append(", \"alpha\": ").Append(p.Alpha)
                  .Append(", \"abs\": [").Append(N(p.AbsX)).Append(", ").Append(N(p.AbsY)).Append(", ").Append(N(p.AbsW)).Append(", ").Append(N(p.AbsH)).Append("]")
                  .Append(", \"pos\": [").Append(N(p.PosX)).Append(", ").Append(N(p.PosY)).Append("]")
                  .Append(", \"size\": [").Append(N(p.Width)).Append(", ").Append(N(p.Height)).Append("]")
                  .Append(", \"scale\": [").Append(N(p.ScaleX)).Append(", ").Append(N(p.ScaleY)).Append("]");
                if (p.RotZ != 0) sb.Append(", \"rotZ\": ").Append(N(p.RotZ));
                sb.Append(", \"origin\": ").Append(J(p.OriginX + "/" + p.OriginY))
                  .Append(", \"parentOrigin\": ").Append(J(p.ParentOriginX + "/" + p.ParentOriginY));
                if (p.Part != null) sb.Append(", \"part\": ").Append(J(p.Part));
                if (p.Material != null) sb.Append(", \"material\": ").Append(J(p.Material)).Append(", \"matFore\": ").Append(J(p.MatFore)).Append(", \"matBack\": ").Append(J(p.MatBack));
                if (p.VertexColors != null) sb.Append(", \"vertexColors\": [").Append(string.Join(", ", Array.ConvertAll(p.VertexColors, J))).Append("]");
                if (p.FontTop != null) sb.Append(", \"fontColors\": [").Append(J(p.FontTop)).Append(", ").Append(J(p.FontBottom)).Append("]");
                if (!string.IsNullOrEmpty(p.Text)) sb.Append(", \"text\": ").Append(J(p.Text));
                sb.Append("}").Append(i < panes.Count - 1 ? ",\n" : "\n");
            }
            sb.Append("  ],\n  \"groups\": {");
            int g = 0;
            foreach (var kv in lyt.Groups)
            {
                sb.Append(g++ == 0 ? "\n" : ",\n").Append("    ").Append(J(kv.Key)).Append(": [")
                  .Append(string.Join(", ", kv.Value.ConvertAll(J).ToArray())).Append("]");
            }
            sb.Append("\n  },\n  \"textures\": [").Append(string.Join(", ", lyt.Textures.ConvertAll(J).ToArray())).Append("]\n}\n");
            return sb.ToString();
        }

        // Loads every layout in an szs. Returns layout name -> parsed layout.
        public static Dictionary<string, Layout> LoadSzs(string path, out List<string> fileList)
        {
            var files = Sarc(Yaz0(File.ReadAllBytes(path)));
            fileList = new List<string>(files.Keys);
            fileList.Sort(StringComparer.Ordinal);
            var res = new Dictionary<string, Layout>();
            foreach (var kv in files)
                if (kv.Key.EndsWith(".bflyt")) res[kv.Key] = ParseLayout(kv.Key, kv.Value);
            return res;
        }
    }
}
