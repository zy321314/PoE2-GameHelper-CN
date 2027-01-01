"""Stage CN-maintained plugins. Replay upstream deltas onto our source, never upstream build logic."""
from __future__ import annotations

import argparse
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tempfile

from stash_text import prepare as prepare_stash
from supply import download, digest
from sync import ROOT, LOCK, SHA, checked, save


def git(root, *args):
    return subprocess.run(['git', '-C', str(root), *args], capture_output=True, check=True).stdout


def snapshot(repo, base, new, sub, cache):
    """Read Git blobs, without checking out arbitrary paths from the source repository."""
    checked(r'[\w.-]+/[\w.-]+', repo)
    path = cache / repo.replace('/', '--')
    if not (path / 'HEAD').is_file():
        path.mkdir(parents=True, exist_ok=True)
        git(path, 'init', '--bare', '--quiet')
    for sha in [base, new]:
        checked(SHA, sha)
        try:
            resolved = git(path, 'rev-parse', '--verify', sha + '^{commit}').decode().strip()
        except subprocess.CalledProcessError:
            git(path, 'fetch', '--no-tags', '--depth=1', f'https://github.com/{repo}.git', sha)
            resolved = git(path, 'rev-parse', 'FETCH_HEAD').decode().strip()
        if resolved != sha:
            raise ValueError(f'Commit mismatch for {repo}')
    prefix = sub.rstrip('/') + '/' if sub else ''
    files = git(path, 'diff', '--name-only', '-z', '--no-renames', base, new, '--', *([prefix] if prefix else []))
    for name in files.decode('utf8').split('\0'):
        if not name or not name.startswith(prefix):
            continue
        relative = PurePosixPath(name[len(prefix):])
        if not eligible(relative):
            continue
        def read(ref):
            line = git(path, 'ls-tree', '-z', ref, '--', name)
            if not line:
                return None
            if not re.match(b'100(?:644|755) blob ', line):
                raise ValueError(f'Not a text blob: {name}')
            blob = git(path, 'show', f'{ref}:{name}')
            if len(blob) > 5_000_000 or b'\x00' in blob:
                raise ValueError(f'Unexpected binary content: {name}')
            return blob.decode('utf-8-sig').replace('\r\n', '\n')
        yield relative, read(base), read(new)


def eligible(p):
    if (not p.parts or any(s in ('', '.', '..') or s.lower() in ('.git', 'obj', 'bin', 'test', 'tests', 'properties')
                           or not re.fullmatch(r'[\w.-]+', s) for s in p.parts)):
        return False
    return ((p.suffix == '.cs' and p.name not in ('AssemblyInfo.cs', 'GlobalUsings.g.cs'))
            or (p.name in ('zh-CN.json', 'en-US.json') and p.parent.name == 'Localization')
            or p.name in ('beast_spirit.tsv', 'item_names.json'))


def merge(local, old, new):
    if local == new or old == new:
        return local
    if local == old:
        return new
    if local is None or old is None or new is None:
        raise ValueError('file added/removed on different source layouts')
    with tempfile.TemporaryDirectory() as tmp:
        args = []
        for name, content in (('local', local), ('base', old), ('next', new)):
            f = Path(tmp) / name
            f.write_text(content, encoding='utf-8', newline='\n')
            args.append(str(f))
        p = subprocess.run(['git', 'merge-file', '-p', *args], capture_output=True)
        if p.returncode:
            raise ValueError('both upstream and the CN branch changed the same lines')
        return p.stdout.decode('utf8').replace('\r\n', '\n')


def integrate(target, entry, cache, plugins):
    base = entry['mergeBaseCommit']
    new = entry['lastSeenCommit']
    changes = []
    if base == new:
        return changes
    role = entry['role']
    for path, old, incoming in snapshot(entry['name'], base, new, entry['sourcePath'], cache):
        if role == '中文分支':
            if path.parts[0] not in plugins:
                continue
            plugin = target / path.parts[0]
            dest = target / path
        else:
            plugin = target / role
            candidates = list(plugin.rglob(path.name))
            if len(candidates) > 1:
                raise ValueError(f'Ambiguous source mapping: {role}/{path}')
            dest = candidates[0] if candidates else plugin / path
        if not dest.resolve().is_relative_to(plugin.resolve()) or not eligible(path):
            raise ValueError(f'Unsafe upstream path: {path}')
        local = dest.read_text(encoding='utf-8-sig') if dest.is_file() else None
        try:
            result = merge(local, old, incoming)
        except ValueError as exc:
            raise ValueError(f'{entry["name"]} {path} @ {new}: {exc}. Keeping the published release.') from exc
        if result == local:
            continue
        if result is None:
            dest.unlink()
        else:
            if dest.suffix == '.json':
                json.loads(result)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(result, encoding='utf-8', newline='\n')
        changes.append(dest.relative_to(target).as_posix())
    return changes


def stage(target, cache, sources):
    config = json.loads(LOCK.read_bytes())
    if target.exists() and any(target.iterdir()):
        raise ValueError('Use an empty CN staging folder')
    for plugin in config['cnPlugins']:
        checked('[A-Za-z0-9_-]+', plugin)
        src = ROOT / 'plugins' / plugin
        for f in src.rglob('*'):
            if not f.is_file() or f.is_symlink():
                continue
            rel = f.relative_to(src)
            if ({'bin','obj','config','configs'} & set(rel.parts) or
                    f.suffix not in ('.cs', '.csproj', '.json', '.tsv', '.resx')):
                continue
            out = target / plugin / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, out)
    merged = {}
    for w in config['watchedUpstreams']:
        if w['mode'] == 'overlay':
            merged[w['role']] = integrate(target, w, cache / 'managed-git', config['cnPlugins'])
    save(target.parent / 'managed-changes.json', merged)
    for name, r in config['resources'].items():
        entry, = [w for w in config['watchedUpstreams'] if w['name'] == r['source']]
        sha = checked(SHA, entry['lastSeenCommit'])
        dest = target / name
        if not dest.resolve().is_relative_to(target.resolve()) or dest.suffix != '.json':
            raise ValueError('Invalid resource destination')
        dest.parent.mkdir(parents=True, exist_ok=True)
        source = next((d / r['source'].replace('/', '--') / r['path'] for d in sources
                       if (d / r['source'].replace('/', '--') / r['path']).is_file()
                       and digest(d / r['source'].replace('/', '--') / r['path']) == r['sha256']), None)
        if not source:
            source = cache / (r['sha256'] + '.json')
            download(f"https://raw.githubusercontent.com/{r['source']}/{sha}/{r['path']}", source, r['sha256'])
        if not json.loads(source.read_bytes()):
            raise ValueError('Empty data file: ' + name)
        shutil.copyfile(source, dest)
    prepare_stash(target / 'StashUtility')
    print(f"Staged {len(config['cnPlugins'])} CN projects, {sum(map(len,merged.values()))} source changes.")


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('target', type=Path)
    parser.add_argument('--cache', type=Path, default=ROOT / 'work/cache')
    parser.add_argument('--src-cache', type=Path, action='append', default=[])
    args = parser.parse_args()
    stage(args.target, args.cache, args.src_cache)
