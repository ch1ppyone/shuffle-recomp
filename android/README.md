# Android arm64

The launcher and game run in landscape. Rotate the device 180° to switch sides.

Use JDK 17, Android SDK Platform 35, NDK 28.2.13676358, SDK CMake 3.31.6 and the desktop build prerequisites in [BUILD.md](../docs/BUILD.md), including glslc. Set `ANDROID_HOME` and `JAVA_HOME`. Run the following commands from the USA checkout after extracting your own disc with `dc.py setup`.

```sh
bash android/scripts/build_android.sh
bash android/scripts/build_android.sh release
```

The first command produces `android/app/build/outputs/apk/debug/app-debug.apk` for local installation. The second produces `android/app/build/outputs/apk/release/app-release-unsigned.apk`. Always sign a release separately. Append Gradle options after the variant, for example `release --offline :app:lintRelease` once dependencies are cached. `JOBS` limits parallel compilation and defaults to three.

## Performance on handhelds

For the lightest offline settings, choose **Render scale 1×**, **Texture filtering 1×** and **MSAA Off**. Turn off **Edge smoothing** and **Smooth 60 FPS**, then launch the game again. This enables Fast mode automatically. The game can reuse an unchanged picture while continuing to poll input. At 1× the Android surface now uses up to 480 lines on physical devices. Touch buttons and the visible play area keep their size.

## Add European and Japanese clients

Use two more fresh copies of the same source revision. In the first copy run `python3 scripts/prepare-region.py Europe` before `dc.py setup` with Europe V1.000. Repeat with `Japan` and Japan V1.001 in the other copy. Keep the original USA checkout on USA V1.000. From that checkout run

```sh
SS_EUROPE_SOURCE=/path/to/europe SS_JAPAN_SOURCE=/path/to/japan \
  bash android/scripts/build_android.sh release
```

Each optional source path activates one client. Each client uses its own game configuration, extracted data and generated code. The build shares the host translator and Android SDL3. Use a fresh checkout when switching source paths. The APK includes configuration files and native clients. Android reads the boot executable and overlays from the disc selected on the device. It identifies the region from the executable.

Local play needs no compatibility data. Online play with Europe or Japan uses the corresponding privately generated `launcher/assets/Compatibility/Europe.sscompat` or `Japan.sscompat` in the USA checkout. The launcher disables Online Versus for an imported region without its file.

## Test the importer

On macOS or Linux, exercise the Android JNI reader, disc identification and language preferences using your own three discs.

```sh
bash android/scripts/test_discs.sh /path/usa.chd /path/europe.chd /path/japan.gdi
```

For each compatibility file present the test also rebuilds the temporary disc view, verifies its checksum and rejects a corrupted cache. Allow at least 1.1 GB of temporary space. The original tracks are opened read-only.

## Optional private mod build

A public checkout builds the base game independently. The expansion client and translated language assets are separate private build inputs. If maintaining that profile, set `SS_ANDROID_MODS` to an absolute directory outside the source tree. It must contain the matching `libstation.so`, `START.BIN`, `NativeVS/sonicshuffle.toml`, `Language/USA.sslang`, `Language/USA-ru.sslang` and `Language/Textures-HD/*.png`.

For additional regions, set `SS_LANGUAGE_TABLES` to an absolute directory containing `eu_labels.h` for Europe and `jp_boot.inc` for Japan. CMake enables the native menu hooks and instruments the translated boot and title code only when this directory is supplied. Leave it unset for the base game.

```sh
SS_ANDROID_MODS=/path/to/private-mods SS_LANGUAGE_TABLES=/path/to/private-headers \
  SS_EUROPE_SOURCE=/path/to/europe SS_JAPAN_SOURCE=/path/to/japan \
  bash android/scripts/build_android.sh release
```

Each additional region also needs its compatibility file and the following resources.

| Region | Extra inputs under `SS_ANDROID_MODS` |
| --- | --- |
| Europe | `Language/Europe.sslang`, `Europe/Language/MESRUS.BIN`, `Europe/Language/Textures/*.png`, `Europe/Language/Textures-HD/*.png` |
| Japan | `Language/Japan.sslang`, `Language/Japan-ru.sslang` |

The public checkout does not include generated language tables or translated assets. Modded rooms additionally verify the exact expansion client and mounted files. Preserve that check. Never commit extracted disc files, language or compatibility deltas, binaries, signing credentials or local SDK paths.
