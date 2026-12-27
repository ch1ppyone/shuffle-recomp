#!/usr/bin/env bash
# Build a self-contained macOS .app and a DMG for Sonic Shuffle Recompiled.
#
# The native game is linked against Homebrew's SDL3, Vulkan loader and MoltenVK.
# This script copies those libraries into the app, rewrites the game's install
# names to @executable_path, and bundles a MoltenVK ICD JSON so the result does
# not depend on /opt/homebrew on the player's Mac.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP_NAME="Sonic Shuffle Recompiled"
BUNDLE_ID="com.chippyone.sonicshuffle"
VERSION="3.0.0"
OUT="${1:-$ROOT/dist-macos}"
GAME="$ROOT/build-macos/game/sonic-shuffle-recomp"
CDIRIP="${CDIRIP:-$ROOT/.deps/cdirip/cdirip}"
ICON="$ROOT/launcher/icons/SonicShuffleLauncher.icns"
VENV="${VENV:-$ROOT/.venv-macos}"
PYTHON="${PYTHON:-$(command -v python3)}"
CHDR="$ROOT/build-macos/dreamcomp/engine/third_party/libchdr/libchdr.dylib"

for path in "$GAME" "$CHDR" "$CDIRIP" "$ICON" "$PYTHON" "$ROOT/recomplauncher.json"; do
    if [[ ! -e "$path" ]]; then
        echo "missing required file: $path" >&2
        exit 1
    fi
done

if [[ -z "$OUT" || -e "$OUT" || -L "$OUT" ]]; then
    echo "Choose a new, unused output directory: $OUT" >&2
    exit 1
fi
if [[ ! -x "$VENV/bin/python" ]]; then
    uv venv --python "$PYTHON" "$VENV"
fi
if ! "$VENV/bin/python" -c 'import PyQt6.QtWidgets, PyInstaller' 2>/dev/null; then
    uv pip install --python "$VENV/bin/python" -r "$ROOT/launcher/requirements.txt"
fi
mkdir -p "$OUT"

# Homebrew installs Qt plugins outside the PyQt6 package. Resolve the active Qt installation.
PLUGINS="$("$VENV/bin/python" -c 'from PyQt6.QtCore import QLibraryInfo; print(QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath))')"
qt_args=()
for plugin in platforms/libqcocoa platforms/libqoffscreen styles/libqmacstyle \
              tls/libqsecuretransportbackend imageformats/libqjpeg imageformats/libqico imageformats/libqsvg; do
    file="$PLUGINS/$plugin.dylib"
    if [[ -f "$file" ]]; then
        qt_args+=(--add-binary "$(realpath "$file"):PyQt6/Qt6/plugins/${plugin%/*}")
    fi
done

"$VENV/bin/python" -m PyInstaller \
    --noconfirm --clean --windowed --onedir \
    --name "$APP_NAME" \
    --icon "$ICON" \
    --osx-bundle-identifier "$BUNDLE_ID" \
    --paths "$ROOT/dreamcomp/engine/tools/dcdisc" --hidden-import dcdisc.chd --hidden-import dcdisc.gdi \
    --hidden-import dcdisc.cue --hidden-import dcdisc.iso9660 --hidden-import pkgutil \
    --hidden-import dcdisc.image --hidden-import dcdisc.ipbin --hidden-import dcdisc.scramble \
    "${qt_args[@]}" \
    --distpath "$OUT" \
    --workpath "$OUT/.pyinstaller" \
    --specpath "$OUT/.pyinstaller" \
    "$ROOT/launcher/launcher.py"

APP="$OUT/$APP_NAME.app"
RES="$APP/Contents/Resources"
GAME_DIR="$RES/game"
TOOLS="$RES/tools"
if [[ ! -d "$APP" ]]; then
    echo "PyInstaller did not create $APP" >&2
    exit 1
fi
for plugin in platforms/libqcocoa platforms/libqoffscreen tls/libqsecuretransportbackend; do
    if [[ ! -f "$APP/Contents/Frameworks/PyQt6/Qt6/plugins/$plugin.dylib" ]]; then
        echo "Missing Qt plugin in app: $plugin" >&2
        exit 1
    fi
done
mkdir -p "$GAME_DIR" "$TOOLS" "$RES/launcher/assets" "$RES/docs/images"
rsync -a --exclude="temporary-server.*" --exclude=".DS_Store" "$ROOT/launcher/assets/" "$RES/launcher/assets/"
cp "$ROOT/docs/images/logo.png" "$RES/docs/images/logo.png"

cp -f "$GAME" "$GAME_DIR/sonic-shuffle-recomp"
cp -f "$ROOT/game/sonicshuffle.toml" "$GAME_DIR/sonicshuffle.toml"
cp -f "$CDIRIP" "$TOOLS/cdirip"
cp -Lf "$CHDR" "$TOOLS/libchdr.dylib"
chmod u+w "$TOOLS/libchdr.dylib"
install_name_tool -id @loader_path/libchdr.dylib "$TOOLS/libchdr.dylib"
chmod +x "$GAME_DIR/sonic-shuffle-recomp" "$TOOLS/cdirip"

