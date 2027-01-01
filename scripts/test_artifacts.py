"""Offline checks of the final captions, resources and publication boundaries."""
import hashlib
import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from audit_display import caption, examine, language_gaps, needs_translation
from display_text import localize_targets, patch_radar_title
from localize_upstream import build_translation_memory, process_dir
from publish import verify_assets
from supply import digest, extract
from sync import ROOT, save
from verify_release import check_path, compare_shared, validate_languages, validate_recovery
from update_changelog import validate_launcher


class LanguageTests(unittest.TestCase):
    def test_mixed_language_including_zh_only_is_checked(self):
        for value in ('显示 POI', '区域 Boss 图标', '隐藏Radar', '在 Genesis Tree 同步', '蜂血：{0}', '红色 NO PRICE'):
            with self.subTest(value=value):
                self.assertTrue(needs_translation(value))
        for value in ('雷达###Radar', '价格 {0:0.##}##Boss', '文件 Plugins/Radar/icons.png',
                      '日志 AutoQuit.txt', '打开 Path of Building 2', 'PoB', '怪物词缀 MonsterMod'):
            with self.subTest(value=value):
                self.assertFalse(needs_translation(value))
        with TemporaryDirectory() as td, ZipFile(BytesIO(), 'w') as z:
            zh = {'tracker': 'Hiveblood：请前往创生之树'}
            save(Path(td)/'Localization/zh-CN.json', zh)
            self.assertEqual(language_gaps(Path(td))[1][0]['key'], 'tracker')
            z.writestr('Plugins/Hiveblood/Localization/zh-CN.json', json.dumps(zh))
            with self.assertRaisesRegex(ValueError, 'tracker'):
                validate_languages(z, z.namelist())

    def test_english_only_must_enter_report(self):
        with TemporaryDirectory() as td:
            loc = Path(td)/'Localization'
            save(loc/'en-US.json', {'new':'New phrase','known':'Hello'})
            r = process_dir('Example',str(loc),None,{'Hello':'你好'})
            self.assertEqual(r['untranslatedSample'], ['new'])
            self.assertEqual(r['tmFilled'], 1)
            self.assertEqual(language_gaps(Path(td))[1][0]['key'],'new')

    def test_memory_never_guesses_ambiguous_translation(self):
        with TemporaryDirectory() as td:
            for plugin, text in [('A','攻击'),('B','进攻')]:
                loc = Path(td)/'Plugins'/plugin/'Localization'
                save(loc/'en-US.json', {'k':'Attack'})
                save(loc/'zh-CN.json', {'k':text})
            self.assertNotIn('Attack', build_translation_memory(td,td,td,{})[0])
            self.assertEqual(build_translation_memory(td,td,td,{'Attack':'攻击'})[0]['Attack'],'攻击')

    def test_direct_and_dynamic_english_are_flagged(self):
        def row(kind, value):
            return dict(Value=value, Kind=kind, Method='Draw', Sink='ImGui.Text')
        self.assertEqual(examine(row('direct','Accept##save'),{}),'direct')
        self.assertEqual(examine(row('fragment','     New cost: '),{}),'dynamic')
        self.assertEqual(examine(row('format','Total {0:0.##} Divine'),{}),'dynamic')
        self.assertIsNone(examine(row('direct','poe.ninja##data'),{}))
        self.assertIsNone(examine(row('direct','×##close'),{}))
        self.assertEqual(caption(' {0:0.##} Div##price'), 'Div')

    def test_english_copy_and_wrong_placeholder_fail_zip_check(self):
        for value in ('', 'Price {0:F2}', '价格 {0:F1}', '价格'):
            with self.subTest(value=value), ZipFile(BytesIO(),'w') as z:
                z.writestr('Localization/en-US.json',json.dumps({'k':'Price {0:F2}'}))
                z.writestr('Localization/zh-CN.json',json.dumps({'k':value}))
                with self.assertRaises(ValueError):
                    validate_languages(z,z.namelist())

    def test_radar_area_title_uses_current_area_and_keeps_widget_id(self):
        original = 'this.PluginText.Title("poi.in_area", $"Important Terrain POIs in Area: {this.currentAreaName}", "import_time_in_area")'
        code = {'Radar.cs': 'ImGui.CollapsingHeader(' + original + ')'}
        patch_radar_title(code)
        self.assertEqual(code['Radar.cs'], 'ImGui.CollapsingHeader(this.PluginText.F("poi.in_area", "Important Terrain POIs in Area: {0}", this.currentAreaName) + "###import_time_in_area")')
        zh = json.loads((ROOT/'localization/overlays/Radar/zh-CN.json').read_bytes())['poi.in_area']
        self.assertEqual(zh.format('试炼之地'), '当前区域的地形兴趣点：试炼之地')
        for unexpected in ['', original * 2]:
            with self.assertRaisesRegex(ValueError, 'Radar.cs'):
                patch_radar_title({'Radar.cs': unexpected})

    def test_radar_does_not_rename_match_keys_or_ignore_new_labels(self):
        with TemporaryDirectory() as td:
            file = Path(td)/'important_tgt_files.txt'
            value = next(iter(json.loads((ROOT/'localization/radar/targets.json').read_bytes())))
            for name in ['important','boss_arena','stairs']:
                save(Path(td)/(name+'_tgt_files.txt'),{'keys':{'Metadata/Recognized':value}})
            self.assertEqual(localize_targets(Path(td)),3)
            self.assertIn('Metadata/Recognized',json.loads(file.read_bytes())['keys'])
            save(file,{'keys':{'Metadata/New':'Undiscovered League Room'}})
            with self.assertRaisesRegex(ValueError,'Undiscovered'):
                localize_targets(Path(td))


