using System.Reflection;
using System.Runtime.Loader;

if (args.Length != 2) throw new ArgumentException("Pass the host directory and AffinityFlow.dll path.");
string host = Path.GetFullPath(args[0]);
var context = AssemblyLoadContext.Default;
context.Resolving += (loader, name) =>
    File.Exists(Path.Combine(host, name.Name + ".dll"))
        ? loader.LoadFromAssemblyPath(Path.Combine(host, name.Name + ".dll")) : null;
var assembly = context.LoadFromAssemblyPath(Path.GetFullPath(args[1]));
var memory = assembly.GetType("AffinityFlow.StashMemory", throwOnError: true)!;
const BindingFlags flags = BindingFlags.NonPublic | BindingFlags.Static;
int checks = 0;
void Check(string method, bool expected, params object[] values)
{
    bool actual = (bool)memory.GetMethod(method, flags)!.Invoke(null, values)!;
    if (actual != expected)
        throw new Exception($"{method}({string.Join(", ", values)}) returned {actual}, expected {expected}.");
    checks++;
}

// Exercise the actual DLL, including the upstream methods wired by the build patch.
foreach (string label in new[] { "Stash", "Personal Stash", "仓库", "倉庫", "个人仓库",
    "個人倉庫", "私人仓库", "私人倉庫", "储物箱", "儲物箱", "  仓库  " })
{
    Check("IsPersonalStash", true, "", label);
    Check("IsForeignPanel", false, "", label);
    Check("IsTabLabel", false, label);
}
foreach (string id in new[] { "StashPanel", "Stash_Window", "PersonalStash", "InGameStashPanel" })
    Check("IsPersonalStash", true, id, "");
foreach (string label in new[] { "Guild Stash", "Trade", "Trade with Player", "Buy Items", "Sell Items",
    "公会仓库", "公會倉庫", "公会储物箱", "公會儲物箱", "交易", "与玩家交易", "與玩家交易",
    "购买物品", "購買物品", "出售物品", "贩卖物品", "販賣物品", "贩售物品", "販售物品" })
{
    Check("IsForeignPanel", true, "", label);
    Check("IsPersonalStash", false, "StashPanel", label);
    Check("IsTabLabel", false, label);
}
foreach (string id in new[] { "GuildStashPanel", "guild_stash", "VendorPanel" })
    foreach (string label in new[] { "Stash", "仓库", "倉庫" })
        Check("IsPersonalStash", false, id, label);
foreach (string label in new[] { "Inventory", "Search", "Stash Tab Settings", "背包", "物品栏", "物品欄",
    "搜索", "搜尋", "搜寻", "仓库页设置", "倉庫頁設定", "仓库栏设置", "倉庫欄設定" })
    Check("IsTabLabel", false, label);
foreach (string label in new[] { "通货", "通貨", "精华", "精髓", "1", "装备收纳", "Currency", "My Stash" })
{
    Check("IsTabLabel", true, label);
    Check("IsPersonalStash", false, "", label);
}
foreach (string label in new[] { "", "   ", "stash settings", "搜索", "NPC" })
    Check("IsPersonalStash", false, "", label);
foreach (string label in new[] { "", "a\nb", new string('a', 65), "Click to rename" })
    Check("IsTabLabel", false, label);
Console.WriteLine($"AffinityFlow {assembly.GetName().Version} | {checks} recognition assertions passed");
