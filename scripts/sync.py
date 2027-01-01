#!/usr/bin/env python3
"""Resolve public GitHub inputs without running their code. Only validated pins enter the lock."""
from __future__ import annotations

import argparse
import concurrent.futures
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / 'upstream-sources.json'
VERSION = r'[0-9]+\.[0-9]+\.[0-9]+(?:\.[0-9]+)?'
SHA = r'[0-9a-f]{40}'
DIGEST = r'[0-9a-f]{64}'


def checked(pattern, value):
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ValueError(f'Unexpected upstream value: {value!r}')
    return value


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    temp.replace(path)


def gh_api(endpoint, *, raw=False):
    cmd = [os.environ.get('GH_CLI', 'gh'), 'api', endpoint]
    if raw:
        cmd += ['-H', 'Accept: application/vnd.github.raw+json' if '/contents/' in endpoint else 'Accept: application/octet-stream']
    for attempt in range(4):
        try:
            proc = subprocess.run(cmd, capture_output=True, timeout=75, check=True)
            return proc.stdout if raw else json.loads(proc.stdout)
        except (subprocess.SubprocessError, ValueError) as e:
            if attempt == 3:
                raise RuntimeError(f'GitHub API failed: {endpoint}') from e
            time.sleep(2 ** attempt)


def branch(repo, ref):
    checked(r'[\w.-]+/[\w.-]+', repo)
    checked(r'[\w./-]+', ref)
    return checked(SHA, gh_api(f'repos/{repo}/git/ref/heads/{ref}')['object']['sha'])


def head_commits(lock):
    base = lock['baseDistribution']
    sources = [(base['repo'], base['branch'])]
    sources += [(v['repo'], v['branch']) for v in lock['communityPlugins'].values()]
    sources += [(w['name'], w['branch']) for w in lock['watchedUpstreams']]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        pending = {key: pool.submit(branch, *key) for key in dict.fromkeys(sources)}
        return {k: task.result() for k, task in pending.items()}


def asset_info(release, filename):
    asset, = [x for x in release['assets'] if x['name'] == filename and x['state'] == 'uploaded']
    digest = checked('sha256:' + DIGEST, asset.get('digest'))[7:]
    return asset, digest


def version_key(v):
    return tuple(int(x) for x in checked(VERSION, v).split('.'))


def validate_release(old, new, old_hash, new_hash):
    if version_key(new) < version_key(old):
        raise ValueError(f'Refusing to downgrade {old} to {new}')
    if new == old and old_hash != new_hash:
        raise ValueError(f'Unexpected replacement of published asset {old}. Review SHA256 first.')


def latest(repo):
    release = gh_api(f'repos/{repo}/releases/latest')
    if release['draft'] or release['prerelease']:
        raise ValueError(f'Expected a stable release from {repo}')
    return release


def resolve_releases(lock):
    base = lock['baseDistribution']
    repo = base['repo']
    bundle = lock['standaloneBundle']
    release = latest(repo)
    tag = checked('v' + VERSION, release['tag_name'])
    version = tag[1:]
    filename = f'GameHelper-{version}-full.zip'
    archive, sha = asset_info(release, filename)
    validate_release(base['trackedVersion'], version, bundle['baseSHA256'], sha)
    pin = checked(SHA, gh_api(f'repos/{repo}/commits/{tag}')['sha'])
    if version == base['trackedVersion']:
        if pin != base['releaseCommit']:
            raise ValueError(f'Upstream moved tag {tag}')
    else:
        meta, checksum = asset_info(release, 'manifest.json')
        data = gh_api(f"repos/{repo}/releases/assets/{int(meta['id'])}", raw=True)
        if hashlib.sha256(data).hexdigest() != checksum:
            raise ValueError('Unexpected manifest digest')
        manifest = json.loads(data)
        package = manifest['package']
        if (manifest['version'] != version or package['name'] != filename or
                package['hash'].lower() != sha or package['size'] != archive['size']):
            raise ValueError('Release does not match upstream manifest')
        removed = sorted(set(manifest.get('remove', [])) | set(base['remove']))
        for name in removed:
            checked(r'Plugins[\\/][A-Za-z0-9_-]+', name)
        dt = checked(r'\d{4}-\d\d-\d\dT[0-9:.]+Z', manifest['published'])
        base.update(trackedVersion=version, releaseCommit=pin, trackedPublishedUtc=dt,
                    releaseAssetUrl=f'https://github.com/{repo}/releases/download/{tag}/manifest.json', remove=removed)
        bundle.update(distribution=version, baseSHA256=sha)
    for name, plugin in bundle['plugins'].items():
        rel = latest(plugin['repo'])
        new = checked(VERSION, rel['tag_name'])
        _, digest = asset_info(rel, name + '.zip')
        validate_release(plugin['version'], new, plugin['sha256'], digest)
        plugin.update(version=new, sha256=digest)


def next_tag(version, tags):
    prefix = 'v' + checked(VERSION, version) + '-cn'
    revisions = [int(m.group(1) or 1) for tag in tags if (m := re.fullmatch(re.escape(prefix) + r'(?:\.(\d+))?', tag or ''))]
    return prefix + (f'.{max(revisions)+1}' if revisions else '')


def delta(old, new, kind, name, repo):
    return {'kind': kind, 'name': name, 'repo': repo, 'from': old, 'to': new}


