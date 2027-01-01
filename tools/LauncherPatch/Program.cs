using System.Text.Json;
using System.Text.RegularExpressions;
using Mono.Cecil;
using Mono.Cecil.Cil;

internal static class Program
{
    [STAThread]
    public static int Main(string[] args)
    {
        if (args.Length is < 3 or > 5 || args[0] is not ("patch" or "verify"))
        {
            Console.Error.WriteLine("Usage: LauncherPatch patch|verify <host> <launcher.json> [report.json] [preview.png]");
            return 2;
        }
        var root = Path.GetFullPath(args[1]);
        var path = Path.Combine(root, "GameHelper.App.dll");
        var text = Catalog.Load(args[2]);
        var plugins = Directory.GetDirectories(Path.Combine(root, "Plugins"))
            .Select(p => Path.GetFileName(p)).ToHashSet(StringComparer.OrdinalIgnoreCase);
        if (args[0] == "verify")
        {
            LauncherTests.Run(root, text, plugins, args.ElementAtOrDefault(3), args.ElementAtOrDefault(4));
            return 0;
        }
        using var module = ModuleDefinition.ReadModule(path, new ReaderParameters { InMemory = true });
        if (module.Assembly.Name.Name != "GameHelper.App") throw new InvalidDataException("Unexpected launcher");
        PreservePlugins(module, plugins);
        new LauncherUi(module, text).Apply();
        var temp = path + ".cn.tmp";
        try
        {
            module.Write(temp);
            File.Move(temp, path, true);
        }
        finally { File.Delete(temp); }
        return 0;
    }

    // Accept only the straight-line string[] initializer used in the release launcher.
    // Rebuild the array so no placeholder folder becomes a new deletion target.
    static void PreservePlugins(ModuleDefinition module, HashSet<string> plugins)
    {
        var type = module.GetType("Launcher.LegacyPluginCleanup");
        var field = type.Fields.Single(f => f.Name == "LegacyFolders" && f.FieldType.FullName == "System.String[]");
        var ctor = type.Methods.Single(m => m.Name == ".cctor");
        var code = ctor.Body.Instructions;
        var n = (code.Count - 4) / 4;
        static bool Number(Instruction i, int value) => i.OpCode == OpCodes.Ldc_I4 && (int)i.Operand == value
            || i.OpCode == OpCodes.Ldc_I4_S && (sbyte)i.Operand == value
            || value is >= 0 and <= 8 && (int)i.OpCode.Code == (int)Code.Ldc_I4_0 + value;
        if (n < 1 || code.Count != 4 * n + 4 || !Number(code[0], n) || code[1].OpCode != OpCodes.Newarr
            || code[1].Operand is not TypeReference { FullName: "System.String" }
            || code[^2].OpCode != OpCodes.Stsfld || code[^2].Operand != field || code[^1].OpCode != OpCodes.Ret
            || ctor.Body.HasExceptionHandlers)
            throw new InvalidDataException("Review new LegacyFolders initializer before packaging");
        var old = new List<string>();
        for (int i = 0; i < n; i++)
        {
            int j = 2 + 4 * i;
            if (code[j].OpCode != OpCodes.Dup || !Number(code[j + 1], i) || code[j + 2].OpCode != OpCodes.Ldstr
                || code[j + 3].OpCode != OpCodes.Stelem_Ref || code[j + 2].Operand is not string name
                || name is not ("RuneforgeHelper" or "FarmTracker" or "MapKillCounter") || old.Contains(name))
                throw new InvalidDataException("Unexpected cleanup target or array entry. Review the launcher.");
            old.Add(name);
        }
        var keep = old.Where(name => name != "MapKillCounter" && !plugins.Contains(name)).ToArray();
        code.Clear();
        var il = ctor.Body.GetILProcessor();
        il.Emit(OpCodes.Ldc_I4, keep.Length);
        il.Emit(OpCodes.Newarr, module.TypeSystem.String);
        for (int i = 0; i < keep.Length; i++)
        {
            il.Emit(OpCodes.Dup);
            il.Emit(OpCodes.Ldc_I4, i);
            il.Emit(OpCodes.Ldstr, keep[i]);
            il.Emit(OpCodes.Stelem_Ref);
        }
        il.Emit(OpCodes.Stsfld, field);
        il.Emit(OpCodes.Ret);
        Console.WriteLine($"Legacy cleanup restricted to: {string.Join(", ", keep)}");
    }
}

internal sealed record Catalog(Dictionary<string, string> ui, Dictionary<string, string> templates,
    Dictionary<string, string> history)
{
    public static Catalog Load(string path)
    {
        var data = JsonSerializer.Deserialize<Catalog>(File.ReadAllText(path),
            new JsonSerializerOptions { AllowDuplicateProperties = false })!;
        foreach (var map in new[] { data.ui, data.templates, data.history })
        {
            if (map.Count == 0 || map.Keys.Distinct(StringComparer.OrdinalIgnoreCase).Count() != map.Count)
                throw new InvalidDataException("Missing or duplicated launcher translations");
            foreach (var (key, value) in map)
            {
                if (string.IsNullOrWhiteSpace(key) || string.IsNullOrWhiteSpace(value) || !Regex.IsMatch(value, "[一-鿿]"))
                    throw new InvalidDataException("Missing launcher translation: " + key);
                var tokens = Regex.Matches(key, @"\{\d+\}").Select(m => m.Value).ToArray();
                if (!tokens.SequenceEqual(Regex.Matches(value, @"\{\d+\}").Select(m => m.Value).Order())
                    || !tokens.SequenceEqual(Enumerable.Range(0, tokens.Length).Select(i => "{" + i + "}"))
                    || (tokens.Length > 0) != (map == data.templates)
                    || Regex.IsMatch(Regex.Replace(key + value, @"\{\d+\}", ""), "[{}]"))
                    throw new InvalidDataException("Invalid launcher placeholders: " + key);
            }
        }
        return data;
    }
}
