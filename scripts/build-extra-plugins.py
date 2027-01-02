#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build selected sources from the unified lockfile, without executing external project targets."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from display_text import localize_targets, patch_new_plugins

REFS = [
    'GameHelper', 'GameOffsets', 'ImGui.NET', 'ClickableTransparentOverlay',
    'Newtonsoft.Json', 'Coroutine', 'ProcessMemoryUtilities', 'SkiaSharp',
    'Vortice.Mathematics', 'Vortice.Direct3D11', 'SharpGen.Runtime',
]

EXTRA_TRAD = set('裡裏祕砲佈臺檯颱噁妳牠摺彙迴閒鉅啓爲眞衆羣於餘佔併採託祇溼汙錶捲昇讚藉穀慾誌製鬆齣闆夥樑籤盪矇濛薑癥徵喫牀鑑係繫衝範準麵髮發乾後隻鐘鍾曆歷劃雲鬥鍊願恆況淨涼減決')
FMT_RE = re.compile(r'(?<!\{)\{\d+[^{}]*\}')


def load_json(p: Path):
    return json.loads(p.read_bytes().decode('utf-8-sig'))


def check_trad(text: str, ctx: str):
    bad = sorted(set(c for c in text if c in EXTRA_TRAD))
    if bad:
        raise ValueError(f'Traditional Chinese chars {bad} in {ctx}')


def git_rev(repo_dir: Path) -> str:
    return subprocess.check_output(['git', '-C', str(repo_dir), 'rev-parse', 'HEAD'], text=True).strip()


def clean(path):
    return not subprocess.check_output(['git', '-C', str(path), 'status', '--porcelain', '--untracked-files=all']).strip()


