# Build Sonic Shuffle Recompiled

For the relay alone use the [server guide](../launcher/ONLINE.md#run-a-server). No game files or GPU are needed on the server.

## Prepare the game

Use Python 3.11 or 3.12, Git, CMake 3.24+, Ninja, a C++20 compiler, SDL3 development files, Vulkan headers, the loader and glslc. On macOS install Xcode command line tools and MoltenVK. On Windows use the Visual Studio x64 developer prompt and the Vulkan SDK. For CHD extraction install libchdr or put chdman on PATH.

```sh
git clone https://github.com/ch1ppyone/shuffle-recomp.git
cd shuffle-recomp
python3 dreamcomp/tools/dc.py setup . --disc "/path/to/Sonic Shuffle.chd"
```

Use a USA MK-51060 V1.000 dump. Keep the track files beside a GDI or CUE. Setup verifies the boot SHA-1 against the game configuration and extracts the boot program and required SUBPROG files. Keep these build inputs local.

## Desktop

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r launcher/requirements.txt
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DDREAM_RENDERER=ON -DDREAM_WERROR=OFF -DDREAM_BUILD_TESTS=OFF
cmake --build build --target sonicshuffle_boot --parallel 4
bash scripts/build-cdirip.sh
python launcher/launcher.py
```

On Windows use python instead of python3, activate with `.venv\Scripts\activate.bat` and run `scripts\build-cdirip.bat`. Set SDL3_DIR to the directory holding SDL3Config.cmake if needed. Keep SDL3.dll next to the game executable. If the build lacks a Vulkan window, check for glslc and SDL3 at configure time. Reduce the parallel job count on memory-constrained machines.

| Target | Packaging from the repository root |
| --- | --- |
| macOS arm64 | Run `bash scripts/build-macos.sh`, then `PYTHON=$(which python3.11) bash scripts/package-macos-app.sh` with uv installed. |
| Windows x64 | Run `scripts\package-launcher-windows.bat`. The portable release uses embedded CPython and the starter in `scripts/portable-windows.cpp`. |
| Linux x86-64 | Run `bash scripts/package-launcher-linux.sh` in the virtual environment. See [runtime dependencies](../launcher/LINUX.md). |

## Android arm64

Install JDK 17, Android SDK Platform 35, NDK 28.2.13676358 and SDK CMake 3.31.6. Set ANDROID_HOME and JAVA_HOME. From the prepared source tree run `bash android/scripts/build_android.sh`. The script builds SDL3 and the host compiler before Gradle. Install with `adb install -r android/app/build/outputs/apk/debug/app-debug.apk`. Select your disc on the device.

## Checks

```sh
QT_QPA_PLATFORM=offscreen python -m unittest launcher.test_cdi launcher.test_profiles launcher.test_handheld launcher.test_online
docker compose -f server/compose.yaml build
```

Native match tests require a compatible image and a display. See [developer checks](../launcher/ONLINE.md#developer-checks).
