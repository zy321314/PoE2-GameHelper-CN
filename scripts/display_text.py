"""Apply display-only patches. Never translate POI keys, paths or item identifiers."""
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
LOC = ROOT / 'localization'


def read(path):
    return json.loads(path.read_bytes())


def replace(code, file, before, after, count=None):
    n = code[file].count(before)
    if n == 0 or (count is not None and n != count):
        raise ValueError(f'{file}: expected {count or "at least one"} matches for {before!r}, got {n}')
    code[file] = code[file].replace(before, after)


def dictionary(code, labels):
    """Compile as constants to keep disk access and parsing off the render thread."""
    seen = {}
    for k, v in labels.items():
        if not v.strip() or not k.strip():
            raise ValueError(f'Empty label: {k}')
        if seen.setdefault(k.casefold(), v) != v:
            raise ValueError(f'Ambiguous localized label: {k}')
    rows = '\n'.join('        [' + json.dumps(k, ensure_ascii=False) + '] = ' +
                     json.dumps(v, ensure_ascii=False) + ',' for k, v in labels.items())
    code['CnDisplay.g.cs'] = '''#nullable enable
internal static class CnDisplay
{
    private static readonly System.Collections.Generic.Dictionary<string,string> Labels =
        new(System.StringComparer.OrdinalIgnoreCase)
    {
''' + rows + '''
    };
    internal static string Text(string value)
    {
        if (string.IsNullOrEmpty(value)) return string.Empty;
        if (Labels.TryGetValue(value, out var result)) return result;
        const string prefix = "TormentedSpiritofthe";
        if (value.StartsWith(prefix, System.StringComparison.OrdinalIgnoreCase) &&
            Labels.TryGetValue(value.Substring(prefix.Length).TrimEnd('_'), out result)) return result;
        if (value.StartsWith("Act ", System.StringComparison.Ordinal) && int.TryParse(value.Substring(4), out int act)) return $"第 {act} 章";
        return value;
    }
}
'''


def patch_radar_title(code):
    # Title only resolves a resource key. Format the area name first and
    # preserve the stable ImGui ID in every language, including the fallback.
    replace(code, 'Radar.cs',
            'this.PluginText.Title("poi.in_area", $"Important Terrain POIs in Area: {this.currentAreaName}", "import_time_in_area")',
            'this.PluginText.F("poi.in_area", "Important Terrain POIs in Area: {0}", this.currentAreaName) + "###import_time_in_area"', 1)


