#!/usr/bin/env bash
# Build dist/LottoTracker-<VERSION>-x86_64.AppImage (LOTTO-0015 §4.7).
#
#     tools/build_appimage.sh
#
# PyInstaller runs inside an Ubuntu 22.04 container (packaging/Containerfile,
# LOTTO-0102): the bundle carries that system's Python and libraries, so it
# runs on systems at least as new as that one. Needs podman. The container gets
# no network, and the copy tools/stage_sources.sh makes, never this folder,
# which holds the real SMS dump and archive.
#
# appimagetool and its runtime are not packaged for openSUSE, so they are
# downloaded into build/tools/ and checked against the SHA-256 below BEFORE
# every run, cached or not. A mismatch stops the build. The pins are fixed
# release tags, never "continuous": that tag is rebuilt in place, so its hash
# would not hold. Each hash was checked against the digest GitHub publishes
# for the asset.
set -euo pipefail

cd "$(dirname "$0")/.."

TOOL_VERSION=1.9.1
TOOL_URL="https://github.com/AppImage/appimagetool/releases/download/$TOOL_VERSION/appimagetool-x86_64.AppImage"
TOOL_SHA256=ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0

RUNTIME_VERSION=20251108
RUNTIME_URL="https://github.com/AppImage/type2-runtime/releases/download/$RUNTIME_VERSION/runtime-x86_64"
RUNTIME_SHA256=2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d

VERSION=$(tr -d '[:space:]' < VERSION)
TOOLS=build/tools
APPDIR=build/AppDir
OUT="dist/LottoTracker-$VERSION-x86_64.AppImage"

# Report progress to `quiet-machine queue` (the user, 2026-12-23). Does nothing
# where that tool is absent, such as a CI runner, and never fails the script.
tasks() {  # tasks <total> once, then tasks +1 after each step
    if command -v quiet-machine >/dev/null; then
        quiet-machine tasks "$1" >/dev/null 2>&1 || true
    fi
}

# fetch URL SHA256 DEST: download if missing, then verify whatever is there.
fetch() {
    local url=$1 sha=$2 dest=$3
    if [ ! -f "$dest" ]; then
        curl -fsSL -o "$dest.part" "$url"
        mv "$dest.part" "$dest"
    fi
    if ! echo "$sha  $dest" | sha256sum -c --quiet -; then
        echo "build_appimage: $dest does not match its pinned SHA-256; refusing to run it" >&2
        rm -f "$dest"
        exit 1
    fi
    chmod +x "$dest"
}

tasks 4   # the tools, the build image, PyInstaller, the AppImage
mkdir -p "$TOOLS" dist
fetch "$TOOL_URL" "$TOOL_SHA256" "$TOOLS/appimagetool-$TOOL_VERSION-x86_64.AppImage"
fetch "$RUNTIME_URL" "$RUNTIME_SHA256" "$TOOLS/runtime-$RUNTIME_VERSION-x86_64"
tasks +1

# Rootless podman maps the container's root to the user, so build/ stays theirs.
# label=disable, not :Z: relabelling would strip the files' own SELinux label
# (on this machine, the Samba share's).
# The tag follows packaging/Containerfile's base image: change both together,
# or podman reuses the old image under the old tag.
IMAGE=localhost/lottotracker-build:22.04
podman build -q -t "$IMAGE" -f packaging/Containerfile packaging >/dev/null
tasks +1
STAGE=$(tools/stage_sources.sh appimage)
podman run --rm --network=none --security-opt label=disable \
    -v "$PWD/$STAGE:/src" -w /src "$IMAGE" \
    python3 -m PyInstaller --noconfirm --clean \
    --distpath build/pyinstaller --workpath build/work packaging/LottoTracker.spec
tasks +1

rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/lib"
cp -a "$STAGE/build/pyinstaller/lottotracker" "$APPDIR/usr/lib/lottotracker"
rm -rf "$STAGE"
install -m 755 packaging/AppRun "$APPDIR/AppRun"
cp packaging/lottotracker.desktop "$APPDIR/lottotracker.desktop"
cp icons/tray-running.svg "$APPDIR/lottotracker.svg"
ln -s lottotracker.svg "$APPDIR/.DirIcon"

ARCH=x86_64 "$TOOLS/appimagetool-$TOOL_VERSION-x86_64.AppImage" \
    --runtime-file "$TOOLS/runtime-$RUNTIME_VERSION-x86_64" \
    "$APPDIR" "$OUT"
tasks +1
echo "built $OUT ($(du -h "$OUT" | cut -f1))"
