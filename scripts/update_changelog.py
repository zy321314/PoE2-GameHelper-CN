"""Verify a Windows build in a fresh checkout and prepare the release record."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZipFile

from sync import ROOT, changed_sources, checked, fingerprint, save, VERSION
from supply import digest
from verify_release import check_zip, compare_shared


def read(path):
    return json.loads(path.read_bytes())


def validate(lock, info, report):
    base = lock['baseDistribution']
    version = checked(VERSION, info['version'])
    checked('v' + re.escape(version) + r'-cn(?:\.[0-9]+)?', info['tag'])
    if (not info['build'] or version != base['trackedVersion'] or info['checkedUtc'] != lock['lastCheckedUtc']
            or info['inputHash'] != fingerprint(lock)):
        raise ValueError('Stale plan: check the locked inputs again')
    count = len(set(base['bundledPlugins']) | set(lock['cnPlugins']) | set(lock['communityPlugins'])
                | set(lock['standaloneBundle']['plugins']))
    s, ui = report['summary'], report['displayAudit']
    if (report['schemaVersion'] != 2 or report['upstreamVersion'] != version or report['dryRun']
            or s['untranslatedKeys'] or s['rootUntranslatedCount'] or s['coveragePercent'] != 100
            or s['translatedKeys'] != s['enKeys'] or s['rootTranslatedKeys'] != s['rootEnKeys']
            or not s['rootEnKeys'] or not s['enKeys'] or ui['assemblies'] != count + 2
            or ui['pluginNames'] != count or ui['pending'] or ui['issues']
            or ui['displayRules'] != sum(map(len, read(ROOT / 'localization/visible.json').values()))):
        raise ValueError('The translated build did not pass all checks')
    return count


def validate_launcher(archive, audit, count):
    catalog = read(ROOT / 'localization/launcher.json')
    releases = json.loads(archive.read('changelog-history.json'))['releases']
    lines = sum(bool(s.strip()) for entry in releases for s in entry['changelog'])
    dll = archive.read('GameHelper.App.dll')
    literals = [*catalog['ui'].values(), *catalog['history'].values()]
    if (not lines or audit['historyLines'] != lines or audit['releases'] != len(releases)
            or audit['defaultLanguage'] != 'zh-CN' or audit['languages'] != ['zh-CN', 'en', 'de']
            or audit['captions'] != len(catalog['ui']) or audit['templates'] != len(catalog['templates'])
            or audit['pluginsPreserved'] != count or audit['cleanupRuns'] != 2
            or audit['assertions'] < len(literals) + len(catalog['templates']) + lines + 2 * count
            or audit['sha256'] != hashlib.sha256(dll).hexdigest()
            or any(v.encode('utf-16le') not in dll for v in literals)):
        raise ValueError('Launcher verification does not match the packaged assembly and history')


def validate_counts(full_zip, summary, launcher, count):
    # Recount language keys from the actual release, independent of build log text.
    with ZipFile(full_zip) as archive:
        validate_launcher(archive, launcher, count)
        counts = {n: len(json.loads(archive.read(n))) for n in archive.namelist()
                  if n.endswith('Localization/en-US.json')}
        root = counts.pop('Localization/en-US.json')
        if root != summary['rootEnKeys'] or sum(counts.values()) != summary['enKeys']:
            raise ValueError('Language report does not match the package')
        def leaves(tree):
            return sum(map(leaves,tree.values())) if isinstance(tree,dict) else 1
        return sum(leaves(json.loads(archive.read(n))) for n in archive.namelist()
                   if n.startswith('Plugins/Radar/') and n.endswith('_tgt_files.txt'))


def notes(info, lock, report, count, labels):
    base = lock['baseDistribution']
    s, ui = report['summary'], report['displayAudit']
    app = report['launcherAudit']
    rows = [f"## [{info['tag']}] - {info['checkedUtc'][:10]}", '',
            f"本版基于 GameHelper {info['version']}，包含 {count} 个插件。建议用完整包更新主程序、中文字体和插件。", '']
    if 'lastBuildFingerprint' not in base:
        rows += ['### 本分支首版', '',
                 '- 新增剧情导航、拾取账本、伤害统计、猎首增益追踪、阿兹莫里鬼火和移动方向指示。',
                 '- 雷达显示中文目标名，保留内部识别键。仓库支持按中英文词缀或编号搜索。',
                 '- 精华检测使用可用的远距坐标，区分未定位线索、正在进行的遭遇和已清理位置。',
                 '- 新安装默认简体中文与 18 px 字体。已有配置优先，更新时请保留个人配置和布局。', '']
    if base.get('lastCnReleaseTag') == 'v1.6.1-cn.3':
        rows += ['### 启动器与界面更新', '',
                 '- 启动器默认显示简体中文，右上角可切换英语、德语和简体中文。更新提示会说明安装原版可能覆盖中文文件。',
                 '- 汉化版本、下载进度和历史公告。切换语言和下载完成后保留手动升级提示，未知的远程公告和原始错误详情继续显示原文。',
                 '- 在隔离目录连续运行两次旧插件清理，确认地图击杀计数等所有随包插件及测试配置均保留。',
                 '- 修正雷达区域标题中的占位符，统一兴趣点、首领、巢裔之血和特殊怪物血条等用语，补充 PoB 操作对照。',
                 '- 精华线索改标在地块中心，真实目标和已清理位置会去除同一地块的重复提示。先看到空地也不会挡住稍后载入的真实目标。',
                 '- 雷达和精华检测会记住近期地图实例的清理记录，减少回城再返回后出现旧提示的情况。只有预加载线索时仍无法精确定位。',
                 '- 四个独立插件的中文恢复文件与包内实际译文同步。新增中英混排漏译检查。',
                 '- **请用完整包更新启动器。** 如要保留中文，遇到原版更新提示时请选择“跳过更新并启动”。', '']
    if base.get('lastCnReleaseTag') == 'v1.6.1-cn.4':
        rows += ['### 自动入库仓库识别修复', '',
                 '- AffinityFlow 的标题备用识别补充简繁中文个人仓库名称，处理已打开中文仓库仍提示选页的识别缺口。',
                 '- 同步补充公会仓库、交易与商店的中文排除规则，仓库标题、背包标题与搜索控件不再作为页签名称候选。',
                 '- 修复随每次上游源码构建自动应用，对最终 DLL 执行 141 项仓库识别断言。未知的上游结构变化会停止构建，等待审查。',
                 '- 使用前打开个人仓库与背包，可按 Shift+F3 预览。离线识别检查不代表已在所有游戏界面中实测。', '']
    changed = [c for c in info['changes'] if c['kind'] != 'reference']
    if changed:
        rows += ['### 更新来源', '']
        for change in changed:
            rows.append(f"- {change['name']}（{change['repo']}）从 `{change['from'][:12]}` 更新到 `{change['to'][:12]}`。")
        rows.append('')
    elif 'lastBuildFingerprint' in base:
        rows += ['本次沿用已锁定的上游版本，重新构建中文维护版。', '']
    rows += ['### 构建检查', '',
             f"- 主程序语言包 {s['rootTranslatedKeys']}/{s['rootEnKeys']} 键，插件语言包 {s['translatedKeys']}/{s['enKeys']} 键，翻译记忆库补齐 {s['tmFilledKeys'] + s['rootTmFilled']} 键。",
             f"- 校验了 {labels} 个雷达目标，扫描 {ui['assemblies']} 个程序集，维护 {ui['displayRules']} 条显示规则。",
             f"- 验证了启动器三语切换、{app['releases']} 个版本的 {app['historyLines']} 条更新记录，以及两次旧插件清理。",
             f"- {count} 个插件均通过 CLR 加载检查，字体图集、精华和自动入库仓库识别离线回归测试通过。语言包统计不涵盖游戏实时生成的所有文字。",
             f"- 主包提交 `{base['releaseCommit'][:12]}`，雷达源码 `{base['trackedCommit'][:12]}`。", '',
             '### 下载与安装', '',
             '退出程序并备份原目录。完整包解压后运行 `GameHelper.exe`。插件包仅适用于同版中文主程序，单独覆盖插件包不会更新主程序和启动器。', '',
             '可用 `SHA256SUMS.txt` 核对两个压缩包。请自行确认游戏服务规则，离线测试不代表游戏内实测。', '']
    return '\n'.join(rows) + '\n'


def prepare(plan, products, repo=ROOT):
    info = read(plan / 'upstream-check.json')
    lock = read(plan / 'upstream-sources.json')
    report = read(products / 'localization-report.json')
    if info['changes'] != changed_sources(read(repo / 'upstream-sources.json'), lock):
        raise ValueError('Upstream changes do not match the plan')
    count = validate(lock, info, report)
    version = info['version']
    packages = [products / f'PoE2-GameHelper-CN-{name}-{version}.zip' for name in ('Plugins','Full')]
    compare_shared(*(check_zip(p, version, lock) for p in packages))
    labels = validate_counts(packages[1], report['summary'], report['launcherAudit'], count)
    entry = notes(info, lock, report, count, labels)
    log = repo / 'CHANGELOG.md'
    prior = log.read_text('utf-8-sig')
    if f"## [{info['tag']}]" in prior:
        raise ValueError('Release already recorded')
    head = ('# 中文版更新记录\n\n每次发布后记录来源、汉化和测试结果。同一主程序版本的独立更新依次使用 `-cn.2`、`-cn.3` 等后缀。\n\n')
    log.write_text(head + entry + prior[prior.index('## ['):], encoding='utf8', newline='\n')
    (repo / 'release-notes.md').write_text(entry, encoding='utf8', newline='\n')
    hashes = {p.name: digest(p) for p in packages}
    (products / 'SHA256SUMS.txt').write_text(''.join(f'{value}  {key}\n' for key, value in hashes.items()),
                                           encoding='ascii', newline='\n')
    report['packages'] = hashes
    report['releaseTag'] = info['tag']
    report['radarLabels'] = labels
    lock['baseDistribution'].update(lastSyncUtc=info['checkedUtc'], lastCnReleaseTag=info['tag'],
                                    lastBuildFingerprint=info['inputHash'],
                                    lastLocalizationCoveragePercent=report['summary']['coveragePercent'])
    save(repo / 'upstream-sources.json', lock)
    save(repo / 'localization-report.json', report)
    print(entry)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('plan', type=Path)
    parser.add_argument('products', type=Path)
    args = parser.parse_args()
    prepare(args.plan, args.products)
