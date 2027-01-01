using Mono.Cecil;
using Mono.Cecil.Cil;

namespace GhSimplifier;

/// <summary>Set first-run defaults in the constructor. The user's JSON still takes precedence.</summary>
internal static class ChineseDefaults
{
    public const string Font = "fonts/GameHelperCN-Medium.ttf";
    public const int Size = 18;

    public static void Apply(string root)
    {
        var file = Path.Combine(root, "GameHelper.dll");
        if (!File.Exists(Path.Combine(root, Font))) throw new FileNotFoundException(Font);
        using var resolver = new DefaultAssemblyResolver();
        resolver.AddSearchDirectory(root);
        using var mod = ModuleDefinition.ReadModule(file, new ReaderParameters { InMemory = true, AssemblyResolver = resolver });
        var settings = mod.GetType("GameHelper.Settings.State") ?? throw new InvalidDataException("Missing State");
        if (settings.Methods.Any(m => m.Name == "__CnDefaults")) return;
        var defaults = new MethodDefinition("__CnDefaults", MethodAttributes.Private | MethodAttributes.HideBySig, mod.TypeSystem.Void);
        settings.Methods.Add(defaults);
        var il = defaults.Body.GetILProcessor();
        FieldDefinition Field(string name) => settings.Fields.Single(f => f.Name == name && !f.IsStatic);
        void Number(string field, int value)
        {
            var f = Field(field);
            il.Emit(OpCodes.Ldarg_0);
            il.Emit(OpCodes.Ldc_I4, value);
            il.Emit(OpCodes.Stfld, f);
        }
        // Resolve enum values from the host instead of assuming their ordinals never change.
        void EnumField(string field, string member) => Number(field, (int)Field(field).FieldType.Resolve()
            .Fields.Single(f => f.Name == member).Constant);
        EnumField("UiLanguage", "ChineseSimplified");
        EnumField("FontLanguage", "ChineseFull");
        Number("FontSize", Size);
        Number("UniversalFont", 1);
        il.Emit(OpCodes.Ldarg_0);
        il.Emit(OpCodes.Ldstr, Font);
        il.Emit(OpCodes.Stfld, Field("FontPathName"));
        il.Emit(OpCodes.Ret);
        var ctor = settings.Methods.Single(m => m.IsConstructor && !m.IsStatic && m.Parameters.Count == 0);
        var exit = ctor.Body.Instructions.Single(i => i.OpCode == OpCodes.Ret);
        // Keep branch targets intact, including short branches to the old return instruction.
        exit.OpCode = OpCodes.Ldarg_0;
        var end = ctor.Body.GetILProcessor();
        end.Emit(OpCodes.Call, defaults);
        end.Emit(OpCodes.Ret);

        // Resolve relative paths against the program directory regardless of how it was launched.
        // Path.Combine also preserves absolute user-selected paths.
        var utility = mod.GetType("GameHelper.Utils.UniversalFont") ?? throw new InvalidDataException("Missing UniversalFont");
        var refs = mod.GetMemberReferences().OfType<MethodReference>().ToList();
        var baseDirectory = refs.First(m => m.DeclaringType.FullName == "System.AppContext" && m.Name == "get_BaseDirectory");
        var combine = refs.First(m => m.DeclaringType.FullName == "System.IO.Path" && m.Name == "Combine" &&
            m.Parameters.Count == 2 && m.Parameters.All(p => p.ParameterType.FullName == "System.String"));
        var resolve = new MethodDefinition("__CnResolveFont", MethodAttributes.Static | MethodAttributes.Private, mod.TypeSystem.String);
        resolve.Parameters.Add(new ParameterDefinition(mod.TypeSystem.String));
        utility.Methods.Add(resolve);
        var body = resolve.Body.GetILProcessor();
        body.Emit(OpCodes.Call, baseDirectory);
        body.Emit(OpCodes.Ldarg_0);
        body.Emit(OpCodes.Call, combine);
        body.Emit(OpCodes.Ret);
        int sites = 0;
        foreach (var m in utility.Methods.Where(m => m.HasBody))
        {
            var editor = m.Body.GetILProcessor();
            foreach (var ins in m.Body.Instructions.Where(i => i.OpCode == OpCodes.Ldfld &&
                     i.Operand is FieldReference f && f.FullName == Field("FontPathName").FullName).ToArray())
            {
                editor.InsertAfter(ins, editor.Create(OpCodes.Call, resolve));
                sites++;
            }
        }
        if (sites < 2) throw new InvalidDataException("Font settings API changed, check both loaders.");
        var temp = file + ".cn.tmp";
        mod.Write(temp);
        File.Move(temp, file, true);
        Console.WriteLine($"  [OK] First-run zh-CN, {Font}, {Size}px, ChineseFull, {sites} font paths");
    }
}