def resolve_repo(meta: dict, cache_dirs: list[Path], work_src: Path) -> Path:
    folder = meta['repo'].replace('/', '--')
    expected = meta['commit']
    if not re.fullmatch(r'[a-f0-9]{40}', expected) or not re.fullmatch(r'[\w.-]+/[\w.-]+', meta['repo']):
        raise ValueError('Expected a locked GitHub repository and a full SHA')
    for cdir in cache_dirs:
        cand = cdir / folder
        if meta['repo'] == 'MordWraith/Gamehelper' and (cdir / 'Host').is_dir():
            cand = cdir / 'Host'
        if cand.is_dir() and (cand / '.git').exists():
            rev = git_rev(cand)
            if rev == expected and clean(cand):
                return cand
    dst = work_src / (folder + '-' + expected)
    if dst.is_dir() and (dst / '.git').exists():
        if git_rev(dst) == expected and clean(dst):
            return dst
        shutil.rmtree(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    # Fetch exact pinned commit cleanly (works even if branch moves forward later).
    subprocess.run(['git', 'init', '-q', str(dst)], check=True)
    url = f"https://github.com/{meta['repo']}.git"
    subprocess.run(['git', '-C', str(dst), 'remote', 'add', 'origin', url], check=True)
    r = subprocess.run(['git', '-C', str(dst), 'fetch', '--depth', '1', 'origin', expected], capture_output=True, text=True)
    if r.returncode != 0:
        # Fallback if server disallows direct SHA fetch: shallow clone default branch then checkout/verify
        shutil.rmtree(dst)
        subprocess.run(['git', 'clone', '--depth', '1', url, str(dst)], check=True)
    else:
        subprocess.run(['git', '-C', str(dst), 'checkout', '-q', 'FETCH_HEAD'], check=True)
    rev = git_rev(dst)
    if rev != expected:
        raise RuntimeError(f"{meta['repo']} commit mismatch: got {rev}, expected {expected}")
    return dst


def find_cs_root(plugin_root: Path) -> Path:
    if (plugin_root / 'Source').is_dir():
        return plugin_root / 'Source'
    if (plugin_root / 'src').is_dir():
        return plugin_root / 'src'
    return plugin_root


def apply_custom_patches(name: str, code: dict[str, str]):
    if name == 'AffinityFlow':
        # The upstream title fallback recognizes English only. Keep recognition
        # separate from translated display text, including foreign-panel guards.
        source = code['StashMemory.cs']
        start = source.index('    internal static bool IsPersonalStash(string id, string title)')
        end = source.index('    private bool BindHandle()', start)
        original = source[start:end]
        for anchor in ('title.Equals("Personal Stash"', 'title.Equals("Guild Stash"',
                       'private static bool IsForeignPanel', 'private static string NormalizeId'):
            assert anchor in original, f'AffinityFlow recognition changed: {anchor}'
        source = source[:start] + '''    internal static bool IsPersonalStash(string id, string title) =>
        PanelLabels.IsPersonalStash(id, title);

    private static bool IsForeignPanel(string id, string title) =>
        PanelLabels.IsForeignPanel(id, title);

''' + source[end:]
        start = source.index('    private static bool IsTabLabel(string label) =>')
        end = source.index('    internal Dictionary<nint, Slot> VisibleSlots(', start)
        assert 'Stash Tab Settings' in source[start:end], 'AffinityFlow tab-label filter changed'
        source = source[:start] + '''    private static bool IsTabLabel(string label) =>
        PanelLabels.IsTabLabel(label);

''' + source[end:]
        code['StashMemory.cs'] = source
        code['PanelLabels.cs'] = (Path(__file__).resolve().parents[1] /
                                  'plugins/AffinityFlow/PanelLabels.cs').read_text(encoding='utf-8')
    elif name == 'WellWise':
        code['WellWiseCore.cs'] = (
            code['WellWiseCore.cs']
            .replace('return "Prefix";', 'return "前缀";')
            .replace('return "Suffix";', 'return "后缀";')
        )
    elif name == 'ExchangeHelper':
        code['ExchangeHelperSettings.cs'] = code['ExchangeHelperSettings.cs'].replace(
            'public bool SellAutoCopy = true;', 'public bool SellAutoCopy = false;'
        )
    elif name == 'MapKillCounter':
        s = code['MapKillCounterCore.cs']
        assert 'OverlayLocalization.L(english, german)' in s
        s = s.replace('OverlayLocalization.L(english, german)', 'english')
        s = s.replace('this.DrawKillLine(killCounts, "N",', 'this.DrawKillLine(killCounts, "普通",')
        s = s.replace('this.DrawKillLine(killCounts, "M",', 'this.DrawKillLine(killCounts, "魔法",')
        s = s.replace('this.DrawKillLine(killCounts, "R",', 'this.DrawKillLine(killCounts, "稀有",')
        s = s.replace('this.DrawKillLine(killCounts, "U",', 'this.DrawKillLine(killCounts, "传奇",')
        code['MapKillCounterCore.cs'] = s
    elif name == 'AutoPotion':
        s_norm = code['AutoPotionCore.cs'].replace('\r\n', '\n')
        old_block = '''        ImGui.Text("Mode");
        string[] modes = { "Standard", "ES", "MoM" };
        int modeIdx = Settings.Mode switch { "ES" => 1, "MoM" => 2, _ => 0 };
        if (ImGui.Combo("Mode", ref modeIdx, modes, modes.Length))
            Settings.Mode = modes[modeIdx];'''
        new_block = '''        ImGui.Text("药剂模式");
        string[] modes = { "Standard", "ES", "MoM" };
        string[] modeLabels = { "标准（生命/魔力）", "能量护盾（ES 触发生命药剂）", "异灵之体 MoM（优先魔力）" };
        int modeIdx = Settings.Mode switch { "ES" => 1, "MoM" => 2, _ => 0 };
        if (ImGui.Combo("触发模式", ref modeIdx, modeLabels, modeLabels.Length))
            Settings.Mode = modes[modeIdx];'''
        assert old_block in s_norm, 'AutoPotion Mode block not found'
        code['AutoPotionCore.cs'] = s_norm.replace(old_block, new_block)
    elif name == 'Inspector':
        s = code['InspectorCore.cs']
        s = s.replace('| client ', '| 客户端：').replace('| served ', '| 已处理请求：').replace('| last error: ', '| 最近错误：')
        code['InspectorCore.cs'] = s
    elif name == 'RemnantRunes':
        s = code['AtlasRumourOverlay.cs']
        old_sec = 'ImGui.TextUnformatted(section.Key.ToString());'
        new_sec = 'ImGui.TextUnformatted(section.Key switch { IslandKind.Grand => "大型探险", IslandKind.Unique => "传奇地图", _ => "首领" });'
        assert old_sec in s, 'RemnantRunes section.Key line not found'
        s = s.replace(old_sec, new_sec)
        old_combo = '''if (ImGui.BeginCombo("##grade", tier))
                {
                    foreach (string value in IslandRumours.Tiers)
                        if (ImGui.Selectable(value, value == tier))'''
        new_combo = '''if (ImGui.BeginCombo("##grade", tier == "Hide" ? "隐藏" : tier))
                {
                    foreach (string value in IslandRumours.Tiers)
                        if (ImGui.Selectable(value == "Hide" ? "隐藏" : value, value == tier))'''
        s_norm = s.replace('\r\n', '\n')
        assert old_combo in s_norm, 'RemnantRunes grade combo block not found'
        code['AtlasRumourOverlay.cs'] = s_norm.replace(old_combo, new_combo)
    elif name == 'AreaTracker':
        s = code['AreaTracker.cs']
        old_save = 'GameHelper.Utils.JsonHelper.SafeToFile(this.Settings, new FileInfo(this.SettingPathname));'
        new_save = 'Directory.CreateDirectory(Path.GetDirectoryName(this.SettingPathname)!); File.WriteAllText(this.SettingPathname, JsonConvert.SerializeObject(this.Settings, Formatting.Indented));'
        assert old_save in s, 'AreaTracker SafeToFile line not found'
        code['AreaTracker.cs'] = s.replace(old_save, new_save)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--gamehelper-dir', required=True, type=Path)
    ap.add_argument('--output-dir', required=True, type=Path)
    ap.add_argument('--repo-root', default=Path(__file__).resolve().parents[1], type=Path)
    ap.add_argument('--src-cache', action='append', default=[], type=Path)
    ap.add_argument('--work-dir', type=Path, default=None)
    ap.add_argument('--plugins', nargs='*', default=[])
    args = ap.parse_args()

    gh_dir = args.gamehelper_dir.resolve()
    out_plugins = args.output_dir.resolve() / 'Plugins'
    out_plugins.mkdir(parents=True, exist_ok=True)
    repo_root = args.repo_root.resolve()

    work_dir = args.work_dir.resolve() if args.work_dir else (repo_root / 'work' / 'extra-plugins')
    work_src = work_dir / 'src'
    work_build = work_dir / 'build'
    if work_build.exists():
        shutil.rmtree(work_build)
    work_build.mkdir(parents=True, exist_ok=True)

    nuget_cfg = work_build / 'NuGet.Config'
    nuget_cfg.write_text('<configuration><packageSources><clear /></packageSources></configuration>', encoding='utf-8')

    ref_dir = work_build / 'ref'
    ref_dir.mkdir()
    for n in REFS:
        src_dll = gh_dir / f'{n}.dll'
        if not src_dll.is_file():
            raise FileNotFoundError(f'Missing host DLL: {src_dll}')
        shutil.copy2(src_dll, ref_dir / src_dll.name)
    ref_xml = '\n'.join(f'    <Reference Include="{n}" HintPath="../ref/{n}.dll" Private="false" />' for n in REFS)

    config = load_json(repo_root / 'upstream-sources.json')
    plugins = config['communityPlugins'].copy()
    base = config['baseDistribution']
    plugins['Radar'] = dict(repo=base['repo'], commit=base['trackedCommit'], title='雷达',
                            subpath='Plugins/Radar', version=base['trackedVersion'], implicit='disable')
    selected = args.plugins or list(plugins)
    cache_dirs = [p.resolve() for p in args.src_cache if p.is_dir()]
    overlays_root = repo_root / 'localization' / 'overlays'
    literals_root = repo_root / 'localization' / 'literals'

    built_manifest = {}
    for name in selected:
        meta = plugins[name]
        repo_dir = resolve_repo(meta, cache_dirs, work_src)
        plugin_root = repo_dir / meta['subpath'] if meta['subpath'] else repo_dir
        cs_root = find_cs_root(plugin_root)

        pr = work_build / name
        pr.mkdir()
        files = sorted(cs_root.rglob('*.cs') if name == 'Wisps' else cs_root.glob('*.cs'))
        if any(f.is_symlink() or not f.resolve().is_relative_to(repo_dir.resolve()) for f in files):
            raise ValueError(f'{name}: source path escapes repo')
        code = {f.name: f.read_text('utf-8-sig') for f in files}
        if len(code) != len(files):
            raise ValueError(f'{name}: duplicate source filenames')
        assert code, f'No .cs files in {cs_root}'

        apply_custom_patches(name, code)
        managed = args.output_dir.resolve() / 'managed'
        patch_new_plugins(name, code, managed if managed.exists() else repo_root / 'plugins')

        lit_path = literals_root / name / 'literal.json'
        lit = load_json(lit_path) if lit_path.is_file() else {}
        for en in sorted(lit, key=len, reverse=True):
            zh = lit[en]
            check_trad(zh, f'{name}/literal.json:{en}')
            pat = '"' + en + '"'
            repl = '"' + zh + '"'
            matched = False
            for k, v in list(code.items()):
                if k == 'CnDisplay.g.cs' or (name == 'LootLedger' and k == 'Model.cs'):
                    continue
                if pat in v:
                    code[k] = v.replace(pat, repl)
                    matched = True
            assert matched, f'Literal not found in {name}: {en}'

        for fname, content in code.items():
            (pr / fname).write_text(content, encoding='utf-8')

        assets_xml = []
        if name == 'SquireInfo':
            (pr / 'icons').mkdir()
            for icon in (cs_root / 'icons').glob('*.png'):
                shutil.copy2(icon, pr / 'icons' / icon.name)
            assets_xml.append('    <EmbeddedResource Include="icons/*.png" LogicalName="%(Filename)" />')
        elif name == 'ExchangeHelper':
            shutil.copy2(cs_root / 'ItemNames.tsv', pr / 'ItemNames.tsv')
            assets_xml.append('    <EmbeddedResource Include="ItemNames.tsv" LogicalName="ExchangeHelper.ItemNames.tsv" />')
        elif name == 'RemnantRunes':
            for res_name in ('RuneshapeRecipes.json', 'RuneshapeFamilies.json'):
                shutil.copy2(cs_root / res_name, pr / res_name)
                assets_xml.append(f'    <EmbeddedResource Include="{res_name}" LogicalName="RemnantRunes.{res_name}" />')
        elif name == 'ItemHighlight':
            shutil.copy2(cs_root / 'Data.tsv', pr / 'Data.tsv')
            assets_xml.append('    <EmbeddedResource Include="Data.tsv" LogicalName="ItemHighlight.Data.tsv" />')
            (pr / 'icons').mkdir()
            for icon in (cs_root / 'icons').glob('*.webp'):
                shutil.copy2(icon, pr / 'icons' / icon.name)
            assets_xml.append('    <EmbeddedResource Include="icons/*.webp" LogicalName="%(Filename)" />')

        zh_path = overlays_root / name / 'zh-CN.json'
        en_path = plugin_root / 'Localization' / 'en-US.json'
        zh_keys = 0
        if zh_path.is_file():
            zh_data = load_json(zh_path)
            for k, v in zh_data.items():
                check_trad(v, f'{name}/zh-CN.json:{k}')
                assert v.strip(), f'Empty value in {name}/zh-CN.json:{k}'
            zh_keys = len(zh_data)
            if en_path.is_file():
                en_data = load_json(en_path)
                # New keys may be filled from translation memory by localize_upstream.py.
                for k, ev in en_data.items():
                    if k not in zh_data:
                        continue
                    assert sorted(FMT_RE.findall(ev)) == sorted(FMT_RE.findall(zh_data[k])), f'Placeholder mismatch in {name}:{k}'

        ver = meta['version']
        if not re.fullmatch(r'\d+\.\d+\.\d+(?:\.\d+)?', ver):
            raise ValueError(f'Invalid assembly version: {ver}')
        assembly_version = ver + '.0' if ver.count('.') == 2 else ver
        proj_xml = f'''<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net10.0-windows</TargetFramework>
    <PlatformTarget>x64</PlatformTarget>
    <ImplicitUsings>{meta['implicit']}</ImplicitUsings>
    <Nullable>enable</Nullable>
    <Version>{ver}</Version>
    <AssemblyVersion>{assembly_version}</AssemblyVersion>
    <AllowUnsafeBlocks>true</AllowUnsafeBlocks>
    <Optimize>true</Optimize>
    <DebugType>none</DebugType>
    <DebugSymbols>false</DebugSymbols>
    <EnableDefaultItems>false</EnableDefaultItems>
    <RunAnalyzers>false</RunAnalyzers>
  </PropertyGroup>
  <ItemGroup>
    <Compile Include="*.cs" />
{ref_xml}
{chr(10).join(assets_xml)}
  </ItemGroup>
</Project>
'''
        csproj = pr / f'{name}.csproj'
        csproj.write_text(proj_xml, encoding='utf-8')

        res = subprocess.run(
            ['dotnet', 'build', str(csproj), '-c', 'Release', '--nologo', f'-p:RestoreConfigFile={nuget_cfg}'],
            capture_output=True, text=True, encoding='utf-8', errors='replace'
        )
        if res.returncode != 0:
            print(f'[FAIL] {name}')
            print((res.stdout + res.stderr)[-1500:])
            return 1

        dll = pr / 'bin' / 'Release' / 'net10.0-windows' / f'{name}.dll'
        assert dll.is_file(), f'Built DLL missing: {dll}'

        dst = out_plugins / name
        if dst.exists():
            shutil.rmtree(dst)
        dst.mkdir(parents=True)
        shutil.copy2(dll, dst / dll.name)

        if zh_path.is_file() or en_path.is_file():
            dst_loc = dst / 'Localization'
            dst_loc.mkdir()
            if en_path.is_file():
                shutil.copy2(en_path, dst_loc / 'en-US.json')
            if zh_path.is_file():
                shutil.copy2(zh_path, dst_loc / 'zh-CN.json')

        extra_files = []
        if name == 'Radar':
            for asset in ('important_tgt_files.txt', 'stairs_tgt_files.txt', 'boss_arena_tgt_files.txt', 'icons.png'):
                # Image, coordinates and translations must follow the same revision as Radar.cs.
                shutil.copy2(plugin_root / asset, dst / asset)
                extra_files.append(asset)
            print(f'Radar: {localize_targets(dst)} target labels localized')
        if name == 'CampaignHelper':
            (dst / 'Data').mkdir()
            for asset in ('guide.json', 'areas.json', 'EXILE-UI-LICENSE.md', 'PROVENANCE.md'):
                shutil.copy2(plugin_root / 'Data' / asset, dst / 'Data' / asset)
                extra_files.append('Data/' + asset)
            audit = repo_root / 'tools/GuideAudit'
            subprocess.run(['dotnet', 'build', str(audit), '-c', 'Release', '--nologo',
                            f'-p:GameHelperDir={gh_dir}', f'-p:GuideDir={cs_root}', f'-p:RestoreConfigFile={nuget_cfg}'], check=True)
            subprocess.run(['dotnet', str(audit / 'bin/Release/net10.0-windows/GuideAudit.dll'),
                            str(dst / 'Data'), str(literals_root / name / 'display.json'),
                            str(work_dir / 'missing-guide.json')], check=True)
        if name == 'LootLedger':
            shutil.copy2(plugin_root / 'default-art.json', dst / 'default-art.json')
            extra_files.append('default-art.json')
        if (repo_dir / 'LICENSE').is_file():
            shutil.copy2(repo_dir / 'LICENSE', dst / 'LICENSE.md')
            extra_files.append('LICENSE.md')
        if name == 'Wisps':
            shutil.copy2(plugin_root / 'Localization/ru-RU.json', dst / 'Localization/ru-RU.json')
        if name == 'LootValuePlus' and not (dst / 'Localization/en-US.json').is_file():
            raise ValueError('Missing LootValuePlus localization')
        if name == 'WellWise':
            src_tiers = plugin_root / 'data' / 'well_of_souls_tiers.json'
            assert src_tiers.is_file(), 'Missing WellWise data/well_of_souls_tiers.json'
            (dst / 'data').mkdir()
            shutil.copy2(src_tiers, dst / 'data' / 'well_of_souls_tiers.json')
            extra_files.append('data/well_of_souls_tiers.json')

        built_manifest[name] = {
            'repo': meta['repo'],
            'commit': git_rev(repo_dir),
            'version': ver,
            'title': meta['title'],
            'dllSha256': hashlib.sha256(dll.read_bytes()).hexdigest(),
            'literalCount': len(lit),
            'jsonKeys': zh_keys,
            'extraFiles': extra_files,
        }
        print(f"[EXTRA OK] {name:<16} v{ver:<5} ({meta['title']}) | dll={dll.stat().st_size:>7} B | lit={len(lit):<3} | json={zh_keys:<3}")

    (work_dir / 'built.json').write_text(json.dumps(built_manifest, ensure_ascii=False, indent=2), 'utf8')
    print(f'Built {len(built_manifest)} extra community plugins -> {out_plugins}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
