#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BUILD="$ROOT/build-linux"
if ! python3 -c 'import PyInstaller, PyQt6' 2>/dev/null; then
  python3 -m pip install -r "$ROOT/launcher/requirements.txt"
fi
if [[ ! -s "$ROOT/launcher/icons/icon-512.png" ]]; then
  python3 -m pip install Pillow
  python3 "$ROOT/scripts/make-icons.py"
fi
cmake -S "$ROOT" -B "$BUILD" -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DDREAM_RENDERER=ON -DDREAMCOMP_FRONTEND=OFF -DDREAM_BUILD_TESTS=OFF -DDREAM_WERROR=ON
if ! ninja -C "$BUILD" -t query dream_render_vk >/dev/null 2>&1; then
  echo 'Vulkan renderer missing. Install SDL3 development files, Vulkan headers and glslc.' >&2
  exit 1
fi
cmake --build "$BUILD" --target sonicshuffle_boot chdr --parallel "${JOBS:-3}"
if [[ -z "${CDIRIP:-}" ]]; then
  bash "$ROOT/scripts/build-cdirip.sh"
fi
python3 "$ROOT/launcher/package.py" --game "$BUILD/game/sonic-shuffle-recomp" \
  --cdirip "${CDIRIP:-$ROOT/.deps/cdirip/cdirip}" \
  --libchdr "$BUILD/dreamcomp/engine/third_party/libchdr/libchdr.so.0" "$@"
