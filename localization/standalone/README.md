# 独立插件中文资源

完整包和插件包已在 `Plugins` 下放好对应的中文文件。正常安装无需操作此目录。

如果单独替换过某个插件，可用这里的资源恢复中文。先关闭 GameHelper，并备份该插件的语言文件。核对插件 `plugin.json` 的版本与本次发行标签下 `upstream-sources.json` 中的 `standaloneBundle.plugins` 一致，再把所需的 `<插件名>/Localization/zh-CN.json` 复制到 `Plugins/<插件名>/Localization/`，重启后选择简体中文。

| 目录 | 适用范围 |
| --- | --- |
| Atlas | 独立版异界星图。与 Atlas2 建议只启用一个。 |
| LootTracker | 独立版掉落追踪。价格单位和统计字段须与插件版本一致。 |
| RunecraftHelper | 独立版符文制作助手。旧版中文定制项目的校准选项另有译文。 |
| SekhemaHelper | 独立版塞克玛试炼助手。 |
| RitualHelper | 仅为历史独立版 1.0.0 保留。整包中的祭祀助手使用中文维护版，请保留它自带的文件。 |

不要将整个 `Optional-zh-CN` 目录复制到 `Plugins`。单独换语言文件只能恢复资源表中的译文，程序集内的界面文字需要使用配套的中文版插件。
