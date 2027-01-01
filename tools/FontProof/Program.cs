using ImGuiNET;
using System.Runtime.Loader;
using System.Reflection;
using System.Text.Json;
using System.Text;

// Exercise the real cimgui font atlas, without opening a window or starting the game.
var root = Path.GetFullPath(args[0]);
AssemblyLoadContext.Default.Resolving += (ctx, name) => {
    var file = Path.Combine(root, name.Name + ".dll");
    return File.Exists(file) ? ctx.LoadFromAssemblyPath(file) : null;
};
var asm = AssemblyLoadContext.Default.LoadFromAssemblyPath(Path.Combine(root, "GameHelper.dll"));
var state = asm.GetType("GameHelper.Settings.State", true)!;
var defaults = Activator.CreateInstance(state);
object Get(string key) => state.GetField(key)!.GetValue(defaults)!;
string path = (string)Get("FontPathName");
int size = (int)Get("FontSize");
Console.WriteLine($"Defaults: {Get("UiLanguage")} / {Get("FontLanguage")} / {path} / {size}px");
if (Get("UiLanguage").ToString() != "ChineseSimplified" || Get("FontLanguage").ToString() != "ChineseFull"
    || !(bool)Get("UniversalFont") || !File.Exists(Path.Combine(root, path))) throw new Exception("Bad CN defaults");
var chars = new HashSet<char>();
foreach (string file in Directory.EnumerateFiles(root,"zh-CN.json",SearchOption.AllDirectories))
{
    using var doc = JsonDocument.Parse(File.ReadAllText(file));
    foreach (var prop in doc.RootElement.EnumerateObject())
        if (prop.Value.ValueKind == JsonValueKind.String) chars.UnionWith(prop.Value.GetString()!);
}
if (args.Length >= 2) foreach (var file in Directory.EnumerateFiles(args[1],"*.json",SearchOption.AllDirectories))
    chars.UnionWith(File.ReadAllText(file));
chars.RemoveWhere(c => c < 0x20 || c == '\uFEFF' || c == '\u200B' || char.IsSurrogate(c));
var lines = new[] {"流放之路 2　插件管理　字体设置　简体中文", "雷达　阿兹莫里鬼火　深渊坑洞　首领竞技场", "巢裔之血：12,345　（同步后 +1,068）", "异界星图　战利品估价　符文锻造　剧情导航", "巨灵巴里亚　祭祀　裂隙　赛季　锻造石碑", "稀有怪物　魔力 1,260 / 2,160　伤害 98.7%"};
foreach(var line in lines) chars.UnionWith(line);
unsafe {
    var context = ImGui.CreateContext();
    var fonts = ImGui.GetIO().Fonts;
    var raw = ImGuiNative.ImFontConfig_ImFontConfig();
    var cfg = new ImFontConfigPtr(raw);
    cfg.OversampleH = 1;
    cfg.OversampleV = 1;
    cfg.SizePixels = size;
    fonts.TexDesiredWidth = 8192;
    var font = fonts.AddFontFromFileTTF(Path.Combine(root,"fonts/DejaVuSans.ttf"), size, cfg, fonts.GetGlyphRangesCyrillic());
    cfg.MergeMode = true;
    fonts.AddFontFromFileTTF(Path.Combine(root,path), size, cfg, fonts.GetGlyphRangesChineseFull());
    if (!fonts.Build()) throw new Exception("Cannot build CJK atlas");
    var fallback = chars.Where(c => font.FindGlyphNoFallback(c).NativePtr == null).Order().ToArray();
    Console.WriteLine($"Before fallback: {fallback.Length} of {chars.Count} need fallback: {new string(fallback)}");
    ushort* range = stackalloc ushort[] { 0x20, 0xFFFF, 0 };
    fonts.AddFontFromFileTTF(Path.Combine(root,"fonts/unifont.ttf"), size, cfg, (IntPtr)range);
    fonts.GetTexDataAsAlpha8(out byte* pixels, out int w, out int h, out int stride);
    Console.WriteLine($"ImGui atlas {w}x{h}, {font.Glyphs.Size} glyphs, {chars.Count} characters checked");
    if(w <= 0 || h <= 0 || w > 16384 || h > 16384) throw new Exception("D3D11 texture limit");
    var missing = chars.Where(c => font.FindGlyphNoFallback(c).NativePtr == null).Order().ToArray();
    if(missing.Length > 0) throw new Exception("Missing: " + new string(missing));
    if (args.Length >= 3)
    {
        const int width = 540, height = 220;
        var output = new byte[width * height];
        int y = 14;
        foreach (var line in lines)
        {
            float x = 18;
            foreach (var c in line)
            {
                // ImGui.NET 1.91 maps the two native bitfields as separate bytes.
                // The native glyph has one packed 32-bit header followed by nine floats.
                var g = *(NativeGlyph*)font.FindGlyph(c).NativePtr;
                if (!(g.AdvanceX > 0 && g.AdvanceX <= 2 * size && g.U0 <= g.U1 && g.V0 <= g.V1 && g.U0 >= 0 && g.V0 >= 0 && g.U1 <= 1 && g.V1 <= 1))
                    throw new InvalidDataException($"Unexpected ImFontGlyph layout for {c}");
                int gx = (int)Math.Round(g.U0*w), gy = (int)Math.Round(g.V0*h);
                for(int j=0;j<(int)Math.Round(g.V1*h)-gy;j++)
                    for(int i=0;i<(int)Math.Round(g.U1*w)-gx;i++)
                    {
                        int pixel = ((int)(y+g.Y0)+j)*width + (int)Math.Round(x+g.X0)+i;
                        output[pixel] = Math.Max(output[pixel], pixels[(gy+j)*w+gx+i]);
                    }
                x += g.AdvanceX;
            }
            y += 32;
        }
        if (output.Count(b => b > 80) < 1000) throw new InvalidDataException("Empty preview");
        File.WriteAllBytes(args[2],output);
    }
    ImGuiNative.ImFontConfig_destroy(raw);
    ImGui.DestroyContext(context);
}

[System.Runtime.InteropServices.StructLayout(System.Runtime.InteropServices.LayoutKind.Sequential)]
struct NativeGlyph
{
    public uint Flags;
    public float AdvanceX, X0, Y0, X1, Y1, U0, V0, U1, V1;
}
