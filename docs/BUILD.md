# Build Sonic Shuffle Recompiled

For the relay alone use the [server guide](../launcher/ONLINE.md#run-a-server). No game files or GPU are needed on the server.

## Prepare the game

Use Python 3.11 or 3.12, Git, CMake 3.24+, Ninja, a C++20 compiler, SDL3 development files, Vulkan headers, the loader and glslc. On macOS install Xcode command line tools and MoltenVK. On Windows use the Visual Studio x64 developer prompt and the Vulkan SDK. For CHD extraction install libchdr, put chdman on PATH or build the bundled library as shown below.

```sh
git clone https://github.com/ch1ppyone/shuffle-recomp.git
cd shuffle-recomp
# For a CHD when no system decoder is installed (macOS).
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DDREAM_RENDERER=ON -DDREAM_WERROR=ON
cmake --build build --target chdr
export DCDISC_LIBCHDR="$PWD/build/dreamcomp/engine/third_party/libchdr/libchdr.dylib"
python3 dreamcomp/tools/dc.py setup . --disc "/path/to/Sonic Shuffle.chd"
```

For Linux change the library suffix to `.so`. On Windows set `DCDISC_LIBCHDR` to the built `chdr.dll`. Skip the library steps for GDI or CUE.

The default profile is USA MK-51060 V1.000. For Europe or Japan, select a profile before configuring CMake as explained below. Keep the track files beside a GDI or CUE. Setup verifies the boot SHA-1 against the game configuration and extracts the boot program and required SUBPROG files. Keep all extracted files local and rerun CMake after setup.

These instructions build the base port, launcher and standalone relay. The optional 3.0 runtime and its content packs use separate inputs and build tools. A base checkout alone cannot reproduce a full modded release.

## Check native SH-4 coverage

The game runs ahead-of-time compiled SH-4 code. Every configuration stops at an unknown call, resume address or interrupt handler. The log includes the guest address and the calling site. Run with `DREAM_TRACE_UNTRANSLATED=1` to identify the active overlay. Check for `untranslated call targets: 0` and `traps: 0` and confirm that the intended scene actually ran.

A fresh build of the game and any native extensions is required after this change. The runtime layout has changed. Do not mix older NativeVS objects with new runtime headers. Audio still uses the Dreamcast AICA hardware model, including its ARM7 and DSP.

On Windows, check that the boot and Vulkan rendering units resolve `dream/render/vk/renderer.h` from the same source tree. An older include directory ahead of the current one can change the size of `Renderer` even in a clean build. Test both offline and online clients with `--window` through the title screen. A headless replay skips the affected vertex buffers.

The USA profile translates all 87 disc subprograms. A successful run only covers the paths taken with that disc, inputs and set of mods.

## Regional clients

Use one fresh checkout per region. In the European copy run `python3 scripts/prepare-region.py Europe` before the first CMake command. In the Japanese copy run `python3 scripts/prepare-region.py Japan`. The selection changes the local game profile. Keep the default USA profile in the main packaging checkout. The supported revisions are [listed in the README](../README.md#supported-discs).

Run setup with the matching disc in each tree. Use the extracted GDI with its tracks for a Japanese ZIP. Reconfigure after setup, then build each client. The regional port leaves out the USA debug shortcuts because their memory addresses differ. Ninja stages the matching `sonicshuffle.toml` in the game output directory for the packager.

To generate private data for common online play from local dumps, install `bsdiff4==1.4.4` in the build environment and run these in the USA checkout with libchdr configured.

```sh
python3 scripts/build-compatibility.py /path/USA.chd /path/Europe.chd
python3 scripts/build-compatibility.py /path/USA.chd /path/Japan.gdi
```

The generator checks the completed files against the hashes in the launcher before replacing anything under `launcher/assets/Compatibility`. Keep those files local. They are unnecessary for a stock, offline regional client. These steps do not build NativeVS, the optional language resources, licensed movies or mod packs.

### Optional language hooks

When maintaining a local translation build, pass `-DSS_LANGUAGE_TABLES=/path/to/private-headers` to CMake for the Europe and Japan copies. The European build needs `eu_labels.h` and the Japanese build needs `jp_boot.inc`. These generated tables and the runtime translation files stay outside Git. The hooks instrument just the boot unit and the TITLE overlay after translation. The stock client needs neither header. The USA expansion and its language menu use the separate NativeVS build.

## Desktop

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r launcher/requirements.txt
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DDREAM_RENDERER=ON -DDREAM_WERROR=ON -DDREAM_BUILD_TESTS=OFF
cmake --build build --target sonicshuffle_boot --parallel 4
bash scripts/build-cdirip.sh
python launcher/launcher.py
```

On Windows use python instead of python3, activate with `.venv\Scripts\activate.bat` and run `scripts\build-cdirip.bat`. Set SDL3_DIR to the directory holding SDL3Config.cmake if needed. Keep SDL3.dll next to the game executable. If the build lacks a Vulkan window, check for glslc and SDL3 at configure time. Reduce the parallel job count on memory-constrained machines.

| Target | Packaging from the repository root |
| --- | --- |
| macOS arm64 | Use `bash scripts/package-launcher-macos.sh` with uv installed. For a repeat build, pass a fresh output directory to `scripts/package-macos-app.sh`. |
| Windows x64 | Run `scripts\package-launcher-windows.bat`. The portable release uses embedded CPython and the starter in `scripts/portable-windows.cpp`. |
| Linux x86-64 | Run `bash scripts/package-launcher-linux.sh` in the virtual environment. See [runtime dependencies](../launcher/LINUX.md). |

For macOS, run `bash scripts/build-macos.sh` in the prepared regional copies first. Set `SS_EUROPE_SOURCE` and `SS_JAPAN_SOURCE` to those source roots when packaging from the USA copy. Windows and Linux accept `--europe` and `--japan` with the respective game executable paths.

## Dreamcast translation

The desktop launcher's **Extras → Dreamcast → Export Russian CDI** action accepts a supported USA, European or Japanese disc in CHD, GDI or raw track 3 BIN format. It needs xdelta3 with LZMA support on `PATH` or in the packaged `tools` directory. Reading CHD also requires libchdr or chdman.

For a full desktop build, extract the three `.xdelta` files from the [Alpha 4.3.2 bundle](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Sonic-Shuffle-RU-Alpha4.3.2-All-Regions.zip) into `tools` next to the packaged `game` directory. Keep their filenames intact. On macOS use `Sonic Shuffle Recompiled.app/Contents/Resources/tools`. Include the tools, shared libraries and licenses before signing. Keep the patches and all disc images outside the source tree.

When no known patch is present, the launcher prompts for an individual `.xdelta`. If any patch is bundled, the launcher expects the matching file in `tools` for the detected region. An incomplete bundle fails for the missing regions. See [the English guide](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Sonic-Shuffle-3.0-Guide-EN.pdf) or [the Russian guide](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Sonic-Shuffle-3.0-Guide-RU.pdf) for manual commands.

The launcher identifies the source by the size and SHA-256 of raw track 3 (1,185,760,800 bytes, 2,352 bytes per sector). It verifies the selected patch and checks the 409,440,951-byte CDI before saving it. The CDI preserves the source region in its boot header. Every region uses the translated US game and US voice tracks.

| Region | Alpha 4.3.2 file | SHA-256 |
| --- | --- | --- |
| USA | Raw track 3 | `4f1f29cd8a3a1de848ae2beb87a1083e7cdb689dfd6ce962b45790c5895bde45` |
| USA | [Translation patch](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Sonic-Shuffle-USA-RU-alpha4.3.2-track3.xdelta) | `f49992bdf62e59f8842d1372123ab32dde697aa6b90f695a418cc91100fdcff6` |
| USA | Exported CDI | `8f7ec9710f028d71c1d40fe970166ed2acea0bdf4406b6a7b13e89a3509650b5` |
| Europe | Raw track 3 | `2b46fdf41e607fcc9c9ecdf1265796a10f5038066dcb37dee95bb14661543b6e` |
| Europe | [Translation patch](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Sonic-Shuffle-Europe-RU-alpha4.3.2-track3.xdelta) | `f69b4f297f3e06769aa2be6c2576773948dd18723e22700362e9818d4ec25fb6` |
| Europe | Exported CDI | `fe05fd6ae48bfa770a837158dbc398231a3375bd6aa4d11361aeed6873178168` |
| Japan | Raw track 3 | `51b3f697982aa1003c5e352de10f77b6af79113b6c7889d85d0caeee08da80cf` |
| Japan | [Translation patch](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Sonic-Shuffle-Japan-RU-alpha4.3.2-track3.xdelta) | `6a45b1f9bc520e1fee2ff3f54e0a1efd80f5171f914913f8bf3d6ddadb8a8df2` |
| Japan | Exported CDI | `fe95c2509027b7d26912c3bfa32c1da6f41564c9bf581a6704c666e3a9868ae7` |

## Android arm64

Install JDK 17, Android SDK Platform 35, NDK 28.2.13676358 and SDK CMake 3.31.6. Set ANDROID_HOME and JAVA_HOME. From the prepared source tree run `bash android/scripts/build_android.sh`. The script builds SDL3 and the host compiler before Gradle. Install with `adb install -r android/app/build/outputs/apk/debug/app-debug.apk`. Select your disc on the device.

Use `bash android/scripts/build_android.sh release` for an unsigned release build. Set `SS_EUROPE_SOURCE` and `SS_JAPAN_SOURCE` to the corresponding prepared source roots to include those regions. See [Android packaging and tests](../android/README.md) for private runtime inputs and device checks.

## Checks

```sh
python -m pip install pytest pycdlib
python scripts/check_source.py
cmake -S . -B build -DDREAM_BUILD_TESTS=ON -DPython3_EXECUTABLE="$(command -v python)"
cmake --build build --parallel 4
ctest --test-dir build --output-on-failure --no-tests=error
QT_QPA_PLATFORM=offscreen python -B -m unittest scripts/test_check_source.py scripts/test_release_archive.py launcher/test_*.py
docker compose -f server/compose.yaml build
```

Native match tests require a compatible image and a display. See [developer checks](../launcher/ONLINE.md#developer-checks).

To stage the server sources, run `python scripts/bundle-server.py build/server`. See [regression checks](REGRESSION.md) for additional tests.
