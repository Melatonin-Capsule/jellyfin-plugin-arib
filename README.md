# ARIB Subtitles for Jellyfin

[日本語](README.md) | [简体中文](README.zh-CN.md) | [English](README.en.md)

日本のデジタル放送に含まれる **ARIB STD-B24 字幕**を、Jellyfin のライブ TV と録画で利用するための実験的なプラグインです。

- **ライブ TV**：ARIB 字幕を DVB ビットマップ字幕へ変換し、Jellyfin の字幕メニューから選択できます。
- **録画**：TS 録画から日本語の SRT / ASS 外部字幕を抽出します。元の録画ファイルは変更しません。
- **映像・音声**：字幕ブリッジでは再エンコードしません。配信時のトランスコードは Jellyfin が端末の対応状況に応じて行います。

検証環境では、ブラウザー・スマートフォン・テレビでライブ字幕の表示を確認しました。

## 対応環境

| 項目 | 検証済みの構成 |
| --- | --- |
| Jellyfin Server | **10.11.6 / .NET 9** |
| 配布バイナリ | **Linux x86_64** |
| 放送ソース | Mirakurun が出力する ARIB 字幕付き MPEG-TS |
| 日本語描画 | システムの日本語フォント、FreeType、fontconfig |
| ライブ配信 | MPEG-TS / fMP4 HLS、字幕表示時のハードウェアトランスコード |
| 録画 | `.ts` / `.m2ts` / `.mts` |

他の Jellyfin バージョン、Windows、macOS、ARM 向けバイナリは未検証です。配布ネイティブバイナリには glibc 2.35 以降と対応する C++ ランタイムが必要です。環境が合わない場合はソースからビルドしてください。

## 構成

```mermaid
flowchart LR
  M[Mirakurun / ARIB 付き TS] --> B[ローカル字幕ブリッジ]
  B -->|元の映像・音声 + DVB 字幕| J[Jellyfin]
  J --> C[ブラウザー・スマートフォン・テレビ]
  R[録画 TS] --> E[プラグインの字幕抽出タスク]
  E --> S[SRT / ASS 外部字幕]
  S --> J
```

ライブには **Jellyfin プラグインと字幕ブリッジの両方**が必要です。録画字幕の抽出だけを使う場合、ライブ用ブリッジの起動は不要です。Jellyfin 本体と標準の `jellyfin-ffmpeg` はそのまま利用します。

## インストール

