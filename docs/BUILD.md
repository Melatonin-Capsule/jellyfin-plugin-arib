# ビルド手順

## 必要なもの

- Linux x86_64（開発・検証は Ubuntu 24.04 系）
- .NET SDK 9
- CMake 3.28 以降、Ninja、GNU Make、C/C++ コンパイラー
- Python 3.12 以降、`patch`、`pkg-config`
- FreeType / fontconfig / zlib の開発パッケージ
- 日本語フォント（例：Noto Sans CJK JP）
- Jellyfin Server 10.11.6 の参照アセンブリ

Ubuntu 24.04 のネイティブ依存関係の例：

```bash
sudo apt-get install build-essential cmake ninja-build pkg-config patch \
  python3 libfreetype6-dev libfontconfig1-dev zlib1g-dev fonts-noto-cjk
```

.NET SDK は環境に合わせて導入してください。

## 参照アセンブリ

実行中の Jellyfin 10.11.6 コンテナーからコピーできます。

```bash
./tools/copy-jellyfin-refs.sh jellyfin
```

Docker を使わない場合、次の DLL を Jellyfin の配布ディレクトリから `plugin/refs/` へ配置します。このディレクトリは Git 管理対象外です。

```text
MediaBrowser.Common.dll
MediaBrowser.Controller.dll
MediaBrowser.Model.dll
Jellyfin.Api.dll
Jellyfin.Data.dll
```

## 依存ソースとビルド

```bash
./build.sh
```

`tools/fetch-deps.py` が固定バージョンのアーカイブを取得し、SHA-256 を検証してから展開します。FFmpeg には `patches/ffmpeg-6.0.1-libaribcaption.patch` を適用します。取得したファイルは `.cache/`、展開したソースは `deps/` に保存します。

| コンポーネント | バージョン | SHA-256 |
| --- | --- | --- |
| FFmpeg | 6.0.1 | `375fd8abab657d18578554927d23abfc9cb3b6794bd9839330230cf5f9fcea26` |
| libaribcaption | 1.1.2 | `649b50bde99272b97c66af2a8400163e2f84eae072d252daa26baaaf0866a1c2` |

FFmpeg の ARIB デコーダーは、新しい FFmpeg の実装を 6.0.1 へ移植したものです。登録・ビットマップ出力・消去・プロファイル互換性の変更はパッチに保存しています。

ビルド結果：

```text
plugin/bin/Release/net9.0/Jellyfin.Plugin.Arib.dll
bin/arib-remux
install/bin/ffmpeg
```

字幕抽出用 FFmpeg は最小構成です。通常の Jellyfin 動画トランスコード用 FFmpeg として使用しないでください。

## 配布物の作成

```bash
python3 tools/package_release.py
```

`dist/` に以下を生成します。

- Jellyfin プラグイン ZIP（DLL、字幕抽出用 FFmpeg、ライセンス）
- ライブ用ヘルパーの tar.gz（実行ファイル、HTTP ブリッジ、systemd 設定例）
- 対応ソース tar.gz（本プロジェクト、変更適用済み FFmpeg、libaribcaption）
- SHA-256 一覧

ソースアーカイブは Git 管理対象のプロジェクトファイルと、必要な外部ソースだけを明示的に選択します。API キー、実環境のチャンネル対応表、録画ファイル、サーバーデータベースは含めません。

## 確認

```bash
python3 -m unittest discover -s tests -v
bash -n build.sh tools/copy-jellyfin-refs.sh
dotnet build plugin/Arib.csproj -c Release --nologo
```

自動テストは放送の録画データを同梱せず、設定・チャンネル対応・HTTP ルーティングを検証します。実放送の文字、DRCS、色、消去、ライブ再生は、ARIB 字幕を含むソースを用意して確認してください。
