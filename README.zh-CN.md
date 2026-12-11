# ARIB Subtitles for Jellyfin

[日本語](README.md) | [简体中文](README.zh-CN.md) | [English](README.en.md)

实验性 Jellyfin 插件，让日本数字电视广播中的 **ARIB STD-B24 字幕**可以用于直播和录像。

- **直播**：将 ARIB 转为 DVB 位图字幕，在 Jellyfin 字幕菜单中选择。
- **录像**：从 TS 录像提取日文 SRT / ASS 外部字幕，保留原始录像文件。
- **画质与音质**：字幕桥接过程不重新编码音视频；Jellyfin 根据播放设备的能力决定是否转码。

开发环境已确认浏览器、手机和电视可以显示直播字幕。

## 支持环境

| 项目 | 已验证配置 |
| --- | --- |
| Jellyfin Server | **10.11.6 / .NET 9** |
| 发布二进制 | **Linux x86_64** |
| 直播源 | Mirakurun 输出的、保留 ARIB 字幕的 MPEG-TS |
| 日文渲染 | 系统日文字体、FreeType、fontconfig |
| 直播分发 | MPEG-TS / fMP4 HLS，显示字幕时的硬件转码 |
| 录像格式 | `.ts` / `.m2ts` / `.mts` |

其他 Jellyfin 版本、Windows、macOS 和 ARM 未验证。原生二进制需要 glibc 2.35 或更新版本，以及兼容的 C++ 运行库；环境不兼容时请从源码构建。

## 工作方式

直播路径为 **Mirakurun → 字幕桥接服务 → Jellyfin → 客户端**。桥接服务保留压缩音视频，把 ARIB 字幕转为 DVB 位图字幕。客户端无法直接显示位图字幕时，Jellyfin 通过视频转码将其烧录到画面中。

直播需要同时安装 **Jellyfin 插件和字幕桥接服务**。只提取录像字幕时，无需启动直播桥接服务。继续使用原有 Jellyfin 和标准 `jellyfin-ffmpeg`。

## 安装