class ArtifactTests(unittest.TestCase):
    def test_recovery_contains_final_merged_language(self):
        legacy = (ROOT/'localization/standalone/RitualHelper/zh-CN.json').read_bytes()
        merged = b'{"overlay":1,"tm":2}'
        for recovery, old, error in [(merged, legacy, None), (b'{"overlay":1}', legacy, 'Atlas'),
                                     (merged, b'{}', 'RitualHelper')]:
            with self.subTest(error=error), ZipFile(BytesIO(), 'w') as z:
                z.writestr('Plugins/Atlas/Localization/zh-CN.json', merged)
                z.writestr('Optional-zh-CN/Atlas/Localization/zh-CN.json', recovery)
                z.writestr('Optional-zh-CN/RitualHelper/Localization/zh-CN.json', old)
                if error:
                    with self.assertRaisesRegex(ValueError, error):
                        validate_recovery(z, ['Atlas'])
                else:
                    validate_recovery(z, ['Atlas'])

    def test_launcher_verification_is_bound_to_dll_history_and_cleanup(self):
        catalog = json.loads((ROOT/'localization/launcher.json').read_bytes())
        dll = b'\x00'.join(s.encode('utf-16le') for group in ('ui','history') for s in catalog[group].values())
        history = {'releases': [{'changelog':['A', ' ', 'B']}, {'changelog':['C']}]}
        audit = dict(defaultLanguage='zh-CN', languages=['zh-CN','en','de'], releases=2, historyLines=3,
                     captions=len(catalog['ui']), templates=len(catalog['templates']), assertions=500,
                     pluginsPreserved=49, cleanupRuns=2, sha256=hashlib.sha256(dll).hexdigest())
        with ZipFile(BytesIO(), 'w') as z:
            z.writestr('GameHelper.App.dll', dll)
            z.writestr('changelog-history.json', json.dumps(history))
            validate_launcher(z, audit, 49)
            for key, wrong in [('sha256','0'*64), ('historyLines',4), ('releases',1), ('captions',0),
                               ('templates',0), ('defaultLanguage','en'), ('languages',['en']),
                               ('cleanupRuns',1), ('pluginsPreserved',48), ('assertions',0)]:
                with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'Launcher'):
                    validate_launcher(z, {**audit, key:wrong}, 49)
        # A new digest alone cannot make an untranslated original launcher valid.
        with ZipFile(BytesIO(), 'w') as z:
            z.writestr('GameHelper.App.dll', b'original')
            z.writestr('changelog-history.json', json.dumps(history))
            with self.assertRaisesRegex(ValueError, 'Launcher'):
                validate_launcher(z, dict(audit, sha256=hashlib.sha256(b'original').hexdigest()), 49)

    def test_shared_mismatch_absent_and_extra(self):
        full = {'GameHelper.exe':b'host','Plugins/A/A.dll':b'a','fonts/GameHelperCN-Medium.ttf':b'font'}
        shared = {k:v for k,v in full.items() if not k.endswith('.exe')}
        compare_shared(shared,full)
        for wrong in [{}, {**shared,'Plugins/A/A.dll':b'b'}, {**shared,'Plugins/B/B.dll':b'b'}, full]:
            with self.assertRaises(ValueError):
                compare_shared(wrong,full)

    def test_archive_hash_and_traversal(self):
        with TemporaryDirectory() as td:
            f = Path(td)/'test.zip'
            dest = Path(td)/'target'
            with ZipFile(f,'w') as z:
                z.writestr('../escaped.json','{}')
            with self.assertRaisesRegex(ValueError,'digest'):
                extract(f,dest,'0'*64)
            with self.assertRaisesRegex(ValueError,'Unsafe'):
                extract(f,dest,digest(f))
            self.assertFalse((Path(td)/'escaped.json').exists())

    def test_windows_unsafe_paths(self):
        for path in ['NUL.json','Plugins/Test/CON.dll','Plugins/../x.dll','a./test.json','a. /test.json']:
            with self.subTest(path=path), self.assertRaises(ValueError):
                check_path(path)

    def test_digest_of_font_license_and_metadata(self):
        folder = ROOT/'localization/fonts'
        self.assertEqual(digest(folder/'OFL.txt'),'1c05c68c34f9708415aada51f17e1b0092d2cea709bf4a94cd38114f9e73d7d9')
        self.assertEqual(digest(folder/'GameHelperCN-Medium.ttf'),'3546d08b02e20b35073e0ecd356be64ab7fa8a982254fc76127c5f7192a30b14')

    def test_remote_assets_must_match_and_be_complete(self):
        checksum = hashlib.sha256(b'data').hexdigest()
        asset = dict(name='data.zip',digest='sha256:'+checksum,state='uploaded')
        expected = {'data.zip':checksum}
        verify_assets(dict(assets=[asset]),expected)
        for invalid in [[], [dict(asset,state='new')], [dict(asset,digest='sha256:'+'a'*64)], [asset,asset]]:
            with self.assertRaises(ValueError):
                verify_assets(dict(assets=invalid),expected)
