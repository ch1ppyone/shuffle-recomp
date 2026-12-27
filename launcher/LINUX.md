# Sonic Shuffle Recompiled for Linux x86-64

This is an experimental desktop build. It has been tested with Debian userspace, SDL3 and Mesa software Vulkan under X11. SteamOS and physical Steam Deck performance remain unverified.

## Launch

Extract the entire archive onto a filesystem that supports executable files. Keep the launcher and its adjacent folders together. Start `./SonicShuffleLauncher` from the extracted directory. If you use Steam, add that executable as a non-Steam game and leave the compatibility tool disabled.

The game requires SDL3 (`libSDL3.so.0`), a Vulkan loader and a working Vulkan driver. The launcher includes its own Python and Qt runtime. The test binary was linked with glibc 2.41 and GCC 14. Older distributions may require a local rebuild. Check missing game libraries with `ldd game/sonic-shuffle-recomp`.

Choose your own disc image on **Game**, then select **Prepare image**. The launcher identifies the region from the disc. Use USA MK-51060 V1.000, Europe MK-5106050 V1.000 or Japan HDR-0125 V1.001. Supported formats are CHD, GDI, CUE, CDI and a ZIP containing one GDI and its tracks. Keep track files beside their GDI or CUE. No disc image is included.

## Build a local package

Follow the desktop build instructions in `docs/BUILD.md` in the source tree through setup with a USA disc. Activate the virtual environment and install the launcher requirements before packaging.

```sh
python3 -m pip install -r launcher/requirements.txt
bash scripts/package-launcher-linux.sh
```

This builds the USA client, the launcher and the disc readers in `release/`. For a multi-region package, prepare and build Europe and Japan in separate source copies. CMake puts the matching `sonicshuffle.toml` beside each executable. Run the packaging script in the USA source tree with both paths.

```sh
bash scripts/package-launcher-linux.sh \
  --europe ../Europe/build/game/sonic-shuffle-recomp \
  --japan ../Japan/build/game/sonic-shuffle-recomp
```

Use a fresh output directory for each package with `--output PATH`. For common online play from European or Japanese discs, generate the local compatibility data described in `docs/BUILD.md` before packaging. The optional Dreamcast disc export also needs xdelta3 with LZMA support.

## Handheld settings

In **Video**, choose **Steam Deck · 1280 × 800**. This sets a 16:10 expanded view, fullscreen, 4× anisotropic filtering, edge smoothing and offline frame interpolation. MSAA is disabled. Texture packs remain optional. Interpolation targets 60 FPS without changing the simulation rate. Frame rate depends on hardware. If needed, turn off interpolation first. The game reuses its Vulkan pipeline cache on subsequent runs.

## Controls

Use a standard SDL gamepad layout. LB and RB change tabs. The D-pad and left stick move focus. Left and right adjust sliders and choices. A confirms, B dismisses an open menu or returns to Game, and Start activates the launch button when available. Picking files and entering online room details may need a pointer or keyboard. Run with `--no-pad` if Steam Input already sends keyboard events.

## Test checklist for real hardware

Check a cold launch, a second launch, a four-player board, a minigame, sleep/resume and input after closing the game. Compare frame times with interpolation on and off. Record OS, GPU driver, power limit and display refresh rate with results.
