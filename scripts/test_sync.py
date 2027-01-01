"""Offline scenarios for the three independent release inputs and the CN overlays."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from managed import eligible, integrate, merge
from sync import LOCK, asset_info, changed_sources, fingerprint, next_tag, plan, resolve, validate_release


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.lock = json.loads(LOCK.read_bytes())
        self.next = deepcopy(self.lock)
        self.base = self.lock['baseDistribution']['trackedVersion']

    def test_no_update_and_manual_force(self):
        self.assertFalse(plan(self.lock, self.next, False, [])['build'])
        self.assertTrue(plan(self.lock, self.next, True, [])['build'])

    def test_independent_source_without_gamehelper_release(self):
        self.next['communityPlugins']['DPSMeter']['commit'] = 'f' * 40
        result = plan(self.lock, self.next, False, [])
        self.assertTrue(result['build'])
        self.assertEqual(result['version'], self.base)
        self.assertEqual([e['name'] for e in result['changes']], ['DPSMeter'])

    def test_radar_commit_without_release(self):
        self.next['baseDistribution']['trackedCommit'] = 'd' * 40
        self.assertTrue(plan(self.lock, self.next, False, [])['build'])

    def test_standalone_independent_release(self):
        self.next['standaloneBundle']['plugins']['Atlas']['version'] = '9.9.9'
        info = plan(self.lock, self.next, False, [])
        self.assertTrue(info['build'])
        self.assertEqual(info['changes'][0]['name'], 'Atlas')

    def test_cn_overlay_without_base_release(self):
        entry = next(w for w in self.next['watchedUpstreams'] if w['mode'] == 'overlay')
        entry['lastSeenCommit'] = 'e' * 40
        self.assertTrue(plan(self.lock, self.next, False, [])['build'])
        self.assertNotEqual(entry['lastSeenCommit'], entry['mergeBaseCommit'])

    def test_reference_alone_never_forces_a_release(self):
        ref = next(w for w in self.next['watchedUpstreams'] if w['mode'] == 'reference')
        ref['lastSeenCommit'] = 'a' * 40
        self.assertFalse(plan(self.lock, self.next, False, [])['build'])
        self.assertEqual(fingerprint(self.next), fingerprint(self.lock))

    def test_release_commit_does_not_trigger_itself(self):
        self.next['lastCheckedUtc'] = '2030-01-01T00:00:00Z'
        self.next['baseDistribution'].update(lastSyncUtc='new date', lastCnReleaseTag='v9.9.9-cn',
                                             lastBuildFingerprint='abc', lastLocalizationCoveragePercent=100)
        self.assertEqual(fingerprint(self.next), fingerprint(self.lock))
        self.next['communityPlugins']['DPSMeter']['commit'] = 'e' * 40
        self.assertNotEqual(fingerprint(self.next), fingerprint(self.lock))

    def test_new_base_and_revisions_with_gaps(self):
        tag = 'v1.6.1-cn'
        self.assertEqual(next_tag('1.6.1', ['v1.6.10-cn']), tag)
        self.assertEqual(next_tag('1.6.1', [tag]), tag + '.2')
        self.assertEqual(next_tag('1.6.1', [None, tag, tag+'.2']), tag + '.3')
        self.assertEqual(next_tag('1.6.1', [tag, tag+'.5', tag+'.200-beta']), tag + '.6')
        self.assertEqual(next_tag('1.6.2', [tag]), 'v1.6.2-cn')
        with self.assertRaises(ValueError):
            next_tag('1.6.1\nfoo', [])

    def test_replaced_archive_and_downgrade_refused(self):
        validate_release('1.9.0', '1.10.0', 'old', 'new')
        validate_release('1.9.0', '1.9.0', 'old', 'old')
        for version in ('1.8.99','1.9.0','v1.10.0'):
            with self.subTest(version=version), self.assertRaises(ValueError):
                validate_release('1.9.0', version, 'old', 'new')
        release = {'assets':[{'name':'Atlas.zip', 'state':'uploaded', 'digest':'md5:invalid'}]}
        with self.assertRaises(ValueError):
            asset_info(release, 'Atlas.zip')

    def test_resolve_reads_an_independent_release_and_keeps_base(self):
        base = self.lock['baseDistribution']
        bundle = self.lock['standaloneBundle']
        def rel(tag, filename, sha):
            return dict(tag_name=tag, assets=[dict(name=filename, digest='sha256:'+sha, state='uploaded')])
        heads = {(base['repo'], base['branch']):base['trackedCommit']}
        heads.update({(p['repo'],p['branch']):p['commit'] for p in self.lock['communityPlugins'].values()})
        heads.update({(w['name'],w['branch']):w['lastSeenCommit'] for w in self.lock['watchedUpstreams']})
        releases = {base['repo']:rel('v'+self.base, f'GameHelper-{self.base}-full.zip', bundle['baseSHA256'])}
        releases.update({p['repo']:rel(p['version'],name+'.zip',p['sha256']) for name,p in bundle['plugins'].items()})
        releases[bundle['plugins']['Atlas']['repo']] = rel('9.9.9','Atlas.zip','1'*64)
        with patch('sync.head_commits',return_value=heads), patch('sync.latest',side_effect=releases.get), \
                patch('sync.gh_api',return_value={'sha':base['releaseCommit']}):
            candidate = resolve(self.lock)
        self.assertEqual(candidate['standaloneBundle']['plugins']['Atlas']['sha256'],'1'*64)
        self.assertEqual([d['name'] for d in changed_sources(self.lock,candidate)], ['Atlas'])


class ManagedPluginTests(unittest.TestCase):
    def test_never_import_project_targets_or_generated_files(self):
        for name in ['Directory.Build.targets','Plugin.csproj','obj/Plugin.cs','../Bad.cs','bin/Thing.cs',
                     'Plugin.dll','scripts/run.ps1','config.txt','settings.json']:
            self.assertFalse(eligible(Path(name)),name)
        for name in ['Source/Plugin.cs','Localization/en-US.json','Localization/zh-CN.json']:
            self.assertTrue(eligible(Path(name)),name)

    def test_merge_keeps_chinese_and_applies_upstream(self):
        base = 'Hello\nline2\nline3\nline4\nold\n'
        local = base.replace('Hello','你好')
        new = base.replace('old','new')
        self.assertEqual(merge(local,base,new), local.replace('old','new'))
        self.assertEqual(merge(None,None,'new'),'new')
        self.assertIsNone(merge('old','old',None))

    def test_conflicting_changes_block_publication(self):
        for entry in [('中文','hello','hi'),('ours',None,'theirs'),('中文','hello',None)]:
            with self.assertRaises(ValueError):
                merge(*entry)

    def test_integrate_only_selected_cn_plugin(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            entry = dict(mergeBaseCommit='a'*40, lastSeenCommit='b'*40, role='中文分支', name='org/repo',sourcePath='plugins')
            changes = [(Path('Included/A.cs'),None,'// 新代码'), (Path('Unselected/B.cs'),None,'ignore')]
            with patch('managed.snapshot',return_value=changes):
                self.assertEqual(integrate(root,entry,root,['Included']),['Included/A.cs'])
            self.assertEqual((root/'Included/A.cs').read_text('utf-8'),'// 新代码')
            self.assertFalse((root/'Unselected').exists())
