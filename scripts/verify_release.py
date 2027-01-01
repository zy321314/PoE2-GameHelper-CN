"""Check the actual release ZIPs before publication. No installed client is needed."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
from zipfile import ZipFile

from audit_display import needs_translation


ROOT = Path(__file__).resolve().parents[1]
UNSAFE = re.compile(
    r'(^|/)(\.git(hub)?|configs?|backups?|bak|logs?|cache|temp|userdata|saves?|profiles?)(/|$)'
    r'|(^|[./_-])(bak|backup|old|orig|tmp|cache|log|ini|pdb|user|dmp|zip|7z|rar)([./_-]|$)'
    r'|(^|/)([^/]*settings|prices|leagues|price_cache|tempfilelocations|inventory_dump|expedition_planner_log)\.[^/]+$',
    re.I,
)
EXECUTABLES = {'GameHelper.exe', 'GameHelper.App.exe', 'Plugins/PoBCompare/Worker/PobWorker.exe'}
FORMAT = re.compile(r'(?<!\{)\{\d+[^{}]*\}')


def check_path(name):
    parts = name.rstrip('/').split('/')
    if (not name or any(p in ('', '.', '..') or p.endswith((' ', '.')) or
            re.fullmatch(r'(con|nul|prn|aux|com[1-9]|lpt[1-9])(\..*)?', p, re.I) for p in parts) or ':' in name
            or '\\' in name or UNSAFE.search(name)):
        raise ValueError(f'Personal, backup or unsafe path: {name}')
    if name.endswith('/'):
        return
    if name.lower().endswith('.exe') and name not in EXECUTABLES:
        raise ValueError(f'Unexpected executable: {name}')
    if name.lower().endswith('.txt') and not (name.startswith('licenses/') or
            re.fullmatch(r'Plugins/Radar/(boss_arena|important|stairs)_tgt_files\.txt', name)):
        raise ValueError(f'Unexpected text file: {name}')
    if name != 'LICENSE' and PurePosixPath(name).suffix.lower() not in {
            '.json', '.dll', '.exe', '.lua', '.png', '.ttf', '.md', '.txt', '.tsv'}:
        raise ValueError(f'Unexpected file type: {name}')


SHARED_ASSETS = {
    'fonts/GameHelperCN-Medium.ttf': 'localization/fonts/GameHelperCN-Medium.ttf',
    'licenses/GameHelperCN-OFL.txt': 'localization/fonts/OFL.txt',
}
REQUIRED_ASSETS = (
    'StashUtility/Data/jewel_mod_ranges.json', 'Radar/icons.png', 'EssenceDetector/beast_spirit.tsv', 'RitualHelper/item_names.json',
    'CampaignHelper/Data/areas.json', 'CampaignHelper/Data/guide.json',
    'CampaignHelper/Data/EXILE-UI-LICENSE.md', 'CampaignHelper/Data/PROVENANCE.md',
    'LootLedger/default-art.json', 'WellWise/data/well_of_souls_tiers.json',
    'PoBCompare/Worker/PobWorker.exe', 'PlayerBuffBar/SkillIcons.png',
    'RunecraftHelper/expedition2_recipes.json', 'RunecraftHelper/relic_mods_en.json',
)


def shared(name):
    return name in SHARED_ASSETS or name.startswith(('Plugins/', 'Optional-zh-CN/'))


def validate_languages(z, names):
    folders = {n.rsplit('/', 1)[0] for n in names if n.endswith(('Localization/en-US.json', 'Localization/zh-CN.json'))
               and not n.startswith('Optional-zh-CN/')}
    for folder in sorted(folders):
        name = folder + '/en-US.json'
        en = json.loads(z.read(name)) if name in names else {}
        zh = json.loads(z.read(folder + '/zh-CN.json'))
        for key in sorted(en.keys() | zh.keys()):
            text = zh.get(key, '').strip()
            if needs_translation(text) or (key in en and sorted(FORMAT.findall(en[key])) != sorted(FORMAT.findall(text))):
                raise ValueError(f'Missing or malformed translation: {folder} {key}')


def validate_recovery(z, plugins):
    for name in plugins:
        suffix = f'{name}/Localization/zh-CN.json'
        if z.read('Optional-zh-CN/' + suffix) != z.read('Plugins/' + suffix):
            raise ValueError(f'Stale standalone translation: {name}')
    # The historical standalone plugin has its own captions for the same keys.
    legacy = 'RitualHelper/Localization/zh-CN.json'
    if json.loads(z.read('Optional-zh-CN/' + legacy)) != json.loads((ROOT / 'localization/standalone/RitualHelper/zh-CN.json').read_bytes()):
        raise ValueError('Incorrect legacy RitualHelper translation')


def check_zip(path, version, lock):
    bundle = lock['standaloneBundle']
    if bundle['distribution'] != version or version != lock['baseDistribution']['trackedVersion']:
        raise ValueError('Wrong distribution lock')
    with ZipFile(path) as z:
        if (len(z.infolist()) > 10000 or sum(f.file_size for f in z.infolist()) > 1_500_000_000
                or any(stat.S_ISLNK(f.external_attr >> 16) for f in z.infolist())):
            raise ValueError(f'Unexpected size or link in {path}')
        names = z.namelist()
        if len(names) != len({s.casefold() for s in names}):
            raise ValueError(f'Duplicate files in {path}')
        for name in names:
            check_path(name)
        full = 'GameHelper.exe' in names
        if full != ('-Full-' in path.name):
            raise ValueError(f'Wrong archive layout: {path}')
        if not full and any(not shared(n) for n in names):
            raise ValueError(f'Unexpected client file in plugin archive: {path}')
        if full:
            state = json.loads(z.read('update.state.json'))
            if (state['lastVersion'] != version or state['packageHash'].lower() != bundle['baseSHA256']
                    or json.loads(z.read('update.package.json'))['packageHash'] != state['packageHash']):
                raise ValueError('Wrong distribution metadata')
            for name in ('GameHelper.exe', 'GameHelper.dll', 'GameHelper.App.exe', 'GameHelper.App.dll',
                         'Localization/zh-CN.json', 'fonts/DejaVuSans.ttf', 'fonts/unifont.ttf', 'cimgui.dll'):
                if not z.getinfo(name).file_size:
                    raise ValueError(f'Empty host component: {name}')
        for name, source in SHARED_ASSETS.items():
            if z.read(name) != (ROOT / source).read_bytes():
                raise ValueError(f'Unexpected shared asset: {name}')
        expected = (set(lock['baseDistribution']['bundledPlugins']) | set(lock['cnPlugins'])
                    | set(lock['communityPlugins']) | set(bundle['plugins']))
        actual = {n.split('/')[1] for n in names if n.startswith('Plugins/')}
        if actual != expected:
            raise ValueError(f'Plugin set mismatch: missing={expected-actual}, unexpected={actual-expected}')
        for name in expected:
            dll = 'AutoPot' if name == 'Autopot' else name
            if not z.getinfo(f'Plugins/{name}/{dll}.dll').file_size:
                raise ValueError(f'Empty plugin: {name}')
        for name in REQUIRED_ASSETS:
            data = z.read('Plugins/' + name)
            if not data or (name.endswith('.json') and not json.loads(data)):
                raise ValueError(f'Empty plugin resource: {name}')
        for name, pin in bundle['plugins'].items():
            folder = f'Plugins/{name}/'
            meta = json.loads(z.read(folder + 'plugin.json'))
            if meta['name'] != name or meta['version'] != pin['version']:
                raise ValueError(f'Wrong release for {name}')
        for resource, pin in lock['resources'].items():
            if hashlib.sha256(z.read('Plugins/' + resource)).hexdigest() != pin['sha256']:
                raise ValueError('Unexpected data asset: ' + resource)
        validate_languages(z, names)
        validate_recovery(z, bundle['plugins'])

        def labels(value):
            if isinstance(value, dict):
                for v in value.values():
                    yield from labels(v)
            else:
                yield value

        count = 0
        for kind, minimum in [('boss_arena', 23), ('important', 390), ('stairs', 7)]:
            targets = list(labels(json.loads(z.read(f'Plugins/Radar/{kind}_tgt_files.txt'))))
            if len(targets) < minimum or any(not re.search(r'[一-鿿]', text) for text in targets):
                raise ValueError(f'Incomplete radar translation: {kind}')
            count += len(targets)
        # Reading every entry verifies CRCs. Compare shared bytes between ZIPs below.
        files = {n: hashlib.sha256(z.read(n)).digest() for n in names if not n.endswith('/')}
        print(f'OK: {path.name}, {len(expected)} plugins, {count} radar labels, {len(files)} files, SHA256={hashlib.sha256(path.read_bytes()).hexdigest()}')
        return files


def compare_shared(plugins, full):
    expected = {n: h for n, h in full.items() if shared(n)}
    if plugins != expected:
        raise ValueError(f'Plugin and full archive differ: {sorted(n for n in expected.keys() | plugins.keys() if plugins.get(n) != expected.get(n))}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--version', required=True)
    parser.add_argument('archives', nargs=2, type=Path, metavar=('PLUGINS', 'FULL'))
    args = parser.parse_args()
    lock = json.loads((ROOT / 'upstream-sources.json').read_bytes())
    compare_shared(*(check_zip(path, args.version, lock) for path in args.archives))
