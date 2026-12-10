#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
container="${1:-jellyfin}"
mkdir -p plugin/refs
for assembly in MediaBrowser.Common MediaBrowser.Controller MediaBrowser.Model Jellyfin.Api Jellyfin.Data; do
  docker cp "$container:/jellyfin/$assembly.dll" "plugin/refs/$assembly.dll"
done
echo 'Jellyfin の参照アセンブリをコピーしました。対応バージョンは README を確認してください。'
