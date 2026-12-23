#!/usr/bin/env bash
# Copy what a build container may see into build/<kind>-src, and print that path.
#
#     tools/stage_sources.sh android|appimage
#
# tools/build_apk.sh and tools/build_appimage.sh mount the copy, never this
# folder, which holds the real SMS dump and the scraped archive. Only files git
# tracks are copied: an untracked one may be private, so a new source file needs
# a git add first, and the run stops when it finds one the build would need.
set -euo pipefail

cd "$(dirname "$0")/.."

KIND=${1:-}
STAGE=build/$KIND-src

need_tracked() {  # need_tracked <path>...
    if ! git ls-files --error-unmatch -- "$@" >/dev/null; then
        echo "stage_sources: git does not track every file listed; git add it first" >&2
        exit 1
    fi
}

# Made afresh, so nothing removed from a list lingers.
fresh_stage() {
    rm -rf "$STAGE"
    mkdir -p "$STAGE"
}

copy_tracked() {  # copy_tracked <git path pattern>...
    git ls-files -z -- "$@" | xargs -0 cp --parents -t "$STAGE" --
}

case $KIND in
android)
    # android/, VERSION, and the Python that python-sources.txt lists. The
    # second test reads a last line that has no newline.
    sources=(VERSION)
    while IFS= read -r source || [ -n "$source" ]; do
        case $source in '' | '#'*) continue ;; esac
        sources+=("$source")
    done < android/python-sources.txt
    need_tracked "${sources[@]}"
    fresh_stage
    copy_tracked android
    cp --parents -t "$STAGE" -- "${sources[@]}"
    ;;
appimage)
    # Every module at the root, and what packaging/LottoTracker.spec bundles.
    # PyInstaller only warns about a module it cannot find, so an untracked one
    # would leave the app broken: refuse it here.
    untracked=$(git ls-files --others --exclude-standard -- ':(glob)*.py')
    if [ -n "$untracked" ]; then
        printf 'stage_sources: git does not track: %s\n' "$untracked" >&2
        exit 1
    fi
    fresh_stage
    copy_tracked ':(glob)*.py' icons fonts packaging
    ;;
*)
    echo "usage: tools/stage_sources.sh android|appimage" >&2
    exit 2
    ;;
esac
echo "$STAGE"
