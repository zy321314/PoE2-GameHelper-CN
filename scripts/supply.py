"""Fetch locked GitHub releases and package a clean build (never an installed client)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shutil
import stat
import sys
import time
from urllib.request import Request, urlopen
from zipfile import ZipFile, ZIP_DEFLATED

from verify_release import check_path, shared

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def download(url, target, expected):
    if not re.fullmatch('[a-f0-9]{64}', expected):
        raise ValueError('Invalid SHA256')
    if target.is_file() and digest(target) == expected:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix('.part')
    try:
        for attempt in range(4):
            try:
                with urlopen(Request(url, headers={'User-Agent':'GameHelper-CN-build'}), timeout=90) as src, part.open('wb') as dst:
                    shutil.copyfileobj(src, dst)
                break
            except OSError:
                if attempt == 3:
                    raise
                time.sleep(2**attempt)
        if digest(part) != expected:
            raise ValueError(f'Archive SHA256 mismatch: {target.name}')
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)


def extract(archive, target, expected):
    if digest(archive) != expected:
        raise ValueError(f'Wrong archive digest: {archive}')
    if target.exists() and any(target.iterdir()):
        raise ValueError(f'Use an empty staging directory: {target}')
    with ZipFile(archive) as z:
        seen = set()
        if sum(f.file_size for f in z.infolist()) > 1_500_000_000:
            raise ValueError('Oversized release')
        for item in z.infolist():
            name = item.filename.replace('\\', '/')
            key = name.rstrip('/').casefold()
            if not key or ':' in name or any(s in ('','.','..') or s.endswith((' ','.')) for s in key.split('/')) or key in seen or stat.S_ISLNK(item.external_attr >> 16):
                raise ValueError(f'Unsafe archive member: {name}')
            seen.add(key)
        z.extractall(target)


def prepare(cache, stage):
    lock = json.loads((ROOT / 'upstream-sources.json').read_bytes())
    base = lock['baseDistribution']
    bundle = lock['standaloneBundle']
    version = base['trackedVersion']
    if version != bundle['distribution'] or base['repo'] != 'MordWraith/Gamehelper':
        raise ValueError('Invalid base lock')
    archive = cache / f'GameHelper-{version}-full.zip'
    download(f"https://github.com/{base['repo']}/releases/download/v{version}/{archive.name}", archive, bundle['baseSHA256'])
    for name, pin in bundle['plugins'].items():
        ver = pin['version']
        dst = cache / f'{name}-{ver}.zip'
        download(f"https://github.com/{pin['repo']}/releases/download/{ver}/{name}.zip", dst, pin['sha256'])
    extract(archive, stage, bundle['baseSHA256'])
    if not (stage / 'GameHelper.dll').is_file():
        raise ValueError('Missing host in base release')


def pack(host, optional, plugins_zip, full_zip):
    with ZipFile(plugins_zip, 'w', ZIP_DEFLATED) as plugins, ZipFile(full_zip, 'w', ZIP_DEFLATED) as full:
        for root, prefix in ((host, ''), (optional, 'Optional-zh-CN/')):
            for path in sorted(root.rglob('*')):
                if not path.is_file():
                    continue
                name = prefix + path.relative_to(root).as_posix()
                check_path(name)
                full.write(path, name)
                if shared(name):
                    plugins.write(path, name)


if __name__ == '__main__':
    command, *args = sys.argv[1:]
    if command == 'extract':
        extract(Path(args[0]), Path(args[1]), args[2])
    else:
        {'prepare':prepare, 'pack':pack}[command](*map(Path, args))
