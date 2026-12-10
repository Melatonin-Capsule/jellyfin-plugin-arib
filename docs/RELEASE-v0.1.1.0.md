## ARIB Subtitles for Jellyfin — 初回公開版

Jellyfin 10.11.6 向けの実験的プラグインです。

- ライブの ARIB STD-B24 字幕を DVB ビットマップ字幕へ変換。
- 録画 TS から日本語 SRT / ASS 外部字幕を抽出。
- サーバー URL、録画フォルダー、チャンネル対応表を設定可能。
- 日本語の設定画面・導入手順・ビルド手順を同梱。

### 配布物

- `Jellyfin.Plugin.Arib-0.1.1.0-linux-x64.zip`：Jellyfin プラグインと録画字幕抽出用 FFmpeg。
- `Jellyfin.ARIB-live-helper-0.1.1.0-linux-x64.tar.gz`：ライブ用ローカル字幕ブリッジと実行ファイル。
- `Jellyfin.Plugin.Arib-0.1.1.0-sources.tar.gz`：対応ソース。変更適用済み FFmpeg / libaribcaption を含みます。
- `SHA256SUMS` / `build-manifest.json`：チェックサムとビルド情報。

ライブ字幕にはプラグインとブリッジの両方が必要です。初期状態では機能を無効にしているため、README に従ってチャンネル対応表と各パスを設定してください。

### 検証

開発環境で20の代表チャンネルの字幕付き fMP4 HLS 出力・デコードを確認し、ブラウザー・スマートフォン・テレビでの字幕表示の動作確認を得ています。公開版についても、独立した Jellyfin インスタンスでライブ字幕配信と録画字幕抽出を確認しています。

配布バイナリは Linux x86_64 用で、glibc 2.35 以降と対応する C++ ランタイム、日本語フォント等が必要です。字幕表示時には端末に応じて Jellyfin の映像トランスコードが発生します。

インストール方法と既知の制限は README を参照してください。
