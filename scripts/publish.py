"""Publish from the isolated release job. No build scripts or plugin binaries run here."""
import json
import os
from pathlib import Path
import subprocess

from supply import digest
from sync import checked, gh_api, SHA, VERSION


def run(*args):
    subprocess.run(args, check=True)


def verify_assets(release, expected):
    assets = release['assets']
    if len(assets) != len(expected) or any(a['state'] != 'uploaded' for a in assets):
        raise ValueError('The release has an incomplete upload')
    if {a['name']: a.get('digest') for a in assets} != {n: 'sha256:' + d for n, d in expected.items()}:
        raise ValueError('Published SHA256 values differ from verified assets')


def publish():
    repo = checked(r'[\w.-]+/[\w.-]+', os.environ['GITHUB_REPOSITORY'])
    head = checked(SHA, os.environ['GITHUB_SHA'])
    info = json.loads(Path('localization-report.json').read_bytes())
    tag = checked('v' + VERSION + r'-cn(?:\.[0-9]+)?', info['releaseTag'])
    version = checked(VERSION, info['upstreamVersion'])
    files = [Path('products') / f'PoE2-GameHelper-CN-{flavour}-{version}.zip' for flavour in ('Full','Plugins')]
    expected = {p.name: digest(p) for p in files}
    if expected != info['packages'] or tag != os.environ['PLANNED_TAG']:
        raise ValueError('The approved plan and published files differ')
    files.append(Path('products/SHA256SUMS.txt'))
    expected[files[-1].name] = digest(files[-1])

    def fresh():
        if gh_api(f'repos/{repo}/git/ref/heads/main')['object']['sha'] != head:
            raise ValueError('main changed during build, refusing to publish stale artifacts')

    fresh()
    run('git', 'config', 'user.name', 'github-actions[bot]')
    run('git', 'config', 'user.email', '41898282+github-actions[bot]@users.noreply.github.com')
    run('git', 'add', '--', 'upstream-sources.json', 'localization-report.json', 'CHANGELOG.md')
    run('git', 'commit', '-m', 'chore(sync): 发布 ' + tag + ' 中文版及检查记录')
    # A new lightweight tag identifies the exact record. Never replace an existing tag.
    run('git', 'push', 'origin', 'HEAD:refs/tags/' + tag)
    run('gh', 'release', 'create', tag, '--repo', repo, '--verify-tag', '--draft',
        '--title', f'GameHelper {tag} 简体中文版', '--notes-file', 'release-notes.md', *map(str, files))
    identifier = int(subprocess.check_output(['gh', 'release', 'view', tag, '--repo', repo,
                                              '--json', 'databaseId', '--jq', '.databaseId']))
    release = gh_api(f'repos/{repo}/releases/{identifier}')
    if not release['draft'] or release['tag_name'] != tag:
        raise ValueError('Unexpected release draft')
    verify_assets(release, expected)
    fresh()
    run('gh', 'release', 'edit', tag, '--repo', repo, '--draft=false', '--latest')
    public = gh_api(f'repos/{repo}/releases/{identifier}')
    if public['draft'] or public['prerelease'] or public['tag_name'] != tag:
        raise ValueError('Failed to publish stable release')
    verify_assets(public, expected)
    # Only a public release advances the lock. Never force-push over new maintenance work.
    run('git', 'push', 'origin', 'HEAD:refs/heads/main')
    print('Published', public['html_url'])


if __name__ == '__main__':
    publish()
