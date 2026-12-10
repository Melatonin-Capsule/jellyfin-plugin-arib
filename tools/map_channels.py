#!/usr/bin/env python3
"""Create a channel map without guessing ambiguous station names."""
import argparse
import json
import os
import sys
import unicodedata
import urllib.request
from collections import defaultdict


def normalize(name):
    return ''.join(unicodedata.normalize('NFKC', name or '').split()).casefold()


def match_channels(channels, services):
    by_name = defaultdict(list)
    for service in services:
        if service.get('type') == 1:
            by_name[normalize(service['name'])].append(service)
    mappings, unresolved = [], []
    for channel in channels:
        candidates = by_name.get(normalize(channel['Name']), [])
        if len(candidates) == 1:
            mappings.append({'ItemId': channel['Id'].replace('-', '').lower(),
                             'ServiceId': int(candidates[0]['id'])})
        else:
            unresolved.append({'name': channel['Name'], 'item_id': channel['Id'],
                               'candidate_service_ids': [s['id'] for s in candidates]})
    return mappings, unresolved


def main():
    parser = argparse.ArgumentParser(description='Jellyfin / Mirakurun のチャンネル対応表を作成します。')
    parser.add_argument('--jellyfin-url', default=os.environ.get('JELLYFIN_URL', 'http://127.0.0.1:8096'))
    parser.add_argument('--mirakurun-url', default=os.environ.get('MIRAKURUN_URL', 'http://127.0.0.1:40772'))
    parser.add_argument('--output', default='channel-mappings.json')
    args = parser.parse_args()
    token = os.environ.get('JELLYFIN_API_KEY')
    if not token:
        parser.error('環境変数 JELLYFIN_API_KEY を設定してください。トークンは出力しません。')
    def get(url, headers=None):
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers or {}), timeout=20) as response:
            return json.load(response)
    try:
        channels = get(args.jellyfin_url.rstrip('/') + '/LiveTv/Channels?Limit=10000', {'X-Emby-Token': token})['Items']
        services = get(args.mirakurun_url.rstrip('/') + '/api/services')
        mappings, unresolved = match_channels(channels, services)
        with open(args.output, 'w', encoding='utf-8') as f:
            json.dump(mappings, f, ensure_ascii=False, indent=2)
            f.write('\n')
        print(f'{len(mappings)} チャンネルを保存しました。未一致・重複: {len(unresolved)}', file=sys.stderr)
        if unresolved:
            print(json.dumps(unresolved, ensure_ascii=False, indent=2), file=sys.stderr)
        return 0
    except Exception as error:
        # Avoid printing a request or response which might contain credentials.
        print(f'対応表の作成に失敗しました: {type(error).__name__}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
