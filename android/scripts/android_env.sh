#!/usr/bin/env bash
# Shared Android environment. Source it; do not execute it.
# shellcheck shell=bash

ANDROID_SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/Library/Android/sdk}}"
ANDROID_NDK="${ANDROID_NDK_HOME:-$ANDROID_SDK/ndk/28.2.13676358}"
if [ -x "$ANDROID_SDK/cmake/3.31.6/bin/cmake" ]; then
    ANDROID_CMAKE="$ANDROID_SDK/cmake/3.31.6/bin/cmake"
    export PATH="$ANDROID_SDK/cmake/3.31.6/bin:$PATH"
else
    ANDROID_CMAKE="${CMAKE:-cmake}"
fi
export ANDROID_ADB="$ANDROID_SDK/platform-tools/adb"

# Point Gradle at the same CMake as SDL. Automatic discovery also parses
# unrelated SDK packages whose metadata can be newer than the Gradle plugin.
android_sdk_properties() {
    printf 'sdk.dir=%s\n' "$ANDROID_SDK"
    if [ "$ANDROID_CMAKE" = "$ANDROID_SDK/cmake/3.31.6/bin/cmake" ]; then
        printf 'cmake.dir=%s\n' "${ANDROID_CMAKE%/bin/cmake}"
    fi
}

# The NDK cannot run the translator. Keep its host build in sync with this source tree.
android_build_translator() {
    local repo="$1" host="$1/.dreamcomp/android-deps/host"
    "$ANDROID_CMAKE" -S "$repo" -B "$host" -G Ninja \
        -DCMAKE_BUILD_TYPE=Release \
        -DDREAM_RENDERER=OFF -DDREAMCOMP_FRONTEND=OFF -DDREAM_BUILD_TESTS=OFF -DDREAM_WERROR=OFF
    "$ANDROID_CMAKE" --build "$host" --target dream-translate --parallel "$JOBS"
    export DREAM_TRANSLATE_TOOL="$host/dreamcomp/engine/translator/dream-translate"
}

if [ -z "${JAVA_HOME:-}" ] && [ -x /opt/homebrew/opt/openjdk@17/bin/java ]; then
    JAVA_HOME=/opt/homebrew/opt/openjdk@17
fi

export JOBS="${JOBS:-${CMAKE_BUILD_PARALLEL_LEVEL:-3}}"
export ANDROID_HOME="$ANDROID_SDK"
export ANDROID_SDK_ROOT="$ANDROID_SDK"
export ANDROID_NDK_HOME="$ANDROID_NDK"
export JAVA_HOME
