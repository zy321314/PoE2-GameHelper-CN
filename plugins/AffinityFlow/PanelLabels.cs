namespace AffinityFlow;

// These labels are read from the game UI and must keep all supported spellings.
internal static class PanelLabels
{
    private static readonly HashSet<string> Personal = new(StringComparer.OrdinalIgnoreCase)
    {
        "Stash", "Personal Stash", "仓库", "倉庫",
        "个人仓库", "個人倉庫", "私人仓库", "私人倉庫", "储物箱", "儲物箱"
    };

    private static readonly HashSet<string> Foreign = new(StringComparer.OrdinalIgnoreCase)
    {
        "Guild Stash", "Trade", "Buy Items", "Sell Items",
        "公会仓库", "公會倉庫", "公会储物箱", "公會儲物箱", "交易",
        "购买物品", "購買物品", "出售物品", "贩卖物品", "販賣物品", "贩售物品", "販售物品"
    };

    private static readonly HashSet<string> Controls = new(StringComparer.OrdinalIgnoreCase)
    {
        "Inventory", "Search", "Stash Tab Settings",
        "背包", "物品栏", "物品欄", "搜索", "搜尋", "搜寻",
        "仓库页设置", "倉庫頁設定", "仓库栏设置", "倉庫欄設定"
    };

    private static string NormalizeId(string id) =>
        new(id.Where(char.IsLetterOrDigit).Select(char.ToLowerInvariant).ToArray());

    internal static bool IsPersonalStash(string id, string title)
    {
        if (IsForeignPanel(id, title)) return false;
        string key = NormalizeId(id);
        return key is "stash" or "stashpanel" or "stashwindow" or "stashtabs" or "stashtablist" or "stashtitle" or "stashinventory" or "personalstash"
            || key.EndsWith("stashpanel", StringComparison.Ordinal)
            || Personal.Contains(title.Trim());
    }

    internal static bool IsForeignPanel(string id, string title)
    {
        string label = title.Trim();
        return NormalizeId(id).Contains("guildstash", StringComparison.Ordinal)
            || id.Contains("vendor", StringComparison.OrdinalIgnoreCase)
            || Foreign.Contains(label)
            || label.StartsWith("Trade with ", StringComparison.OrdinalIgnoreCase)
            || ((label.StartsWith("与", StringComparison.Ordinal) || label.StartsWith("與", StringComparison.Ordinal))
                && label.EndsWith("交易", StringComparison.Ordinal));
    }

    internal static bool IsTabLabel(string label) =>
        label.Length is > 0 and <= 64 && !label.Any(char.IsControl)
        && !Personal.Contains(label.Trim()) && !Controls.Contains(label.Trim())
        && !IsForeignPanel("", label)
        && !label.StartsWith("Click to ", StringComparison.OrdinalIgnoreCase);
}