def changed_sources(old, new):
    changes = []
    def compare(kind, name, repo, a, b):
        if a != b:
            changes.append(delta(a, b, kind, name, repo))
    a, b = old['baseDistribution'], new['baseDistribution']
    compare('release', 'GameHelper', b['repo'], a['trackedVersion'], b['trackedVersion'])
    compare('source', 'Radar', b['repo'], a['trackedCommit'], b['trackedCommit'])
    for name, p in new['standaloneBundle']['plugins'].items():
        compare('release', name, p['repo'], old['standaloneBundle']['plugins'][name]['version'], p['version'])
    for name, p in new['communityPlugins'].items():
        compare('source', name, p['repo'], old['communityPlugins'][name]['commit'], p['commit'])
    for left, right in zip(old['watchedUpstreams'], new['watchedUpstreams'], strict=True):
        compare(right['mode'], right['role'], right['name'], left['lastSeenCommit'], right['lastSeenCommit'])
    return changes


def resolve(lock):
    result = deepcopy(lock)
    heads = head_commits(lock)
    base = result['baseDistribution']
    base['trackedCommit'] = heads[base['repo'], base['branch']]
    for entry in result['communityPlugins'].values():
        entry['commit'] = heads[entry['repo'], entry['branch']]
    for entry in result['watchedUpstreams']:
        entry['lastSeenCommit'] = heads[entry['name'], entry['branch']]
    resolve_releases(result)
    for name, res in result['resources'].items():
        ref, = [w for w in result['watchedUpstreams'] if w['name'] == res['source']]
        before, = [w for w in lock['watchedUpstreams'] if w['name'] == res['source']]
        if ref['lastSeenCommit'] != before['lastSeenCommit']:
            data = gh_api(f"repos/{res['source']}/contents/{res['path']}?ref={ref['lastSeenCommit']}", raw=True)
            res['sha256'] = hashlib.sha256(data).hexdigest()
    return result


def plan(lock, candidate, force, tags):
    changes = changed_sources(lock, candidate)
    build = force or any(x['kind'] != 'reference' for x in changes)
    version = candidate['baseDistribution']['trackedVersion']
    now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    tag = next_tag(version, [*tags, lock['baseDistribution'].get('lastCnReleaseTag')])
    return dict(checkedUtc=now, version=version, tag=tag, build=build, changes=changes)


def fingerprint(lock):
    """Retry missed/failed maintenance pushes, without retriggering on release metadata."""
    pins = deepcopy(lock)
    pins.pop('lastCheckedUtc', None)
    for k in ('lastSyncUtc', 'lastCnReleaseTag', 'lastLocalizationCoveragePercent', 'lastBuildFingerprint'):
        pins['baseDistribution'].pop(k, None)
    pins['watchedUpstreams'] = [w for w in pins['watchedUpstreams'] if w['mode'] != 'reference']
    tree = subprocess.check_output(['git', 'ls-tree', '-z', 'HEAD', '--', '.github/workflows', '.gitattributes',
                                    'localization', 'plugins', 'tools', 'scripts'], cwd=ROOT)
    return hashlib.sha256(tree + json.dumps(pins, sort_keys=True).encode()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--manifest', type=Path, default=LOCK)
    ap.add_argument('--report', type=Path, default=ROOT / 'work/upstream-check.json')
    ap.add_argument('--write', action='store_true', help='stage the candidate lock in an isolated build checkout')
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--ci', action='store_true', help='also retry a previously missed maintenance push')
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--repository', default=os.environ.get('GITHUB_REPOSITORY','zy321314/PoE2-GameHelper-CN'))
    args = ap.parse_args()
    lock = json.loads(args.manifest.read_bytes())
    if lock['schemaVersion'] != 3:
        raise ValueError('Unknown lock schema')
    candidate = resolve(lock)
    repo = checked(r'[\w.-]+/[\w.-]+',args.repository)
    prefix = 'v' + checked(VERSION, candidate['baseDistribution']['trackedVersion']) + '-cn'
    tags = [r['ref'].removeprefix('refs/tags/') for r in gh_api(f'repos/{repo}/git/matching-refs/tags/{prefix}')]
    retry = args.ci and fingerprint(lock) != lock['baseDistribution'].get('lastBuildFingerprint')
    info = plan(lock, candidate, args.force or retry, tags)
    info['inputHash'] = fingerprint(candidate) if args.ci else None
    info['manual'] = args.force
    if info['build'] and args.write:
        candidate['lastCheckedUtc'] = info['checkedUtc']
        save(args.manifest, candidate)
    save(args.report, info)
    if args.json:
        print(json.dumps(info, ensure_ascii=False))
    else:
        print(f"GameHelper {info['version']} | {len(lock['communityPlugins'])} 源码插件、4 个独立发布、{len(lock['cnPlugins'])} 个中文维护插件。")
        print(f"需要构建：{info['build']}，下一发行标签：{info['tag']}")
        for c in info['changes']:
            print(f"{c['kind']} {c['name']}: {c['from'][:12]} -> {c['to'][:12]}")
    if out := os.getenv('GITHUB_OUTPUT'):
        with open(out, 'a', encoding='utf-8') as f:
            print('build=' + str(info['build']).lower(), file=f)
            print('version=' + info['version'], file=f)
            print('tag=' + info['tag'], file=f)
    if summary := os.getenv('GITHUB_STEP_SUMMARY'):
        with open(summary,'a',encoding='utf8') as f:
            print(f"### 上游检查 · {info['version']}\n", file=f)
            print('需要重新构建。' if info['build'] else '未发现可发布的变化。',file=f)
            for c in info['changes']:
                print(f"- {c['kind']} {c['name']} · {c['from'][:12]} → {c['to'][:12]}",file=f)


if __name__ == '__main__':
    main()
