"""Audit finalized assemblies and language files. Never rewrite internal recognition keys."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from sync import ROOT, save

LATIN = re.compile(r'[A-Za-z]{2}')
CJK = re.compile(r'[一-鿿]')
# Only these literal names are allowed to reach ImGui without a translation.
NAMES = {'github.com/Gordin/GameHelper2', 'https://github.com/owner/repo', 'poe.ninja', 'poe2scout'}
TERMS = {'PoB', 'ID', 'ViGEm：', 'poe.ninja'}
# Check mixed captions too. Never apply blanket replacement rules to paths,
# hidden IDs, diagnostic field names or the English instructions for PoB.
UNLOCALIZED = re.compile(
    r'(?<![A-Za-z0-9_./\\])(?:POIs?|Boss(?:es)?|Radar|maphack|AutoQuit|Amanamu|'
    r'Overlay|Hiveblood|Genesis Tree|NO PRICE|Buff|Debuff|Mod|Auto ?Hotkey Trigger|'
    r'SimpleBars|HealthBars)(?![A-Za-z0-9_./\\])|蜂血', re.I | re.ASCII)


def read(file):
    return json.loads(file.read_bytes())


def caption(text):
    # In .NET a numeric format such as {0:0.##} is unrelated to ImGui IDs.
    return re.sub(r'\{\d+[^{}]*\}', '', text).split('##', 1)[0].strip()


def needs_translation(value):
    text = caption(value)
    return (not value.strip() or bool(UNLOCALIZED.search(text)) or
            bool(LATIN.search(text) and not CJK.search(text) and value.strip() not in TERMS))


def examine(row, translated):
    value = row['Value']
    text = caption(value)
    if not LATIN.search(text) or text in NAMES:
        return None
    if row['Kind'] == 'direct':
        return 'direct'
    if value in translated:
        return None
    # Localizers consume both stable IDs and English fallback sentences. Matching English
    # resources already have a zh-CN partner. Check multiword helper arguments and
    # interpolated UI fragments in addition to literal arguments of ImGui calls.
    sink = row['Sink']
    if sink.startswith(('Path.', 'DateTime.', 'String.StartsWith', 'String.Contains', 'String.op_',
                        'String.Equals', 'String.get_Length', 'StringBuilder.', 'Dictionary', 'Regex.',
                        'MapInfo.', 'RateStore.', 'AhkText.', 'NinjaLeague.', 'String.Replace')):
        return None
    if row['Method'] == 'DumpCurrentAreaDiagnosticPaths':
        return None
    if re.search(r'https?://|^(?:yyyy|HH:mm|dd MMM|h\\:mm)|^Metadata/|^\[GameOverlay\.', text):
        return None
    if (row['Kind'] in ('fragment', 'format') and re.search(r'\s', value) or
            re.search(r'[A-Za-z]{2}[^\w./-]+[A-Za-z]{2}', text)):
        return 'dynamic'
    return None


def language_gaps(folder):
    en_path = folder / 'Localization/en-US.json'
    zh_path = en_path.with_name('zh-CN.json')
    en = read(en_path) if en_path.is_file() else {}
    zh = read(zh_path) if zh_path.is_file() else {}
    valid, gaps = {}, []
    for key in sorted(en.keys() | zh.keys()):
        original = en.get(key)
        rendered = zh.get(key, '').strip()
        if needs_translation(rendered):
            gaps.append({'key': key, 'en': original, 'zh': rendered})
        elif original is not None:
            valid[original] = rendered
    return valid, gaps


def audit(host, scan, accepted):
    expected = {p.name for p in (host / 'Plugins').iterdir() if p.is_dir()} | {'_root', '_app'}
    if set(scan) != expected:
        raise ValueError('Incomplete assembly audit: ' + str(set(scan) ^ expected))
    root_zh = read(host / 'Localization/zh-CN.json')
    counts = Counter()
    gaps = []
    for plugin, rows in scan.items():
        if plugin == '_app':
            translated = {}
        else:
            folder = host if plugin == '_root' else host / 'Plugins' / plugin
            translated, language = language_gaps(folder)
            for entry in language:
                gaps.append(dict(plugin=plugin, reason='language', **entry))
            if plugin != '_root' and not CJK.search(root_zh.get('plugin.display.' + plugin, '')):
                gaps.append(dict(plugin=plugin, reason='plugin-name'))
        for row in rows:
            reason = examine(row, translated)
            if reason == 'dynamic' and row['Value'] in accepted.get(plugin, {}).get(row['Method'], []):
                counts['reviewed'] += 1
                continue
            if reason:
                gaps.append(dict(plugin=plugin, reason=reason, **row))
            elif row['Kind'] == 'direct':
                counts['brandUrlOrHidden'] += 1
    return {'assemblies': len(scan), 'pluginNames': len(expected)-2,
            'displayRules': sum(map(len, read(ROOT / 'localization/visible.json').values())),
            'reviewedDynamic': counts['reviewed'], 'brandUrlOrHidden': counts['brandUrlOrHidden'],
            'pending': len(gaps), 'issues': gaps}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('host', type=Path)
    ap.add_argument('scan', type=Path)
    ap.add_argument('report', type=Path)
    ap.add_argument('--launcher', type=Path, help='Readback checks on the finalized GameHelper.App.dll')
    args = ap.parse_args()
    summary = audit(args.host, read(args.scan), read(ROOT / 'localization/reviewed-display.json'))
    report = read(args.report)
    report['displayAudit'] = summary
    if args.launcher:
        report['launcherAudit'] = read(args.launcher)
    report['schemaVersion'] = 2
    save(args.report, report)
    print(f"Display audit: {summary['assemblies']} assemblies, {summary['pending']} pending.")
    if summary['pending']:
        raise ValueError(f'Review missing UI translations in {args.report} before publishing')


if __name__ == '__main__':
    main()
