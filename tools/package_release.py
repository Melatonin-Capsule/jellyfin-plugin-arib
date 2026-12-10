#!/usr/bin/env python3
"""Build release archives from tracked code and explicit binary inputs."""
import hashlib
import json
import shutil
import subprocess
import tarfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    version = ET.parse(ROOT / 'plugin/Arib.csproj').findtext('./PropertyGroup/Version')
    out = ROOT / 'dist'
    out.mkdir(exist_ok=True)
    inputs = {
        'Jellyfin.Plugin.Arib.dll': ROOT / 'plugin/bin/Release/net9.0/Jellyfin.Plugin.Arib.dll',
        'native/ffmpeg-arib': ROOT / 'install/bin/ffmpeg',
    }
    for path in [*inputs.values(), ROOT / 'bin/arib-remux']:
        if not path.is_file():
            raise SystemExit(f'Build input is missing: {path.relative_to(ROOT)}')
    meta = {'name': 'ARIB Subtitles', 'guid': 'a7041b58-120e-459f-ad54-f9e63708c70b',
            'version': version, 'targetAbi': '10.11.6.0', 'owner': 'Melatonin-Capsule',
            'description': 'ARIB 字幕のライブ表示・録画字幕抽出を支援する実験的プラグイン',
            'status': 'Active', 'autoUpdate': False, 'assemblies': ['Jellyfin.Plugin.Arib.dll']}
    with zipfile.ZipFile(out / f'Jellyfin.Plugin.Arib-{version}-linux-x64.zip', 'w', zipfile.ZIP_DEFLATED) as z:
        for name, path in inputs.items():
            z.write(path, name)
        z.writestr('meta.json', json.dumps(meta, ensure_ascii=False, indent=2) + '\n')
        for name in ['README.md', 'NOTICE', 'LICENSE']:
            z.write(ROOT / name, name)
        for p in sorted((ROOT / 'licenses').iterdir()):
            z.write(p, 'licenses/' + p.name)
    with tarfile.open(out / f'Jellyfin.ARIB-live-helper-{version}-linux-x64.tar.gz', 'w:gz') as t:
        for name in ['bin/arib-remux', 'bridge_server.py', 'packaging/jellyfin-arib-bridge.service',
                     'examples/bridge.env', 'examples/service-overrides.json', 'README.md', 'NOTICE', 'LICENSE', 'licenses']:
            t.add(ROOT / name, arcname='jellyfin-arib/' + name)
    tracked = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')
    def filter_source(info):
        return None if any(part in ('.git', '__pycache__') for part in Path(info.name).parts) else info
    with tarfile.open(out / f'Jellyfin.Plugin.Arib-{version}-sources.tar.gz', 'w:gz') as t:
        prefix = f'jellyfin-plugin-arib-{version}/'
        for name in tracked:
            if name and (ROOT / name).is_file():
                t.add(ROOT / name, arcname=prefix + name, filter=filter_source)
        for name in ['ffmpeg', 'libaribcaption']:
            if not (ROOT / 'deps' / name).is_dir():
                raise SystemExit('Run tools/fetch-deps.py before packaging corresponding source')
            t.add(ROOT / 'deps' / name, arcname=prefix + 'deps/' + name, filter=filter_source)
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    manifest = {'version': version, 'source_revision': revision, 'jellyfin': '10.11.6',
                'platform': 'linux-x64', 'ffmpeg': '6.0.1 + libaribcaption backport', 'libaribcaption': '1.1.2',
                'inputs_sha256': {name: hashlib.sha256(p.read_bytes()).hexdigest() for name, p in inputs.items()}}
    manifest['inputs_sha256']['arib-remux'] = hashlib.sha256((ROOT / 'bin/arib-remux').read_bytes()).hexdigest()
    (out / 'build-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    lines = [hashlib.sha256(p.read_bytes()).hexdigest() + '  ' + p.name
             for p in sorted(out.iterdir()) if p.name != 'SHA256SUMS' and p.is_file()]
    (out / 'SHA256SUMS').write_text('\n'.join(lines) + '\n')
    for p in sorted(out.iterdir()):
        print(p.name, p.stat().st_size)


if __name__ == '__main__':
    main()