从 [Releases](https://github.com/Melatonin-Capsule/jellyfin-plugin-arib/releases) 下载对应文件，目前采用手动安装。

### 1. Jellyfin 插件

1. 停止 Jellyfin。
2. 将插件 ZIP 解压到插件目录下的 `ARIB Subtitles_0.1.1.0` 文件夹。
3. 为 `native/ffmpeg-arib` 添加执行权限。
4. 启动 Jellyfin，在控制台的插件列表中确认 **ARIB Subtitles**。

使用 Docker `/config` 的布局示例：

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

以上是容器内路径；在宿主机操作时请换成对应的卷路径。插件初始状态下，直播字幕和录像字幕提取均未启用。

### 2. 直播字幕桥接服务

以下示例将桥接服务安装在 Mirakurun 所在的主机：

```bash
sudo tar -xzf Jellyfin.ARIB-live-helper-0.1.1.0-linux-x64.tar.gz -C /opt
sudo install -d /etc/jellyfin-arib
sudo install -m 644 /opt/jellyfin-arib/examples/bridge.env /etc/jellyfin-arib/bridge.env
sudo install -m 644 /opt/jellyfin-arib/packaging/jellyfin-arib-bridge.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now jellyfin-arib-bridge.service
curl http://127.0.0.1:40777/health
```

还需要日文字体、fontconfig、FreeType 和 C++ 运行库。Debian / Ubuntu 可安装 `fonts-noto-cjk`、`fontconfig`、`libfreetype6` 和 `libstdc++6`。

修改 `/etc/jellyfin-arib/bridge.env` 后重启桥接服务：

| 变量 | 默认值 | 用途 |
| --- | --- | --- |
| `MIRAKURUN_URL` | `http://127.0.0.1:40772` | Mirakurun HTTP API |
| `ARIB_BIND` | `127.0.0.1` | 监听地址 |
| `ARIB_PORT` | `40777` | 监听端口 |
| `ARIB_MAX_STREAMS` | `4` | 最大同时转换连接数 |
| `ARIB_REMUX_BINARY` | `bin/arib-remux` | 原生转换程序 |
| `ARIB_SERVICE_OVERRIDES_FILE` | 未设置 | 按频道覆盖输入 URL 的 JSON 文件 |

服务启动时会读取 Mirakurun 的频道列表。**Docker 桥接网络中的 `127.0.0.1` 指向容器本身**，需要设置 Jellyfin 能访问的监听地址和桥接 URL。桥接服务没有认证功能，请勿直接暴露到互联网。

### 3. 频道对应关系

Jellyfin 和 Mirakurun 的频道 ID 不同，可用辅助工具生成对应表：

```bash
read -r -s -p 'Jellyfin API key: ' JELLYFIN_API_KEY
echo
export JELLYFIN_API_KEY
python3 tools/map_channels.py --output channel-mappings.json
unset JELLYFIN_API_KEY
```

工具仅输出经过全角、半角和空白规范化后，名称唯一匹配的频道。没有匹配或存在多个候选时，需要核对后手动补充。工具不会自动修改 Jellyfin 设置。

进入控制台 → 插件 → **ARIB Subtitles**：

1. 填写 Jellyfin 服务器能够访问的桥接 URL。
2. 将生成的 JSON 数组粘贴到频道对应表。
3. 启用直播字幕桥接并保存。

`ItemId` 是 Jellyfin 频道 GUID；`ServiceId` 是 Mirakurun `/api/services` 中的 **`id`，即复合服务 ID**，不是广播 `serviceId` 字段。

退出当前播放器，重新打开频道，在字幕菜单选择 **ARIB 日本語字幕**。未配置对应关系的频道继续使用原有播放路径。

## 录像字幕

在插件设置中填写 Jellyfin 能访问的录像目录，并启用每小时提取。Jellyfin 运行用户需要拥有录像目录的写入权限。

- 默认每小时最多处理 4 个文件，优先处理较新的录像。
- 暂时跳过最近 3 分钟内有更新的文件；提取后再次检查大小和修改时间。
- 已处理状态保存在 Jellyfin 数据目录中。
- 可从计划任务手动运行 **録画から ARIB 字幕を抽出**。
- 提取后会刷新 Jellyfin 对外部字幕的识别。

```text
节目.m2ts
节目.jpn.arib.default.srt  # 默认纯文本字幕
节目.jpn.arib.ass          # 保留更多颜色、位置等样式
```

SRT 优先考虑设备兼容性，ASS 保留更多样式。文本字幕可能无法完整还原 DRCS 自定义字形；直播位图字幕发送的是渲染后的图像。

## 与双语音频服务配合

如果已经部署了保留原始音视频的双语音频分离服务，可以通过 `ARIB_SERVICE_OVERRIDES_FILE` 指定按频道覆盖输入的 JSON，例如：

```json
{"700354": "http://127.0.0.1:40773/cnnj.ts"}
```

覆盖 URL 必须输出 **保留 ARIB 字幕的 MPEG-TS**。本仓库不包含双语音频分离服务。

## 验证与限制

- 开发环境测试了 20 个代表频道：11 个地面主频道、6 个主要 BS 频道和 3 个 CS 频道，确认选择字幕后的 fMP4 HLS 输出可以解码。这不代表每个节目都带字幕。
- 已确认浏览器、手机和电视显示直播字幕；录像 SRT / ASS 可被 Jellyfin 识别并转换为 WebVTT 分发。
- 已处理接通时不完整的 AAC / PES 和重复 DTS，从首个关键帧开始输出音视频；对有效输出包核对了压缩内容和 PTS / DTS。
- 浏览器 fMP4 路径使用可触发 Jellyfin AAC ADTS → ASC 处理的容器标识。
- 桥接过程不重新编码音视频；客户端显示位图字幕可能需要 Jellyfin 转码烧录。
- 开发环境中，多数 HD 频道首次缓冲约 12–15 秒，CNNj 约 20 秒。CNNj 保持原始 SD 画质。
- 没有广播字幕的节目不会出现字幕；本项目不包含语音识别。
- 无法消除电视台制作直播字幕本身产生的延迟。
- DVB 转换使部分字幕时刻只有秒级精度；无结束时间的字幕会保留到替换、清除或最长 255 秒超时。
- 已调整 1440×1080 非方形像素的字幕画布；SD、4:3 和 One-Seg 的位置尚未充分实机验证。
- 录像状态依据修改时间和文件大小判断，没有与录像后端建立排他锁。
- 无法从已经丢失 ARIB 字幕的 MP4 恢复原始字幕。

## 从源码构建

需要 Linux x86_64、.NET SDK 9、CMake 3.28+、Ninja、GNU Make、C/C++ 编译器、Python 3.12+、`patch`、`pkg-config`，以及 FreeType / fontconfig / zlib 开发包和日文字体。

```bash
./tools/copy-jellyfin-refs.sh jellyfin  # 从 Jellyfin 10.11.6 容器取得引用 DLL
./build.sh
python3 tools/package_release.py
```

依赖下载会校验 SHA-256。构建产物和完整依赖版本见[日文构建说明](docs/BUILD.md)。专用字幕 FFmpeg 不是完整的视频转码 FFmpeg，不能替换系统的 `jellyfin-ffmpeg`。

## 停用与卸载

关闭直播桥接后，新打开的直播恢复原有路径。录像提取可单独关闭。卸载时停止 Jellyfin，删除插件文件夹，再启动 Jellyfin。已经生成的 SRT / ASS 会保留在录像目录中。

## 许可证与致谢

本项目为 **GPL-2.0-or-later**。感谢 [Jellyfin](https://github.com/jellyfin/jellyfin)、[FFmpeg](https://ffmpeg.org/) 6.0.1（本构建为 LGPL-2.1-or-later）、[libaribcaption](https://github.com/xqq/libaribcaption) 1.1.2（MIT）、FreeType 和 fontconfig。日文字体和系统库未随包分发。

详见 [NOTICE](NOTICE) 和 [licenses/](licenses/)。每个发行版本的源码包包含所发布原生二进制对应的外部库源码。
