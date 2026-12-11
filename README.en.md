# ARIB Subtitles for Jellyfin

[日本語](README.md) | [简体中文](README.zh-CN.md) | [English](README.en.md)

An experimental Jellyfin plugin for **ARIB STD-B24 captions** carried by Japanese digital television, supporting both live TV and recordings.

- **Live TV:** converts ARIB captions into selectable DVB bitmap subtitles.
- **Recordings:** extracts Japanese SRT / ASS sidecar subtitles from TS recordings without changing the original files.
- **Video and audio:** the subtitle bridge does not re-encode them. Jellyfin decides whether playback needs transcoding for the client.

Live captions have been confirmed on a browser, phone and television in the development setup.

## Requirements

| Component | Tested configuration |
| --- | --- |
| Jellyfin Server | **10.11.6 / .NET 9** |
| Published binaries | **Linux x86_64** |
| Live source | Mirakurun MPEG-TS retaining ARIB captions |
| Japanese rendering | System Japanese fonts, FreeType and fontconfig |
| Live delivery | MPEG-TS / fMP4 HLS, hardware transcoding with subtitles |
| Recordings | `.ts` / `.m2ts` / `.mts` |

Other Jellyfin versions, Windows, macOS and ARM builds are untested. Native binaries require glibc 2.35 or later and a compatible C++ runtime. Build from source if your environment differs.

## How it works

The live path is **Mirakurun → local subtitle bridge → Jellyfin → client**. The bridge preserves compressed video/audio and converts ARIB into DVB bitmap subtitles. If the client cannot render those subtitles, Jellyfin transcodes the video to burn them in.

Live TV requires **both the Jellyfin plugin and the subtitle bridge**. Recording-only extraction does not require the live bridge. The existing Jellyfin installation and standard `jellyfin-ffmpeg` remain in use.

## Installation

