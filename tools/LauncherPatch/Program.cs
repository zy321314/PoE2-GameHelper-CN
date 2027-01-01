using Mono.Cecil;
using Mono.Cecil.Cil;

if (args.Length != 1)
{
    Console.Error.WriteLine("Usage: LauncherPatch <GameHelper.App.dll>");
    return 2;
}

var path = Path.GetFullPath(args[0]);
if (!File.Exists(path))
{
    Console.Error.WriteLine($"Launcher assembly not found: {path}");
    return 2;
}

using var module = ModuleDefinition.ReadModule(path, new ReaderParameters { InMemory = true });
var cleanup = module.Types.SingleOrDefault(t => t.FullName == "Launcher.LegacyPluginCleanup");
if (cleanup is null)
{
    Console.Error.WriteLine("Launcher.LegacyPluginCleanup type not found");
    return 3;
}

var patched = 0;
foreach (var method in cleanup.Methods)
{
    if (!method.HasBody) continue;
    foreach (var instruction in method.Body.Instructions)
    {
        if (instruction.OpCode == OpCodes.Ldstr &&
            instruction.Operand is string value &&
            value == "MapKillCounter")
        {
            instruction.Operand = "__CN_Preserved_MapKillCounter";
            patched++;
        }
    }
}

if (patched != 1)
{
    Console.Error.WriteLine($"Expected exactly one MapKillCounter cleanup constant, found {patched}");
    return 3;
}

var temp = path + ".cn.tmp";
module.Write(temp);
File.Move(temp, path, true);
Console.WriteLine($"Patched launcher cleanup in {Path.GetFileName(path)}: preserved MapKillCounter");
return 0;
