# Desktop regression checks

Run these commands from the repository root. Use a disposable build directory and a temporary save for game tests. Run the [disc setup](BUILD.md#prepare-the-game) before building the game. The test suite also works without a game disc. The Python launcher tests require PyQt6. The engine's disc tests require pytest in the interpreter selected by CMake.

## Engine and generated game code

```sh
cmake -S . -B build-engine-check -G Ninja \
  -DCMAKE_BUILD_TYPE=Debug -DDREAM_BUILD_TESTS=ON -DDREAM_RENDERER=ON \
  -DDREAM_WERROR=ON -DPython3_EXECUTABLE="$(command -v python3)"
cmake --build build-engine-check
ctest --test-dir build-engine-check --output-on-failure --no-tests=error
cmake -S . -B build-port-check -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DDREAM_RENDERER=ON -DDREAM_BUILD_TESTS=OFF -DDREAM_WERROR=ON
cmake --build build-port-check --target sonicshuffle_boot
```

Check for eight executed test groups with the renderer enabled, including port.setup and port.incremental. A missing pytest installation can produce a skipped group alongside a successful CTest exit status. Check the final link output separately for duplicate libraries. On macOS with CMake 3.29 or newer the game target uses CMP0156 to deduplicate archives using the linker's capabilities.

Changes to function defaults belong in `FunctionSpec`. In particular a discovered function has an empty hook until a named hook is assigned. Keep the dimensions passed to the Vulkan presenter independent of its stored image dimensions. The external image path uses the caller's width and height.

## USA disc routes

After disc setup, run the base game with temporary saves. The first command checks all 49
mini-games and 17 story events. The second runs selected routes.

```sh
python3 scripts/check_routes.py build-port-check/game/sonic-shuffle-recomp "/path/to/Sonic Shuffle.chd" --jobs 2
python3 scripts/check_routes.py build-port-check/game/sonic-shuffle-recomp "/path/to/Sonic Shuffle.chd" MG033 CMG31 EVP00
```

Each route gets 5,650 guest frames, including startup. The check confirms the expected
module in memory at the frame limit, a successful exit, zero traps and zero unresolved
SH-4 transfers. Use the USA game profile and its matching disc. Coverage ends at the
frame limit even if the mini-game continues beyond it. Tests of complete matches, other
regions, saves and optional packs are separate.

## Launcher

```sh
QT_QPA_PLATFORM=offscreen python3 -B -m unittest -v \
  launcher/test_*.py scripts/test_check_source.py scripts/test_release_archive.py
```

Build CDIrip before the tests. The room tests bind a local loopback port. The optional two-client game test additionally needs a compatible native binary, disc, display and screenshot directory. Check the skip list in the output.

| Check | Expected behaviour |
|---|---|
| Damaged settings or manifest | A JSON array, scalar or truncated document leaves the launcher usable. A bad slot or volume does not erase unrelated valid settings |
| Interrupted write | The previous settings remain readable. An incomplete first import of a VMU slot is removed so the player can retry |
| Cached CDI | A valid prepared image can launch while the converter is unavailable |
| Rebuild | A failed conversion or manifest write leaves the previous tracks available. A successful replacement retires the prior cache for the same image |
| Unrelated directory | A manifest pointing outside the generated cache layout cannot request removal of that folder |

The slot and conversion tests create temporary, synthetic files. Never run a failure injection against player saves. An online room test with simulated clients checks protocol behaviour only. The optional native match compares frames from two running games.