配布物は [Releases](https://github.com/Melatonin-Capsule/jellyfin-plugin-arib/releases) から取得してください。現在は手動インストール方式です。

### 1. Jellyfin プラグイン

1. Jellyfin を停止します。
2. プラグイン ZIP を、Jellyfin のプラグインディレクトリ内の `ARIB Subtitles_0.1.1.0` フォルダーへ展開します。
3. `native/ffmpeg-arib` に実行権限を付けます。
4. Jellyfin を起動し、ダッシュボードのプラグイン一覧で **ARIB Subtitles** を確認します。

Docker の `/config` を使用している構成では、展開後の配置は次のようになります。

```text
/config/plugins/ARIB Subtitles_0.1.1.0/
├── Jellyfin.Plugin.Arib.dll
├── meta.json
├── native/
│   └── ffmpeg-arib
└── licenses/
```

```bash
chmod +x '/config/plugins/ARIB Subtitles_0.1.1.0/native/ffmpeg-arib'
```

上記パスはコンテナー内の例です。ホスト側では、対応するボリュームのパスに読み替えてください。プラグインは初期状態でライブ字幕・録画抽出ともに無効です。

### 2. ライブ用字幕ブリッジ

Mirakurun と同じホストで動かす場合の例です。

```bash
sudo tar -xzf Jellyfin.ARIB-live-helper-0.1.1.0-linux-x64.tar.gz -C /opt
sudo install -d /etc/jellyfin-arib
sudo install -m 644 /opt/jellyfin-arib/examples/bridge.env /etc/jellyfin-arib/bridge.env
sudo install -m 644 /opt/jellyfin-arib/packaging/jellyfin-arib-bridge.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now jellyfin-arib-bridge.service
curl http://127.0.0.1:40777/health
```

日本語フォント、fontconfig、FreeType、および C++ ランタイムも必要です。Debian / Ubuntu 系では `fonts-noto-cjk`、`fontconfig`、`libfreetype6`、`libstdc++6` などを用意してください。

`/etc/jellyfin-arib/bridge.env` で次の項目を設定できます。

| 変数 | 既定値 | 用途 |
| --- | --- | --- |
| `MIRAKURUN_URL` | `http://127.0.0.1:40772` | Mirakurun の HTTP API |
| `ARIB_BIND` | `127.0.0.1` | ブリッジの待受アドレス |
| `ARIB_PORT` | `40777` | 待受ポート |
| `ARIB_MAX_STREAMS` | `4` | 同時変換接続数 |
| `ARIB_REMUX_BINARY` | `bin/arib-remux` | ヘルパーの実行ファイル |
| `ARIB_SERVICE_OVERRIDES_FILE` | 未設定 | サービス別の入力 URL 設定 |

設定変更後はブリッジを再起動してください。サービス一覧は起動時に Mirakurun から読み込みます。

**ネットワーク構成に注意してください。** Jellyfin が Docker のブリッジネットワークで動作している場合、コンテナー内の `127.0.0.1` はホストを指しません。Jellyfin から到達可能な待受アドレスとブリッジ URL を指定してください。ブリッジに認証機能はないため、インターネットへ直接公開しないでください。

### 3. チャンネルの対応付け

Jellyfin と Mirakurun ではチャンネル ID が異なるため、対応表を設定します。

```bash
read -r -s -p 'Jellyfin API key: ' JELLYFIN_API_KEY
echo
export JELLYFIN_API_KEY
python3 tools/map_channels.py --output channel-mappings.json
unset JELLYFIN_API_KEY
```

このツールは、全角・半角・空白の違いを正規化した名前で一意に一致するチャンネルだけを出力します。名前が一致しない場合や候補が複数ある場合は、表示される候補を確認して手動で補ってください。Jellyfin の設定は自動変更しません。

ダッシュボード → プラグイン → **ARIB Subtitles** を開き、次の項目を設定します。

1. **ブリッジ URL**：Jellyfin サーバーから接続可能な URL。
2. **チャンネル対応表**：生成した JSON 配列を貼り付けます。
3. **ライブ字幕ブリッジを有効にする**：有効にして保存します。

`ItemId` は Jellyfin のチャンネル GUID、`ServiceId` は Mirakurun の `/api/services` にある **`id`（複合サービス ID）**です。放送の `serviceId` 単体とは異なります。

再生中の画面を閉じてチャンネルを開き直し、字幕メニューから **ARIB 日本語字幕** を選択してください。未登録のチャンネルは従来の再生経路を利用します。

## 録画字幕

設定画面で、Jellyfin から見える録画フォルダーを指定して「録画字幕を1時間ごとに抽出する」を有効にします。Jellyfin の実行ユーザーに、録画フォルダーへの書き込み権限が必要です。

- 既定では1時間ごとに最大4ファイルを処理します。
- 更新から3分以内のファイルは一旦スキップし、抽出後にもファイルが変化していないか確認します。
- 新しい録画から優先して処理し、抽出済みファイルの状態は Jellyfin のデータディレクトリに保存します。
- 「スケジュールされたタスク」から **録画から ARIB 字幕を抽出** を手動実行できます。
- 抽出した字幕を Jellyfin のライブラリーへ反映します。

```text
番組.m2ts
番組.jpn.arib.default.srt  # 既定のプレーンテキスト字幕
番組.jpn.arib.ass          # 色・配置などを含む字幕
```

SRT は機種間の互換性を優先し、ASS はより多くの装飾情報を保持します。DRCS などの特殊字形をテキスト字幕で完全に再現できない場合があります。ライブのビットマップ字幕は、画像として描画した字形を送ります。

## 二重音声サービスとの併用

既存の無再エンコード二重音声分離サービスを使用する場合、サービスごとに入力を差し替えられます。例えば CNNj 用ヘルパーがある構成では、次のような JSON を指定します。

```json
{
  "700354": "http://127.0.0.1:40773/cnnj.ts"
}
```

このファイルを `ARIB_SERVICE_OVERRIDES_FILE` で指定してください。差し替え先は **ARIB 字幕を保持した MPEG-TS**を出力する必要があります。二重音声分離サービス自体は本リポジトリーに含まれません。

## 検証内容と制限

- 開発環境で20の代表チャンネルを検証しました。地上波の主チャンネル11局、主要 BS 6局、CS 3局について、字幕を選択した fMP4 HLS の出力とデコードを確認しています。全番組の字幕の存在を保証するものではありません。
- ブラウザー・スマートフォン・テレビでライブ字幕表示の動作確認を得ています。
- 録画から SRT / ASS を抽出し、Jellyfin が外部字幕として認識して WebVTT を配信できることを確認しています。
- 接続直後の不完全な AAC / PES、重複 DTS を処理し、最初のキーフレームから映像・音声を出力します。有効な出力パケットの圧縮内容と PTS / DTS を元データと照合しています。
- ブラウザーの fMP4 配信では、Jellyfin の AAC ADTS → ASC 処理が適用されるコンテナー識別子を使用します。
- 字幕ブリッジの段階では映像・音声を再エンコードしません。ビットマップ字幕を端末で表示できない場合、Jellyfin が映像へ字幕を焼き込むためトランスコードが必要になります。
- 開始時のバッファリングは、検証環境で多くの HD 画質チャンネルが約12～15秒、CNNj が約20秒でした。CNNj は元の SD 画質です。
- 字幕が放送されていない番組には字幕は表示されません。音声認識機能はありません。
- 生放送の字幕制作に伴う遅延は解消しません。
- DVB への変換により字幕時刻の一部は秒単位になります。終了時刻がない字幕は、置換・消去または最大255秒のタイムアウトまで保持します。
- 1440×1080 の非正方画素に対応する字幕キャンバスの調整を行っています。SD・4:3・ワンセグの表示位置は、十分な実機検証ができていません。
- 現在の録画判定は更新時刻とファイルサイズによるものです。録画バックエンドとの排他的なロック連携は行いません。
- 字幕が既に除去された MP4 から元の ARIB 字幕を復元することはできません。

## ソースからビルド

ビルド手順、固定バージョン、配布物の作成については [ビルド手順](docs/BUILD.md) を参照してください。

## 無効化・削除

プラグイン設定でライブ字幕ブリッジを無効にすると、新しく開くライブ再生は従来の経路に戻ります。録画抽出も個別に無効化できます。削除する場合は Jellyfin を停止してプラグインフォルダーを取り除き、再起動してください。生成済み SRT / ASS は録画フォルダーに残ります。

## ライセンス・謝辞

本プロジェクトは **GPL-2.0-or-later** です。外部コンポーネントにはそれぞれのライセンスが適用されます。

- [Jellyfin](https://github.com/jellyfin/jellyfin)：プラグイン API と字幕配信基盤。
- [FFmpeg](https://ffmpeg.org/) 6.0.1：最小構成の字幕処理用ビルド。LGPL-2.1-or-later。
- [libaribcaption](https://github.com/xqq/libaribcaption) 1.1.2：ARIB STD-B24 のデコード・描画。MIT。
- FreeType / fontconfig：システムが提供するフォント描画基盤。日本語フォントとシステムライブラリーは同梱しません。

詳細は [NOTICE](NOTICE) と [licenses/](licenses/) を参照してください。ネイティブバイナリに対応する外部ライブラリーのソースは、各リリースのソースアーカイブにも含めます。