Download the packages from [Releases](https://github.com/Melatonin-Capsule/jellyfin-plugin-arib/releases). Installation is currently manual.

### 1. Jellyfin plugin

1. Stop Jellyfin.
2. Extract the plugin ZIP into `ARIB Subtitles_0.1.1.0` inside Jellyfin's plugin directory.
3. Make `native/ffmpeg-arib` executable.
4. Start Jellyfin and check for **ARIB Subtitles** in Dashboard → Plugins.

Example layout for a Docker installation using `/config`:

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

These are container paths; use the corresponding volume paths when working on the host. Live captions and recording extraction are both disabled by default.

### 2. Live subtitle bridge

Example installation on the Mirakurun host:

```bash
sudo tar -xzf Jellyfin.ARIB-live-helper-0.1.1.0-linux-x64.tar.gz -C /opt
sudo install -d /etc/jellyfin-arib
sudo install -m 644 /opt/jellyfin-arib/examples/bridge.env /etc/jellyfin-arib/bridge.env
sudo install -m 644 /opt/jellyfin-arib/packaging/jellyfin-arib-bridge.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now jellyfin-arib-bridge.service
curl http://127.0.0.1:40777/health
```

Install Japanese fonts, fontconfig, FreeType and the C++ runtime too. Debian / Ubuntu packages include `fonts-noto-cjk`, `fontconfig`, `libfreetype6` and `libstdc++6`.

Configure `/etc/jellyfin-arib/bridge.env`, then restart the bridge:

| Variable | Default | Purpose |
| --- | --- | --- |
| `MIRAKURUN_URL` | `http://127.0.0.1:40772` | Mirakurun HTTP API |
| `ARIB_BIND` | `127.0.0.1` | Listen address |
| `ARIB_PORT` | `40777` | Listen port |
| `ARIB_MAX_STREAMS` | `4` | Concurrent conversion connections |
| `ARIB_REMUX_BINARY` | `bin/arib-remux` | Native converter |
| `ARIB_SERVICE_OVERRIDES_FILE` | Unset | JSON file overriding source URLs by service |

The service list is loaded from Mirakurun at startup. **Inside a Docker bridge network, `127.0.0.1` refers to the container itself.** Choose a listen address and bridge URL reachable from Jellyfin. The bridge has no authentication; do not expose it directly to the Internet.

### 3. Channel mappings

Jellyfin and Mirakurun use different channel IDs. Generate a mapping with:

```bash
read -r -s -p 'Jellyfin API key: ' JELLYFIN_API_KEY
echo
export JELLYFIN_API_KEY
python3 tools/map_channels.py --output channel-mappings.json
unset JELLYFIN_API_KEY
```

The tool only includes unique channel-name matches after normalizing character width and whitespace. Review unmatched or ambiguous candidates and complete them manually. The tool does not modify Jellyfin settings.

Open Dashboard → Plugins → **ARIB Subtitles**:

1. Set a bridge URL reachable from the Jellyfin server.
2. Paste the generated JSON array into the channel mappings field.
3. Enable the live subtitle bridge and save.

`ItemId` is the Jellyfin channel GUID. `ServiceId` is **`id`, the composite service ID** from Mirakurun's `/api/services`, not the broadcast `serviceId` field.

Close the existing player, reopen a channel and select **ARIB 日本語字幕** in the subtitle menu. Unmapped channels keep their existing playback path.

## Recording subtitles

Set a recording directory visible to Jellyfin and enable hourly extraction in the plugin settings. The Jellyfin user needs write access to that directory.

- Processes up to four files per hour by default, newest first.
- Skips files modified within the last three minutes and rechecks their size and modification time after extraction.
- Stores processing state in Jellyfin's data directory.
- Can also run manually from Scheduled Tasks: **録画から ARIB 字幕を抽出**.
- Refreshes Jellyfin's recognition of the extracted sidecar subtitles.

```text
Programme.m2ts
Programme.jpn.arib.default.srt  # Default plain-text subtitles
Programme.jpn.arib.ass          # More styling, color and positioning
```

SRT favors device compatibility; ASS preserves more styling. Text subtitles may not reproduce every DRCS custom glyph. Live bitmap subtitles carry the rendered glyph images.

## Combining with a bilingual audio service

If you already run an audio separation service that preserves the original compressed streams, set `ARIB_SERVICE_OVERRIDES_FILE` to a JSON file such as:

```json
{"700354": "http://127.0.0.1:40773/cnnj.ts"}
```

The replacement source must provide **MPEG-TS retaining ARIB captions**. The bilingual audio service itself is not included in this repository.

## Validation and limitations

- Twenty representative channels were tested: eleven terrestrial primary channels, six major BS channels and three CS channels. fMP4 HLS output with subtitles enabled was produced and decoded; this does not mean every programme carries captions.
- Live subtitles were confirmed on a browser, phone and television. Recording SRT / ASS files were recognized by Jellyfin and could be served as WebVTT.
- Startup handling covers incomplete AAC / PES and duplicate DTS, and begins audio/video output at the first keyframe. Compressed payloads and PTS / DTS of valid output packets were compared with their inputs.
- Browser fMP4 delivery uses a container identifier that enables Jellyfin's AAC ADTS → ASC processing.
- The bridge does not re-encode audio/video. Rendering bitmap subtitles may require Jellyfin video transcoding to burn them in.
- Initial buffering in the test setup was about 12–15 seconds for most HD channels and about 20 seconds for CNNj. CNNj retains its original SD resolution.
- Programmes without broadcast captions have no subtitles. There is no speech recognition.
- Caption-production delays in live broadcasts are not removed.
- DVB conversion gives some subtitle timings only second-level precision. Cues without an end time remain until replacement, clearing or a maximum 255-second timeout.
- The subtitle canvas is adjusted for 1440×1080 non-square pixels. SD, 4:3 and One-Seg positioning has not had sufficient device testing.
- Recording activity is inferred from modification time and file size; there is no exclusive locking with the recording backend.
- ARIB captions already removed from an MP4 cannot be recovered.

## Building from source

Requirements: Linux x86_64, .NET SDK 9, CMake 3.28+, Ninja, GNU Make, a C/C++ compiler, Python 3.12+, `patch`, `pkg-config`, FreeType / fontconfig / zlib development packages, and Japanese fonts.

```bash
./tools/copy-jellyfin-refs.sh jellyfin  # Reference DLLs from Jellyfin 10.11.6
./build.sh
python3 tools/package_release.py
```

Dependency archives are verified with SHA-256. See the [Japanese build guide](docs/BUILD.md) for pinned versions and output files. The minimal subtitle FFmpeg build must not replace the standard `jellyfin-ffmpeg` used for general video transcoding.

## Disabling and removal

Disable the live bridge in plugin settings to restore the existing path for newly opened live streams. Recording extraction can be disabled separately. To uninstall, stop Jellyfin, remove the plugin directory and start Jellyfin again. Generated SRT / ASS files remain in the recording directory.

## License and acknowledgments

This project is **GPL-2.0-or-later**. Thanks to [Jellyfin](https://github.com/jellyfin/jellyfin), [FFmpeg](https://ffmpeg.org/) 6.0.1 (LGPL-2.1-or-later for this build), [libaribcaption](https://github.com/xqq/libaribcaption) 1.1.2 (MIT), FreeType and fontconfig. Japanese fonts and system libraries are not bundled.

See [NOTICE](NOTICE) and [licenses/](licenses/). Release source archives include the external library sources corresponding to the distributed native binaries.
