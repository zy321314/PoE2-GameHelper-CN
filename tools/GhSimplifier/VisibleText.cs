using System.Text.Json;
using System.Text.Encodings.Web;
using System.Text.RegularExpressions;
using Mono.Cecil;
using Mono.Cecil.Cil;

namespace GhSimplifier;

// Inspect the release assemblies, including plugins without a source project or language file.
// Never replace every occurrence of a string: internal IDs often equal a visible label.
internal static class VisibleText
{
    private static readonly Regex Latin = new("[A-Za-z]{2}", RegexOptions.Compiled);
    private static readonly Regex Direct = new("^(?:Text|AddText|LabelText|SeparatorText|CalcTextSize|Input|Button|SmallButton|RadioButton|Checkbox|Begin$|BeginCombo|BeginTabItem|BeginMenu|MenuItem|BeginPopupModal|Slider|Drag|ColorEdit|Columns|TableSetupColumn|CollapsingHeader|TreeNode|Selectable|SetTooltip|ToolTip|Tooltip|Combo|ListBox|BulletText|ProgressBar|Plot|VSlider)", RegexOptions.Compiled);
    private static readonly Regex UIName = new("(?:Draw|Render|Settings|Label|Display|Caption|Tooltip|Title|Pretty|Fmt|Format|Describe|Debug|UI|ImGui|Window)", RegexOptions.Compiled);
    private static readonly JsonSerializerOptions Json = new() { WriteIndented = true, Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping };

    // Follow an ldstr on the evaluation stack to its direct consumer within a basic block.
    private static (string kind, string sink) Usage(Instruction ins)
    {
        int above = 0;
        for (var next = ins.Next; next != null; next = next.Next)
        {
            if (next.OpCode.FlowControl is FlowControl.Branch or FlowControl.Return or FlowControl.Throw) break;
            int pops = next.OpCode.StackBehaviourPop switch
            {
                StackBehaviour.Pop0 => 0,
                StackBehaviour.Varpop when next.Operand is MethodReference r => r.Parameters.Count + (r.HasThis && next.OpCode != OpCodes.Newobj ? 1 : 0),
                StackBehaviour.Varpop or StackBehaviour.PopAll => 999,
                _ => next.OpCode.StackBehaviourPop.ToString().Split('_').Length
            };
            if (pops > above)
            {
                if (next.Operand is not MethodReference call) break;
                string sink = call.DeclaringType.Name + "." + call.Name;
                if (call.DeclaringType.Name.Contains("Localiz") || call.DeclaringType.Name is "PluginText" or "TextCatalog" or "CnDisplay" || call.Name is "L" or "T" or "Loc" or "Tr")
                    return ("localized",sink);
                if (call.DeclaringType.Name.StartsWith("ImGui") || call.DeclaringType.Name == "ImDrawListPtr")
                    return (Direct.IsMatch(call.Name) && call.Name != "Columns" ? "direct" : "id",sink);
                if (call.Name == "AppendLiteral") return ("fragment",sink);
                if (call.Name is "Concat" or "Format" or "Join") return ("format",sink);
                if (UIName.IsMatch(call.Name)) return ("helper",sink);
                return ("other",sink);
            }
            above -= pops;
            above += next.OpCode.StackBehaviourPush switch
            {
                StackBehaviour.Push0 => 0,
                StackBehaviour.Push1_push1 => 2,
                StackBehaviour.Varpush when next.Operand is MethodReference r && next.OpCode != OpCodes.Newobj && r.ReturnType.MetadataType == MetadataType.Void => 0,
                _ => 1
            };
        }
        return ("other", "");
    }

    private static IEnumerable<(string name,string file)> Assemblies(string root)
    {
        yield return ("_root", Path.Combine(root, "GameHelper.dll"));
        yield return ("_app", Path.Combine(root, "GameHelper.App.dll"));
        foreach (var dir in Directory.EnumerateDirectories(Path.Combine(root, "Plugins")).Order())
        {
            var name = Path.GetFileName(dir);
            var file = Path.Combine(dir, name + ".dll");
            if (!File.Exists(file)) throw new InvalidDataException("No plugin assembly: " + name);
            yield return (name,file);
        }
    }

    public record Entry(string Class, string Method, string Kind, string Sink, string Value);
    public static int Run(string root, string report, string? lockPath)
    {
        var audit = new Dictionary<string, List<Entry>>();
        var dicts = lockPath == null ? new() : JsonSerializer.Deserialize<Dictionary<string,Dictionary<string,string>>>(File.ReadAllText(lockPath))!;
        using var resolver = new DefaultAssemblyResolver();
        resolver.AddSearchDirectory(root);
        foreach (var (name, file) in Assemblies(root))
        {
            var found = audit[name] = new();
            using var mod = ModuleDefinition.ReadModule(file, new ReaderParameters { InMemory = true, AssemblyResolver = resolver });
            var rules = dicts.GetValueOrDefault(name) ?? new();
            var seen = new HashSet<string>();
            int changed = 0;
            foreach (var type in mod.GetTypes())
            foreach (var method in type.Methods.Where(m => m.HasBody))
            {
                if (type.Name == "CnDisplay" || method.Name.StartsWith("__Cn")) continue;
                var visual = UIName.IsMatch(method.Name) || method.Body.Instructions.Any(i => i.Operand is MethodReference mr && mr.DeclaringType.Namespace == "ImGuiNET");
                foreach (var i in method.Body.Instructions)
                {
                    if (i.OpCode != OpCodes.Ldstr || i.Operand is not string text || !Latin.IsMatch(text) || text.StartsWith("##") || ZhConverter.HasCjk(text)) continue;
                    var (kind,sink) = Usage(i);
                    if (kind is "id" or "localized") continue;
                    var exact = type.FullName + "::" + method.Name + "|" + text;
                    var key = kind == "direct" && rules.ContainsKey(text) ? text : exact;
                    if (rules.TryGetValue(key, out var value))
                    {
                        if (string.IsNullOrWhiteSpace(value) || !ZhConverter.HasCjk(value)) throw new InvalidDataException(name + " empty translation: " + key);
                        // Preserve hidden ImGui identifiers, format arguments and option boundaries.
                        string Tokens(string s) => string.Join("|",Regex.Matches(s, @"###?[^\x00]*|\{\d+[^}]*\}|%[-+.\d]*[a-zA-Z]|\x00").Select(x=>x.Value).Order());
                        if (Tokens(value) != Tokens(text)) throw new InvalidDataException($"{name}: format/ID mismatch for {key}");
                        i.Operand = value;
                        changed++;
                        seen.Add(key);
                    }
                    else if (kind == "direct" || visual || kind == "helper")
                        found.Add(new(type.FullName,method.Name,kind,sink,text));
                }
            }
            if (seen.Count != rules.Count)
                Console.WriteLine($"{name}: unused UI rules: {string.Join(", ",rules.Keys.Except(seen))}");
            if (changed == 0) continue;
            var temp = file + ".cn.tmp";
            mod.Write(temp);
            File.Move(temp, file, true);
            Console.WriteLine($"  {name}: {changed} display strings translated");
        }
        File.WriteAllText(report,JsonSerializer.Serialize(audit,Json));
        Console.WriteLine($"Scanned {audit.Count} assemblies. GUI audit: {report}");
        return 0;
    }
}
