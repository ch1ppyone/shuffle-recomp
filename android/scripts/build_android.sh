#!/usr/bin/env bash
# Build the arm64 APK from a prepared USA checkout. See android/README.md for other regions.
set -euo pipefail

ANDROID_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REPO="$(cd "$ANDROID_ROOT/.." && pwd)"
source "$ANDROID_ROOT/scripts/android_env.sh"
case "${1:-debug}" in
    debug)   variant=Debug;   output=debug/app-debug.apk ;;
    release) variant=Release; output=release/app-release-unsigned.apk ;;
    *) echo "Usage: $0 [debug|release] [Gradle options]" >&2; exit 2 ;;
esac
if [ "$#" -gt 0 ]; then shift; fi

check_source() {
    local src="$1" region="$2"
    if [ ! -f "$src/game/extracted/fs/1ST_READ.BIN" ] ||
       ! grep -Fxq "region = \"$region\"" "$src/game/sonicshuffle.toml"; then
        echo "Expected a prepared $region tree at $src. Check android/README.md." >&2
        exit 1
    fi
}
check_source "$REPO" USA
[ -z "${SS_EUROPE_SOURCE:-}" ] || check_source "$SS_EUROPE_SOURCE" Europe
[ -z "${SS_JAPAN_SOURCE:-}" ] || check_source "$SS_JAPAN_SOURCE" Japan

"$ANDROID_ROOT/scripts/build_sdl3_android.sh"
android_build_translator "$REPO"
export SDL3_ANDROID_ROOT="$REPO/.dreamcomp/android-deps/sdl3"
android_sdk_properties > "$ANDROID_ROOT/local.properties"

# Build each additional client with its own generated code and the same host translator as USA.
build_region() {
    local src="$1" build="$REPO/.dreamcomp/android-deps/$2"
    "$ANDROID_CMAKE" -S "$src" -B "$build" -G Ninja \
        -DCMAKE_TOOLCHAIN_FILE="$ANDROID_NDK/build/cmake/android.toolchain.cmake" \
        -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-26 -DANDROID_STL=c++_static \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_LIBRARY_OUTPUT_DIRECTORY="$build/lib" \
        -DDREAM_RENDERER=ON -DDREAMCOMP_FRONTEND=OFF -DDREAM_BUILD_TESTS=OFF -DDREAM_WERROR=OFF \
        -DSS_LANGUAGE_TABLES="${SS_LANGUAGE_TABLES:-}" \
        -DDREAM_GAME_OPT_FLAG=-O1 -DCMAKE_CXX_FLAGS_RELEASE="-O2 -g0 -DNDEBUG" \
        -DSDL3_DIR="$SDL3_ANDROID_ROOT/lib/cmake/SDL3" -DDREAM_TRANSLATE_TOOL="$DREAM_TRANSLATE_TOOL"
    "$ANDROID_CMAKE" --build "$build" --target sonicshuffle_boot --parallel "$JOBS"
    cp "$src/game/sonicshuffle.toml" "$build/sonicshuffle.toml"
}
[ -z "${SS_EUROPE_SOURCE:-}" ] || build_region "$SS_EUROPE_SOURCE" Europe
[ -z "${SS_JAPAN_SOURCE:-}" ] || build_region "$SS_JAPAN_SOURCE" Japan

cd "$ANDROID_ROOT"
./gradlew ":app:assemble$variant" --max-workers="$JOBS" --console=plain "$@"
APK="$ANDROID_ROOT/app/build/outputs/apk/$output"
[ -f "$APK" ] || { echo "Gradle finished without $APK" >&2; exit 1; }
echo "APK: $APK"
