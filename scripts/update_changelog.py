"""Verify a Windows build in a fresh checkout and prepare the release record."""
from __future__ import annotations

import argparse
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


def validate_counts(full_zip, summary):
    # Recount language keys from the actual release, independent of build log text.
    with ZipFile(full_zip) as archive:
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
    rows = [f"## [{info['tag']}] - {info['checkedUtc'][:10]}", '',
            f"本版基于 GameHelper {info['version']}，包含 {count} 个插件。建议用完整包更新主程序、中文字体和插件。", '']
    if 'lastBuildFingerprint' not in base:
        rows += ['### 本分支首版', '',
                 '- 新增剧情导航、拾取账本、伤害统计、猎首增益追踪、阿兹莫里鬼火和移动方向指示。',
                 '- 雷达显示中文目标名，保留内部识别键。仓库支持按中英文词缀或编号搜索。',
                 '- 精华检测使用可用的远距坐标，区分未定位线索、正在进行的遭遇和已清理位置。',
                 '- 新安装默认简体中文与 18 px 字体。已有配置优先，更新时请保留个人配置和布局。', '']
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
             f"- {count} 个插件均通过 CLR 加载检查，字体图集和精华离线回归测试通过。语言包统计不涵盖游戏实时生成的所有文字。",
             f"- 主包提交 `{base['releaseCommit'][:12]}`，雷达源码 `{base['trackedCommit'][:12]}`。", '',
             '### 下载与安装', '',
             '关闭程序，备份原目录。完整包解压后运行 `GameHelper.exe`。插件包适用于相同版本的中文主程序，单独覆盖插件包不会更新主程序。', '',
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
    labels = validate_counts(packages[1], report['summary'])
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
