#!/usr/bin/env bash
# Build dist/LottoTracker-<VERSION>.apk (LOTTO-0106 §4.8).
#
#     tools/build_apk.sh
#
# Gradle runs inside packaging/Containerfile.android, which pins the JDK, the
# Android SDK and Gradle. Needs podman.
#
# The container has network access, so it is handed a copy of the files the
# build needs and never this folder, which holds the real SMS dump and archive.
#
# The signing key lives OUTSIDE the repository: LOTTO_KEYSTORE_DIR (default
# ~/.config/LottoTracker-signing) holds release.jks and the file `password`.
# Every update must be signed with the key that signed the first install, so
# keep a second copy of that folder off this machine.
set -euo pipefail

cd "$(dirname "$0")/.."

KEYDIR=${LOTTO_KEYSTORE_DIR:-$HOME/.config/LottoTracker-signing}
if [ ! -f "$KEYDIR/release.jks" ] || [ ! -f "$KEYDIR/password" ]; then
    echo "build_apk: no signing key in $KEYDIR (needs release.jks and password)" >&2
    exit 1
fi

VERSION=$(tr -d '[:space:]' < VERSION)
OUT="dist/LottoTracker-$VERSION.apk"
mkdir -p dist build/android-gradle

# Report progress to `quiet-machine queue` (the user, 2026-12-23). Does nothing
# where that tool is absent, such as a CI runner, and never fails the script.
tasks() {  # tasks <total> once, then tasks +1 after each step
    if command -v quiet-machine >/dev/null; then
        quiet-machine tasks "$1" >/dev/null 2>&1 || true
    fi
}
tasks 2   # the build image, Gradle

# The copy: android/ as git sees it (no Gradle output), VERSION, and the Python
# that android/python-sources.txt lists. Made afresh, so nothing removed from
# the list lingers.
STAGE=build/android-src
rm -rf "$STAGE"
mkdir -p "$STAGE"
git ls-files -z --cached --others --exclude-standard android |
    xargs -0 cp --parents -t "$STAGE"
cp VERSION "$STAGE/"
while IFS= read -r pattern; do
    case $pattern in '' | '#'*) continue ;; esac
    # Unquoted on purpose: a line may be a glob.
    # shellcheck disable=SC2086
    cp --parents -t "$STAGE" $pattern
done < android/python-sources.txt

# Rootless podman maps the container's root to the user, so build/ stays
# theirs. label=disable for the reason tools/build_appimage.sh gives.
# Gradle's downloads persist in build/android-gradle between runs.
IMAGE=localhost/lottotracker-android:36
podman build -q -t "$IMAGE" -f packaging/Containerfile.android packaging >/dev/null
tasks +1
LOTTO_KEYSTORE_PASSWORD=$(cat "$KEYDIR/password")
export LOTTO_KEYSTORE_PASSWORD
podman run --rm --security-opt label=disable \
    -v "$PWD/$STAGE:/src" -v "$PWD/build/android-gradle:/gradle" \
    -v "$KEYDIR:/key:ro" -w /src/android \
    -e GRADLE_USER_HOME=/gradle \
    -e LOTTO_KEYSTORE=/key/release.jks -e LOTTO_KEYSTORE_PASSWORD \
    "$IMAGE" gradle --no-daemon -q assembleRelease
tasks +1

cp "$STAGE/android/app/build/outputs/apk/release/app-release.apk" "$OUT"
rm -rf "$STAGE"
echo "built $OUT ($(du -h "$OUT" | cut -f1))"