def patch_radar(code, managed):
    patch_radar_title(code)
    # Match the detector's fallback and ignore a sleeping copy once a crystal opened.
    for file in ('EssenceMapProjection.cs', 'EssencePlacement.cs', 'EssenceHistory.cs'):
        code[file] = (managed / 'EssenceDetector' / file).read_text(encoding='utf-8')
    replace(code, 'Radar.cs', 'private MapContent mapContent = new();', '''private MapContent mapContent = new();
        private readonly EssenceDetector.EssenceHistory essenceHistory = new();''', 1)
    replace(code, 'Radar.cs', 'this.mapContent = new();', '''this.mapContent = new()
            {
                CompletedEssences = this.essenceHistory.Enter(Core.States.InGameStateObject.CurrentAreaInstance.AreaHash).Ids,
            };''', 1)
    replace(code, 'Radar.cs', 'this.onGameClose = null;', 'this.onGameClose = null;\n            this.essenceHistory.Clear();', 1)
    replace(code, 'Radar.cs', 'yield return new Wait(GameHelperEvents.OnClose);',
            'yield return new Wait(GameHelperEvents.OnClose);\n                this.essenceHistory.Clear();', 1)
    replace(code, 'Radar.cs', 'this.mapContent.Essences.Clear();', 'this.mapContent.StartEssenceFrame();')
    replace(code, 'MapContent.cs', 'internal void ObserveEssence(uint id,', """internal HashSet<uint> CompletedEssences { get; init; } = new();
        private bool hasSeenCrystal;
        internal void StartEssenceFrame()
        {
            this.Essences.Clear();
            this.essenceRewards.Clear();
        }

        internal void ObserveEssence(uint id,""")
    replace(code, 'MapContent.cs', 'this.Essences[id] = (position, height);', """if (this.CompletedEssences.Contains(id)) return;
            this.hasSeenCrystal = true;
            this.Essences[id] = (position, height);""")
    replace(code, 'MapContent.cs', 'if (target.IsTargetable && entity.TryGetComponent<Render>(out var crystal))',
            """if (!target.IsTargetable)
                    {
                        this.hasSeenCrystal = true;
                        this.CompletedEssences.Add(entity.Id);
                        this.essenceRewards.Remove(entity.Id);
                        this.Essences.Remove(entity.Id);
                    }
                    else if (EssenceDetector.EssencePlacement.TryGet(entity,
                        Core.States.InGameStateObject.CurrentAreaInstance.GridHeightData, out var position, out var height))""")
    replace(code, 'MapContent.cs', 'var pos = crystal.GridPosition;', 'this.CompletedEssences.Remove(entity.Id);')
    replace(code, 'MapContent.cs', 'new Vector2(pos.X, pos.Y), crystal.TerrainHeight, monolith?.Rewards',
            'position, height, monolith?.Rewards')
    replace(code, 'MapContent.cs', 'if (this.essence) this.icons.Add((settings.EssenceIcons["Essence"], text.T("content.essence", "Essences")));',
            """if (this.Essences.Count > 0) this.icons.Add((settings.EssenceIcons["Essence"], text.T("content.essence", "Essences")));
            else if (this.essence && !this.hasSeenCrystal && this.CompletedEssences.Count == 0) this.icons.Add((settings.EssenceIcons["Essence"], "精华线索（暂无坐标）"));""")
    replace(code, 'Radar.cs', 'entity.TryGetComponent<Render>(out var crystal))',
            'EssenceDetector.EssencePlacement.TryGet(entity, heights, out var cnGrid, out var cnHeight))', 1)
    replace(code, 'Radar.cs', 'var grid = crystal.GridPosition;', '')
    replace(code, 'Radar.cs', 'new Vector2(grid.X, grid.Y), crystal.TerrainHeight, "Essence"',
            'cnGrid, cnHeight, "Essence"')
    labels = read(LOC / 'radar/targets.json')
    icons = read(LOC / 'radar/icons.json')
    unknown = set(re.findall(r'TryAdd\("([^"]+)"', code['RadarSettings.cs'])) - icons.keys()
    if unknown:
        raise ValueError(f'New Radar icon labels: {sorted(unknown)}')
    dictionary(code, {**labels, **icons})
    replace(code, 'RadarSettings.cs', 'ImGui.Text(icon.Key);', 'ImGui.TextUnformatted(CnDisplay.Text(icon.Key));')
    replace(code, 'Radar.Paths.cs', 'new(key, name, position, kind, entityId)',
            'new(key, CnDisplay.Text(name), position, kind, entityId)')
    replace(code, 'MapContent.cs', 'this.icons.Add((icon, key));', 'this.icons.Add((icon, CnDisplay.Text(key)));')
    replace(code, 'MapContent.cs', 'var tooltipSize = ImGui.CalcTextSize(name)',
            'name = CnDisplay.Text(name);\n            var tooltipSize = ImGui.CalcTextSize(name)')
    replace(code, 'Radar.cs', 'var displayName = path.AsSpan(lastIndex, path.Length - lastIndex);',
            'var displayName = CnDisplay.Text(path.Substring(lastIndex));')
    replace(code, 'Radar.cs', 'var strSize = this.GetTextHalfSize(tile.Value);',
            'var caption = CnDisplay.Text(tile.Value);\n                            var strSize = this.GetTextHalfSize(caption);', 2)
    replace(code, 'Radar.cs', 'drawString(tile.Value, locations[i],', 'drawString(caption, locations[i],', 2)
    replace(code, 'Radar.cs', 'tgt.Key, tgt.Value));', 'tgt.Key, CnDisplay.Text(tgt.Value)));', 2)
    replace(code, 'Radar.cs', 'public override void DrawUI()\n        {', '''private Vector2 cnPreviousMetrics;
        public override void DrawUI()
        {
            var metrics = ImGui.CalcTextSize("雷达 00");
            if (metrics != this.cnPreviousMetrics)
            {
                this.textHalfSizeCache.Clear();
                this.poiIndexHalfSizeCache.Clear();
                this.cnPreviousMetrics = metrics;
            }''')


