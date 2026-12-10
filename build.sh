#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
ARIB_PROJECT_ROOT="$PWD"
python3 tools/fetch-deps.py
cmake -S deps/libaribcaption -B build/aribcaption -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DCMAKE_INSTALL_PREFIX="$ARIB_PROJECT_ROOT/install/aribcaption" -DCMAKE_INSTALL_LIBDIR=lib -DARIBCC_SHARED_LIBRARY=OFF -DARIBCC_BUILD_TESTS=OFF -DARIBCC_USE_EMBEDDED_FREETYPE=OFF -DARIBCC_NO_EXCEPTIONS=ON -DARIBCC_NO_RTTI=ON
cmake --build build/aribcaption --parallel 2
cmake --install build/aribcaption
mkdir -p build/ffmpeg bin
cd build/ffmpeg
PKG_CONFIG_PATH="$ARIB_PROJECT_ROOT/install/aribcaption/lib/pkgconfig" "$ARIB_PROJECT_ROOT/deps/ffmpeg/configure" --prefix="$ARIB_PROJECT_ROOT/install" --disable-everything --disable-autodetect --disable-doc --disable-debug --enable-ffmpeg --disable-ffplay --disable-ffprobe --disable-avdevice --disable-postproc --disable-x86asm --enable-pic --enable-static --disable-shared --enable-network --enable-libaribcaption --enable-decoder=libaribcaption,dvbsub,mpeg2video,h264,hevc,aac,aac_latm,mp2,mp3,ac3,eac3 --enable-encoder=dvbsub,ass,srt,webvtt --enable-demuxer=mpegts --enable-muxer=mpegts,ass,srt,webvtt --enable-parser=mpegvideo,h264,hevc,aac,aac_latm,mpegaudio,ac3 --enable-bsf=extract_extradata,h264_mp4toannexb,hevc_mp4toannexb --enable-protocol=http,tcp,udp,file,pipe --pkg-config=pkg-config --pkg-config-flags=--static --extra-libs=-lstdc++
make -j2
make install
cd "$ARIB_PROJECT_ROOT"
PKG_CONFIG_PATH="$ARIB_PROJECT_ROOT/install/aribcaption/lib/pkgconfig" g++ -std=c++17 -O2 native/remux.cpp native/AribTranscoder.cpp -Iinstall/include -Linstall/lib -lavformat -lavcodec -lavutil $(PKG_CONFIG_PATH="$ARIB_PROJECT_ROOT/install/aribcaption/lib/pkgconfig" pkg-config --cflags --libs --static libaribcaption) -lz -lpthread -o bin/arib-remux
dotnet build plugin/Arib.csproj -c Release --nologo
