# PoE2 GameHelper 简体中文维护版

[下载最新发行版](https://github.com/zy321314/PoE2-GameHelper-CN/releases/latest) · [查看自动构建](https://github.com/zy321314/PoE2-GameHelper-CN/actions/workflows/upstream-sync-cn.yml) · [更新记录](CHANGELOG.md) · [汉化报告](localization-report.json) · [上游清单](upstream-sources.json)

适用于 Windows x64 的《流放之路 2》GameHelper 中文分支，基于 [Chanchangaoshou 的中文项目](https://github.com/Chanchangaoshou/PoE2-GameHelper-CN) 和 [MordWraith 的主程序发行版](https://github.com/MordWraith/Gamehelper)。本分支同时跟踪主程序与插件，使用配套的核心、偏移库和启动器。每个发行标签都保留当次的源码提交号、插件版本和压缩包校验值。

## 下载与升级

| 发行附件 | 适用情况 |
| --- | --- |
| `PoE2-GameHelper-CN-Full-<版本>.zip` | **新安装、跨版本升级或修复主界面中文时选这个**。含 `GameHelper.exe`、`GameHelper.App.exe`、主程序依赖、插件和字体。 |
| `PoE2-GameHelper-CN-Plugins-<版本>.zip` | 已安装同版中文主程序，仅需更新插件时使用。包含同一套插件及中文字体，不更新主程序、语言默认值或启动器。 |
| `SHA256SUMS.txt` | 记录两个压缩包的 SHA-256。可用 PowerShell 的 `Get-FileHash -Algorithm SHA256 -LiteralPath '压缩包路径'` 核对。 |

1. 安装 .NET 10 桌面运行时（x64）。退出 GameHelper 和启动器，升级前备份整个旧目录，包括 `configs`、插件配置和窗口布局。
2. 将所选 ZIP 解压到程序目录，确保 `Plugins` 和 `GameHelper.exe` 在同一级。升级时保留自己的设置。两个包均不附带个人配置、日志或缓存。
3. 运行 `GameHelper.exe`。启动器默认显示简体中文，右上角的按钮可依次切换到英语、德语和简体中文。**遇到原版更新提示时，选择“跳过更新并启动”**。启动器检查的是原版更新，安装原版可能覆盖中文程序和插件。中文更新请从本仓库的 Releases 下载完整包。
4. 已有配置优先于首次启动默认值。需要切换字体时，选择简体中文界面、完整中文字符集（`ChineseFull`）和 `fonts/GameHelperCN-Medium.ttf`，建议从 18 px 开始。
5. 在插件管理中按需启用。建议 `Atlas` 与 `Atlas2`、`AutoPot` 与 `AutoPotion` 各选一个。多套估价、血条或拾取记录插件同时显示时也可能重叠。

四个独立插件的中文恢复文件放在 `Optional-zh-CN`，内容与本版插件目录中的最终译文一致。历史独立版祭祀助手另附专用词典。单独替换过插件时参阅[语言恢复说明](localization/standalone/README.md)。如需回退，先退出程序，把当前目录移开后恢复完整备份，避免留下新版独有的插件。

**如何区分同一主版本的中文修订版？** 文件名只包含上游版本，中文修订号见发行标签。例如 `v1.6.1-cn.3` 和 `v1.6.1-cn.4` 的完整包同名。请在同一个发行页面下载 ZIP 和 `SHA256SUMS.txt`，核对校验值后再解压。启动器显示的上游版本号不能用来判断中文修订号。

## 这个分支改了什么

- **新增六个插件**。剧情导航、拾取账本、伤害统计、猎首增益追踪、移动方向指示和阿兹莫里鬼火均纳入源码跟踪和中文构建。
- **启动器**。翻译更新提示、进度、错误说明和随包历史公告，保留上游的更新来源与校验逻辑。未知的远程公告和原始错误详情可能保留原文。切换语言和完成下载后仍会显示手动升级提示。旧插件清理会保留本版的地图击杀计数。
- **界面与雷达**。除语言包外，还处理设置、提示、动态拼接片段和插件显示名。首版核对了 420 个雷达目标及 520 条剧情导航文本。保留内部匹配键、图标路径、格式参数和控件 ID。仓库工具支持按中文、英文或编号搜索词缀。
- **中文字体**。附带中文字体和 OFL 授权，按程序目录解析相对路径。构建时生成实际 ImGui 字体图集，检查字形和符号回退。部分窗口改用实际文字宽度布局。
- **自动入库**。AffinityFlow 的个人仓库标题识别兼容英文、简体中文和繁体中文，同时排除中文公会仓库、交易和商店标题。构建会对最终 DLL 检查这些识别规则，避免中文客户端打开仓库后仍被要求选择仓库页。首次使用时打开个人仓库和背包，先按 `Shift+F3` 预览。仓库页名未读全时可展开侧边页签列表。
- **精华定位**。优先使用当前实体坐标，渲染坐标尚未就绪时尝试位置组件和地形高度。地形线索显示在地块中心，有真实目标后隐藏同一地块的重复提示。远处目标卸载后提示上次位置。多处遭遇分别跟踪，近距离连续确认目标消失后清理标记。雷达和精华检测在内存中各保留最近 12 个地图实例的清理记录，回城再返回同一实例时可过滤已完成目标。关闭游戏或禁用对应插件后清空。

### 如何判断精华标记

| 画面提示 | 含义 |
| --- | --- |
| 有精华 | 已检测到有效实体。按 Tab 查看可用坐标。开启晶柱后仍存活的精华怪物会继续显示。 |
| 精华线索 | 只有预加载记录时无法给出坐标。地形标记表示可能位置，“上次位置”是卸载前的记录。游戏尚未提供远处数据时，无法保证进图立刻精确定位。 |
| 已清理 | 当前没有其他可见目标。开启“无精华时自动隐藏窗口”并锁定窗口后，提示会隐藏。 |

汉化报告的覆盖率按英文语言表键计算。没有语言表的插件另做程序集显示文字检查。实时生成的名称、玩家输入和第三方服务返回内容可能保留原文。离线加载和回归测试不能代替实际游戏验证。请自行确认游戏服务规则及使用风险，本项目不保证账号安全。

## 插件清单

本分支首版基于 GameHelper 1.6.1，含 49 个插件。括号内保留原名，方便核对设置与日志。之后的版本以对应发行标签中的清单和更新记录为准。

| 来源和数量 | 插件 |
| --- | --- |
| 随主程序集成 · 13 | 阿玛纳姆虚空提示（`AmanamuVoidAlert`）、异界星图 2（`Atlas2`）、光环追踪（`AuraTracker`）、自动热键触发（`AutoHotKeyTrigger`）、征服者（`Conquerors`）、血条显示（`HealthBars`）、拾取助手（`PickupHelper`）、玩家增益条（`PlayerBuffBar`）、PoB 装备对比（`PoBCompare`）、预加载警报（`PreloadAlert`）、雷达（`Radar`）、祭祀灵火警报（`RitualWispAlert`）、世界绘制（`WorldDrawing`） |
| 中文维护版 · 10 | 自动喝药（`AutoPot`）、精华检测（`EssenceDetector`）、巢裔之血（`Hiveblood`）、掉落估价（`LootValue`）、最近敌人高亮（`NearestEnemyHighlight`）、祭祀助手（`RitualHelper`）、简易状态条（`SimpleBars`）、仓库工具（`StashUtility`）、仓库估价（`StashValueByZx0`）、引路石制作（`WSCrafter`） |
| 社区源码编译 · 22 | 仓库亲和自动入库（`AffinityFlow`）、区域访问记录（`AreaTracker`）、星图招募列表（`AtlasRecruits`）、异界星图总览（`AtlasWorldMap`）、自动药剂（`AutoPotion`）、剧情导航（`CampaignHelper`）、伤害统计（`DPSMeter`）、通货汇兑助手（`ExchangeHelper`）、猎首增益追踪（`HeadhunterTracking`）、只读数据检查器（`Inspector`）、物品规则高亮（`ItemHighlight`）、拾取账本（`LootLedger`）、奖励及仓库估价增强（`LootValuePlus`）、地图击杀计数（`MapKillCounter`）、招募前哨筛选（`OutpostHelper`）、招募前哨记录（`RecruitTracker`）、探险符文推荐（`RemnantRunes`）、侍从状态（`SquireInfo`）、灵魂之井助手（`WellWise`）、移动方向指示（`WhereAreYouGoing`）、阿兹莫里鬼火（`Wisps`）、经验进度条（`XPBar`） |
| 独立发行包 · 4 | 异界星图（`Atlas`）、掉落追踪（`LootTracker`）、符文制作助手（`RunecraftHelper`）、塞克玛试炼助手（`SekhemaHelper`） |

`NinjaPricer` 依赖当前配套核心未提供的价格接口，`TempleSolver` 还需要独立脚本引擎。两者只跟踪上游变化，暂未随包分发。

## 自动更新如何运行

[GitHub Actions 工作流](.github/workflows/upstream-sync-cn.yml) 计划在每小时第 26、56 分钟检查，实际执行时间受队列影响。向 `main` 推送也会触发检查。工作流根据上游版本、源码提交和本分支构建输入决定是否打包。仅修改说明文档且上游未变化时会跳过构建。手动执行默认只发布发生变化的内容，勾选强制发布会为相同主程序版本生成新的中文修订号。

1. **检查来源**。核对主程序稳定版、雷达源码、社区插件提交、独立插件发行附件和中文维护来源。主包未升级时，单个插件变化也可触发构建。仅作参考的仓库不会单独触发发布。
2. **隔离构建**。只读 Windows 任务校验 SHA-256，解压干净主包，按清单锁定的提交编译源码。中文维护插件在临时目录三方合并，保留本仓库改动。上游项目文件不会直接覆盖本地构建脚本。
3. **汉化与验证**。应用词典、翻译记忆和显示规则。校验语言占位符、剧情攻略、雷达标签、精华状态、字体图集、插件加载及两个包的共享文件。对最终启动器测试三语切换、升级警告、历史公告和旧插件清理。源码冲突、缺译、资源不符或测试失败时停止发布，审查资料见对应运行的 `audit` 附件。
4. **发布与记录**。独立任务再次读取 ZIP，生成校验清单与更新说明。检查主分支未变化、草稿的三个附件与本地摘要一致后公开发行版，随后回写上游清单、汉化报告和更新记录。检查未发现变化时跳过编译和发布。

### 在自己的复刻仓库中检查自动更新

1. 打开自己仓库的 **Actions** 页面，核对仓库所有者和工作流内容。若出现复刻仓库提示，先启用仓库的 Actions，再打开“中文版上游同步与发布”，确认工作流本身也已启用。仅凭手动运行成功无法确认定时检查已生效。
2. 在运行列表按事件筛选。`push` 表示推送触发，`schedule` 表示定时触发，`workflow_dispatch` 表示手动触发。GitHub 的定时任务使用默认分支，请确认默认分支是 `main`。
3. 打开运行摘要查看“上游检查”。显示“未发现可发布的变化”时，后续构建和发布会正常跳过。临时需要检查时可选 **Run workflow**，保持“强制发布”未勾选，避免重复发布。

## 维护译文

- 主界面和各插件的语言表覆盖放在 `localization/overlays/`，新增通用术语放在 `localization/tm/zh-CN.json`。同一英文有多个译法时优先按插件单独翻译。
- 启动器的固定文字、动态模板和历史公告放在 `localization/launcher.json`。保留模板的参数编号，构建会验证替换后的路径、版本和多行错误信息。
- 程序集里的显示文字使用 `localization/visible.json`、`localization/literals/` 和 `scripts/display_text.py`。`localization/reviewed-display.json` 只记录经核对无需翻译的片段。
- 雷达对应 `localization/radar/`，仓库词缀对应 `localization/stash-mods.json`。保留原始匹配键及格式占位符。新英文无法可靠套用已有译文时，查看 `localization-report.json`、`visible-remaining.json` 或 `missing-guide.json` 补译后再构建。

## 本地构建

在干净的仓库根目录使用 Windows x64、PowerShell 7.5 或更高版本、Git、Python 3.12 和 .NET 10 SDK。上游巡检还需要已登录的 GitHub CLI。构建会修改临时主包并清理上游已弃用的插件，**请勿把日常使用的安装目录传给构建脚本**。

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$env:PYTHONUTF8 = '1'
python -m unittest discover -s scripts -v
$version = (Get-Content upstream-sources.json -Raw | ConvertFrom-Json).baseDistribution.trackedVersion
$stage = Join-Path $PWD ('work/build-' + [guid]::NewGuid().ToString('N'))
python scripts/supply.py prepare work/cache "$stage/host"
$cache = (Resolve-Path work/cache).Path
$options = @{
    GameHelperDir = "$stage/host"
    OutputDir = "$stage/dist"
    PackageVersion = $version
    StandaloneArchiveDir = $cache
    UpstreamZipPath = "$cache/GameHelper-$version-full.zip"
    LocalizationReport = "$stage/dist/localization-report.json"
    RunSimplifier = $true
    CreateZip = $true
}
& ./scripts/build-and-package.ps1 @options
Get-ChildItem "$stage/dist/*.zip"
```

构建后可单独复查启动器。以下命令离线读取最终 DLL，在临时目录中运行两次旧插件清理，并生成使用示例版本号的界面预览。不会启动游戏或下载更新。

```powershell
dotnet run --project tools/LauncherPatch -c Release --no-build -- verify "$stage/host" localization/launcher.json "$stage/launcher-report.json" "$stage/launcher-preview.png"
```

如需单独巡检，运行 `pwsh -File scripts/check-upstream.ps1`。默认将检查结果写到 `work/upstream-check.json`，不会改写已发布的版本清单。
