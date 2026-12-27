#!/usr/bin/env bash
# Build the Android JNI bridge for the host, then exercise it without an emulator.
set -euo pipefail
if [ "$#" -ne 3 ]; then
    echo "Usage: $0 USA-image Europe-image Japan-image" >&2
    exit 2
fi
root="$(cd "$(dirname "$0")/../.." && pwd)"
source "$root/android/scripts/android_env.sh"
case "$(uname -s)" in
    Darwin) platform=darwin; suffix=dylib ;;
    Linux)  platform=linux;  suffix=so ;;
    *) echo "Use a macOS or Linux host." >&2; exit 1 ;;
esac
out="$(mktemp -d)"
trap 'rm -rf "$out"' EXIT
host="$root/.dreamcomp/android-deps/host"
engine="$root/dreamcomp/engine"
chdr="$host/dreamcomp/engine/third_party/libchdr"
sdk="$ANDROID_SDK/platforms/android-35/android.jar"
src="$root/android/app/src/main/java/dev/ch1ppy/sonicshuffle"
"$ANDROID_CMAKE" -S "$root" -B "$host" -G Ninja -DCMAKE_BUILD_TYPE=Release \
    -DDREAM_RENDERER=OFF -DDREAMCOMP_FRONTEND=OFF -DDREAM_BUILD_TESTS=OFF -DDREAM_WERROR=OFF
"$ANDROID_CMAKE" --build "$host" --target chdr --parallel "$JOBS"
"${CXX:-c++}" -std=c++20 -shared -fPIC -I"$JAVA_HOME/include" -I"$JAVA_HOME/include/$platform" \
    -I"$engine/runtime/include" -I"$engine/third_party/libchdr/include" \
    "$root/android/native/disc_reader.cpp" "$engine"/runtime/src/gdrom/{disc,mod_disc}.cpp \
    -L"$chdr" -Wl,-rpath,"$chdr" -lchdr -o "$out/libshuffle_disc.$suffix"
"$JAVA_HOME/bin/javac" -cp "$sdk" -d "$out" "$src"/{DiscReader,DiscImport,DiscCompatibility,SaveSlots,ModFiles}.java \
    "$root/android/tests/DiscSmoke.java"
"$JAVA_HOME/bin/java" -Xmx64m -Djava.library.path="$out" -cp "$out:$sdk" \
    dev.ch1ppy.sonicshuffle.DiscSmoke "$out" "$root/launcher/assets/Compatibility" "$@"
