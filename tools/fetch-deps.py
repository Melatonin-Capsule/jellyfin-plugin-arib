#!/usr/bin/env python3
"""Fetch pinned upstream sources and verify them before extraction."""
import hashlib
import shutil
import subprocess
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEPENDENCIES = [
    ('ffmpeg', 'ffmpeg-6.0.1.tar.gz', 'https://ffmpeg.org/releases/ffmpeg-6.0.1.tar.gz',
     '375fd8abab657d18578554927d23abfc9cb3b6794bd9839330230cf5f9fcea26'),
    ('libaribcaption', 'libaribcaption-1.1.2.tar.gz',
     'https://codeload.github.com/xqq/libaribcaption/tar.gz/refs/tags/v1.1.2',
     '649b50bde99272b97c66af2a8400163e2f84eae072d252daa26baaaf0866a1c2'),
]


def main():
    cache = ROOT / '.cache'
    cache.mkdir(exist_ok=True)
    (ROOT / 'deps').mkdir(exist_ok=True)
    for name, filename, url, expected in DEPENDENCIES:
        target = ROOT / 'deps' / name
        marker = target / '.arib-source-ready'
        if marker.exists() and marker.read_text().strip() == expected:
            continue
        archive = cache / filename
        if not archive.exists():
            with urllib.request.urlopen(url, timeout=60) as src, archive.with_suffix('.part').open('wb') as dst:
                shutil.copyfileobj(src, dst)
            archive.with_suffix('.part').replace(archive)
        if hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
            raise RuntimeError(f'SHA-256 mismatch: {filename}')
        if target.exists():
            raise RuntimeError(f'Incomplete source directory exists: {name}; remove it before retrying')
        with tarfile.open(archive, 'r:gz') as tar:
            prefix = tar.getnames()[0].split('/')[0]
            tar.extractall(ROOT / 'deps', filter='data')
        extracted = ROOT / 'deps' / prefix
        if extracted != target:
            extracted.rename(target)
        if name == 'ffmpeg':
            subprocess.run(['patch', '-p1', '-i', str(ROOT / 'patches/ffmpeg-6.0.1-libaribcaption.patch')], cwd=target, check=True)
        marker.write_text(expected + '\n')
        print(f'{name}: verified and prepared')


if __name__ == '__main__':
    main()
