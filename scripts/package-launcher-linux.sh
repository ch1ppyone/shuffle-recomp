#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
python3 -m pip install -r "$ROOT/launcher/requirements.txt"
if [[ ! -s "$ROOT/launcher/icons/icon-512.png" ]]; then
  python3 -m pip install Pillow
  python3 "$ROOT/scripts/make-icons.py"
fi
cmake -S "$ROOT" -B "$ROOT/build-linux" -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DDREAM_RENDERER=ON -DDREAMCOMP_FRONTEND=OFF -DDREAM_BUILD_TESTS=OFF -DDREAM_WERROR=OFF
if ! grep -q '^DREAM_GLSLC:FILEPATH=/.*' "$ROOT/build-linux/CMakeCache.txt" || ! ninja -C "$ROOT/build-linux" -t targets all | grep 'dream_render_vk:' >/dev/null; then
  echo 'Vulkan renderer missing. Install SDL3 development files, Vulkan headers and glslc.' >&2
  exit 1
fi
cmake --build "$ROOT/build-linux" --target sonicshuffle_boot --parallel "${JOBS:-4}"
"$ROOT/scripts/build-cdirip.sh"
python3 "$ROOT/launcher/package.py" --game "$ROOT/build-linux/game/sonic-shuffle-recomp" \
  --cdirip "${CDIRIP:-$ROOT/.deps/cdirip/cdirip}"