def localize_targets(folder):
    labels = read(LOC / 'radar/targets.json')
    missing = set()
    count = 0

    def visit(v):
        nonlocal count
        if isinstance(v, dict):
            return {k: visit(x) for k, x in v.items()}
        if not isinstance(v, str):
            raise TypeError('Unexpected Radar label')
        count += 1
        if v in labels:
            return labels[v]
        if re.search(r'[a-zA-Z]{2}', v) and v not in labels.values():
            missing.add(v)
        return v

    files = {}
    for prefix in ('important', 'stairs', 'boss_arena'):
        file = folder / f'{prefix}_tgt_files.txt'
        files[file] = visit(read(file))
    if missing:
        raise ValueError(f'New Radar targets: {sorted(missing)}')
    for file, localized in files.items():
        file.write_text(json.dumps(localized, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return count


def patch_new_plugins(name, code, managed=ROOT / 'plugins'):
    if name == 'Radar':
        patch_radar(code, managed)
    if name == 'Wisps':
        replace(code, 'WispsSettings.cs', '    Russian,', '    Russian,\n    ChineseSimplified,')
        replace(code, 'TextCatalog.cs', '"ru-RU"];', '"ru-RU", "zh-CN"];')
        replace(code, 'SettingsPanel.cs', 'LanguageItems = new string[3]', 'LanguageItems = new string[4]')
        replace(code, 'SettingsPanel.cs', 'LanguageItems[2] = "Русский";',
                'LanguageItems[2] = "Русский";\n        LanguageItems[3] = "简体中文";')
    if name == 'HeadhunterTracking':
        replace(code, 'StolenBuffTracker.cs', '$"Peak {Math.Max(', '$"峰值 {Math.Max(')
    if name == 'CampaignHelper':
        # This optional diagnostics interface exists only in a different GH fork.
        f = 'CampaignHelperCore.cs'
        code[f] = code[f].replace(', IDiagnosticProvider', '')
        replace(code, f, 'Installed hash: ', '本地文件校验值：')
        replace(code, f, 'Last check: ', '上次检查：')
        replace(code, f, '?? "unavailable"', '?? "不可用"')
        replace(code, f, '?? "never"', '?? "尚未检查"')
        replace(code, f, 'AreaHeader(area.Name, level)', 'AreaHeader(CnDisplay.Text(area.Name), level)')
        replace(code, f, 'line.Text)', 'CnDisplay.Text(line.Text))', 4)
        replace(code, f, '? targetArea.Name', '? CnDisplay.Text(targetArea.Name)')
        replace(code, 'CampaignUiText.cs', 'Target: {areaName ?? "none"}', '目标：{areaName ?? "无"}')
        # The shipped guide is translated and audited in CI; leave manual checks available.
        replace(code, 'CampaignHelperSettings.cs', 'AutomaticDailyUpdateCheck = true;', 'AutomaticDailyUpdateCheck = false;')
        dictionary(code, read(LOC / 'literals/CampaignHelper/display.json'))
    if name == 'ExchangeHelper':
        dictionary(code, {'Instant':'即时成交', 'Undercut':'压价', 'Outbid':'加价', 'Before wall':'大单前挂单'})
        replace(code, 'CnDisplay.g.cs', '    internal static string Text(string value)', '''    internal static string Note(string value) => (value ?? string.Empty)
        .Replace("odd lot, may fill only partly", "非整手，可能只能部分成交")
        .Replace("no room to undercut; queues with the front seller", "无法继续压价，与最前面的卖单排队")
        .Replace("no room to outbid; queues with the front buyer", "无法继续加价，与最前面的买单排队")
        .Replace("no room in front; queues with it", "前面没有空间，与该订单一起排队")
        .Replace("too few to list near the market", "数量不足，无法按接近市价的价格挂单")
        .Replace("too few to bid near the market", "数量不足，无法按接近市价的价格出价")
        .Replace("amount too small", "数量过少").Replace("costs too much for one order", "超出单笔订单上限")
        .Replace("rounding loses ", "取整损失 ").Replace("rounding costs ", "取整多付 ")
        .Replace("the same price buys ", "同样的价格可购买 ").Replace("keeps ", "剩余 ")
        .Replace("fills now", "即时成交").Replace("no clear wall; ahead of the biggest row", "未发现明显大单，排在最大订单前")
        .Replace("wall is at the front", "首档即为大单").Replace("wall ", "大单数量 ").Replace(" at ", "，比率 ");
    internal static string Text(string value)''')
        for order in ('s', 'main'):
            replace(code, 'ExchangeHelperCore.cs', f'ImGui.TextUnformatted({order}.Name);',
                    f'ImGui.TextUnformatted(CnDisplay.Text({order}.Name));')
            replace(code, 'ExchangeHelperCore.cs', f'ShortNote({order}.Note)', f'CnDisplay.Note(ShortNote({order}.Note))')
        f = 'ExchangeHelperCore.Sell.cs'
        replace(code, f, '"##SellOrderType", this.Settings.SellOrderType)', '"##SellOrderType", CnDisplay.Text(this.Settings.SellOrderType))')
        replace(code, f, 'ImGui.Selectable(type, type ==', 'ImGui.Selectable(CnDisplay.Text(type), type ==')
        replace(code, f, 'this.Settings.SellOrderType, live.Note)', 'CnDisplay.Text(this.Settings.SellOrderType), CnDisplay.Note(live.Note))')
        replace(code, f, 'type.", this.Settings.SellOrderType)', 'type.", CnDisplay.Text(this.Settings.SellOrderType))')
    if name == 'LootLedger':
        f = 'LootLedgerCore.cs'
        dictionary(code, read(LOC / 'literals/LootLedger/display.json'))
        replace(code, f, 'private const float LabelWidth = 80f;',
                'private static float LabelWidth => Math.Max(92f, ImGui.CalcTextSize("完美崇高石").X + 22f);')
        replace(code, f, 'private const float NumberWidth = 46f;',
                'private static float NumberWidth => Math.Max(54f, ImGui.CalcTextSize("000000").X + 6f);')
        replace(code, f, 'ImGui.SetWindowFontScale(0.78f);', 'ImGui.SetWindowFontScale(0.95f);')
        replace(code, f, 'this.WatchGrid("Currency",', 'this.WatchGrid("通货",')
        replace(code, f, 'ImGui.Text(name);', 'ImGui.TextUnformatted(CnDisplay.Text(name));')
        replace(code, f, 'ImGui.TextColored(nameColor, name);', 'ImGui.TextColored(nameColor, CnDisplay.Text(name));')
        replace(code, f, 'ImGui.SetTooltip(name);', 'ImGui.SetTooltip(CnDisplay.Text(name));')
        replace(code, f, 'ShortNames.Of(name)', 'CnDisplay.Text(ShortNames.Of(name))')
        replace(code, f, 'ShortNames.Of(g.Key)', 'CnDisplay.Text(ShortNames.Of(g.Key))')
        replace(code, f, 'OutcomeTable("##watched", "session",', 'OutcomeTable("##watched", "本次",')
        replace(code, f, 'OutcomeTable("##types", "session",', 'OutcomeTable("##types", "本次",')
    if name == 'DPSMeter':
        code['DPSMeter.cs'] = code['DPSMeter.cs'].replace('ImGui.SetNextItemWidth(220);',
            'ImGui.SetNextItemWidth(Math.Clamp(ImGui.GetContentRegionAvail().X * 0.38f, 72f, 220f));')