# Runtime libraries, placed beside the game. @executable_path is Contents/Resources/game.
cp -Lf /opt/homebrew/opt/sdl3/lib/libSDL3.0.dylib "$GAME_DIR/libSDL3.0.dylib"
cp -Lf /opt/homebrew/opt/vulkan-loader/lib/libvulkan.1.dylib "$GAME_DIR/libvulkan.1.dylib"
cp -Lf /opt/homebrew/opt/molten-vk/lib/libMoltenVK.dylib "$GAME_DIR/libMoltenVK.dylib"
chmod u+w "$GAME_DIR"/*.dylib "$GAME_DIR/sonic-shuffle-recomp"

install_name_tool \
    -change /opt/homebrew/opt/sdl3/lib/libSDL3.0.dylib \
    @executable_path/libSDL3.0.dylib \
    "$GAME_DIR/sonic-shuffle-recomp"
install_name_tool \
    -change /opt/homebrew/opt/vulkan-loader/lib/libvulkan.1.dylib \
    @executable_path/libvulkan.1.dylib \
    "$GAME_DIR/sonic-shuffle-recomp"
install_name_tool -id @executable_path/libSDL3.0.dylib "$GAME_DIR/libSDL3.0.dylib"
install_name_tool -id @executable_path/libvulkan.1.dylib "$GAME_DIR/libvulkan.1.dylib"
install_name_tool -id @executable_path/libMoltenVK.dylib "$GAME_DIR/libMoltenVK.dylib"

cat > "$GAME_DIR/MoltenVK_icd.json" <<'JSON'
{
    "file_format_version": "1.0.0",
    "ICD": {
        "library_path": "libMoltenVK.dylib",
        "api_version": "1.4.0",
        "is_portability_driver": true
    }
}
JSON

# Finder metadata and version strings.
"$VENV/bin/python" - "$APP" "$APP_NAME" "$BUNDLE_ID" "$VERSION" <<'PY'
import plistlib
import sys
from pathlib import Path

app = Path(sys.argv[1])
name = sys.argv[2]
bundle_id = sys.argv[3]
version = sys.argv[4]
plist = app / "Contents/Info.plist"
with plist.open("rb") as stream:
    info = plistlib.load(stream)
info.update(
    {
        "CFBundleDisplayName": name,
        "CFBundleName": name,
        "CFBundleIdentifier": bundle_id,
        "CFBundleShortVersionString": version,
        "CFBundleVersion": version,
        "LSMinimumSystemVersion": "13.0",
        "NSHighResolutionCapable": True,
        "LSApplicationCategoryType": "public.app-category.games",
    }
)
with plist.open("wb") as stream:
    plistlib.dump(info, stream)
PY

mkdir -p "$RES/licenses"
for file in LICENSE THIRD_PARTY_NOTICES.md; do
    if [[ -f "$ROOT/$file" ]]; then
        cp -f "$ROOT/$file" "$RES/licenses/$file"
    fi
done
cp -R "$ROOT/third_party/cdirip" "$RES/licenses/cdirip"
cp "$ROOT/dreamcomp/engine/third_party/libchdr/LICENSE.txt" "$RES/licenses/libchdr.txt"

chmod -R u+w "$APP"
xattr -cr "$APP" 2>/dev/null || true
# Sign nested code explicitly. Without this, dyld on current macOS kills the
# game when it is launched from inside the sealed app bundle.
for file in \
    "$GAME_DIR/sonic-shuffle-recomp" \
    "$GAME_DIR/libSDL3.0.dylib" \
    "$GAME_DIR/libvulkan.1.dylib" \
    "$GAME_DIR/libMoltenVK.dylib" \
    "$TOOLS/libchdr.dylib" "$TOOLS/cdirip"; do
    codesign --force --sign - "$file"
done
bundle_region() {
    local region="$1" source="$2" target="$GAME_DIR/$1" binary="$GAME_DIR/$1/sonic-shuffle-recomp"
    [[ -n "$source" ]] || return 0
    grep -Fxq "region = \"$region\"" "$source/game/sonicshuffle.toml" || {
        echo "Expected a $region source tree at $source" >&2
        exit 1
    }
    mkdir -p "$target"
    cp "$source/game/sonicshuffle.toml" "$target/"
    cp "$source/build-macos/game/sonic-shuffle-recomp" "$binary"
    chmod u+w "$binary"
    install_name_tool \
        -change /opt/homebrew/opt/sdl3/lib/libSDL3.0.dylib @executable_path/../libSDL3.0.dylib \
        -change /opt/homebrew/opt/vulkan-loader/lib/libvulkan.1.dylib @executable_path/../libvulkan.1.dylib "$binary"
    codesign --force --sign - "$binary"
}
bundle_region Europe "${SS_EUROPE_SOURCE:-}"
bundle_region Japan "${SS_JAPAN_SOURCE:-}"
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"

# A simple drag-to-Applications DMG.
STAGE="$OUT/dmg"
DMG="$OUT/$APP_NAME.dmg"
mkdir -p "$STAGE"
cp "$ROOT/recomplauncher.json" "$OUT/"
cp "$OUT/recomplauncher.json" "$STAGE/"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
cat > "$STAGE/README.txt" <<'EOF'
Sonic Shuffle Recompiled 3.0 — macOS arm64

1. Drag "Sonic Shuffle Recompiled.app" to Applications.
2. Start the app.
3. Select your legally obtained CHD, GDI, CUE, CDI or GDI ZIP image (USA, Europe or Japan).
4. Press Prepare image, then Launch Game.

The app does not include a disc image. It writes logs to:
  ~/Library/Application Support/SonicShuffle/logs

This build is ad-hoc signed but not notarized. On first launch, macOS may ask
you to right-click the app and choose Open. A public release should be signed
with an Apple Developer ID and notarized.
EOF
hdiutil create -volname "$APP_NAME" -srcfolder "$STAGE" -ov -format UDZO "$DMG" >/dev/null
hdiutil verify "$DMG" >/dev/null
echo "App: $APP"
echo "DMG: $DMG"
