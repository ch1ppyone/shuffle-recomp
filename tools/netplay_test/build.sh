#!/bin/bash
# Build a separate Mac diagnostic executable with the existing local link recipe.
set -eu
cd "$(dirname "$0")/../../build-macos"
qa=${1:?Absolute output directory required}
recipe=${2:?Path to qt-link.sh required}
mkdir -p "$qa"
engine=../dreamcomp/engine
python3 - "$qa" "$recipe" <<'PY'
import re, shlex, sys
from pathlib import Path
out = Path(sys.argv[1]).resolve()
source = Path('../dreamcomp/engine/runtime/boot/boot_main.cpp').read_text()
# Keep event pumping but prevent SDL from overwriting the two network pads.
begin = source.index('                // Scripted presses win')
end = source.index('                live->pacing.pads_read();', begin)
source = source[:begin] + source[end:]
# Showing a hidden window clears fast_boot even for --unthrottled.
# The adaptive driver already schedules each tick.
pace = 'if (live->fast_boot) {'
assert source.count(pace) == 1
source = source.replace(pace, 'if (live->fast_boot || std::getenv("SS_TEST_CLOCK")) {')
# Hold the 64 scripted RGB snapshots until process exit so disk stalls
# cannot be counted as delayed controller samples.
marker = '        FILE* f = std::fopen(name.c_str(), "wb");'
pos = source.index(marker,source.index('    void screenshot_to('))
source = source[:pos] + r"""
        if (std::getenv("SS_TEST_DEFER_SHOTS")) {
            struct Shot {
                std::string path;
                unsigned width, height;
                std::vector<unsigned char> data;
            };
            struct Batch {
                std::vector<Shot> shots;
                ~Batch() {
                    for (const auto& shot : shots) {
                        if (auto* fp = std::fopen(shot.path.c_str(), "wb")) {
                            std::fprintf(fp, "P6\n%u %u\n255\n", shot.width, shot.height);
                            std::fwrite(shot.data.data(), 1, shot.data.size(), fp);
                            std::fclose(fp);
                        }
                    }
                }
            };
            static Batch batch;
            const auto* src = from_renderer ? offscreen.pixels() : pixels.data();
            const auto n = static_cast<std::size_t>(shown.width) * shown.height;
            auto& shot = batch.shots.emplace_back(Shot{name, unsigned(shown.width),
                                                        unsigned(shown.height), {}});
            shot.data.resize(3*n);
            for (std::size_t i = 0; i < n; ++i) {
                shot.data[3*i] = src[i];
                shot.data[3*i+1] = src[i] >> 8;
                shot.data[3*i+2] = src[i] >> 16;
            }
            return;
        }
""" + source[pos:]
where = '        if (fullscreen)'
at = source.index(where,source.index('if (!window.create(title.c_str()'))
source = source[:at] + r"""
        if (auto slot = std::getenv("BOT_SLOT")) {
            int count = 0;
            SDL_Window** windows = SDL_GetWindows(&count);
            SDL_Rect area{};
            if (count && SDL_GetDisplayUsableBounds(SDL_GetPrimaryDisplay(), &area)) {
                auto w = windows[0];
                int width = std::min(800, area.w / 2 - 12);
                int height = width * 9 / 16;
                SDL_SetWindowTitle(w, *slot == '1' ? "Sonic Shuffle | Bot 1" : "Sonic Shuffle | Bot 2");
                SDL_SetWindowSize(w, width, height);
                SDL_SetWindowPosition(w, area.x + area.w/2 + (*slot == '1' ? -width-4 : 4),
                                      area.y + (area.h-height)/2);
            }
            SDL_free(windows);
        }
""" + source[at:]
point = '        maple.vblank();'
assert source.count(point) == 1
hook = r'''
        sync_ports(2);
        unsigned frame = sys.spg.frames();
        auto digest = crc32(0, sys.memory.ram(), dream::mem::DcMemory::kRamSize);
        std::fprintf(stderr, "NETFRAME %u %08lx %08x %llu\n", frame,
                     (unsigned long)digest, sys.ctx.pc, (unsigned long long)sys.ctx.cycles);
        std::fflush(stderr);
        unsigned received, a, b;
        if (std::scanf("%u%u%u", &received, &a, &b) != 3 ||
            received != frame || a > 65535 || b > 65535) std::exit(42);
        port_pads[0]->state.buttons = static_cast<std::uint16_t>(~a);
        port_pads[1]->state.buttons = static_cast<std::uint16_t>(~b);
'''
(out/'boot.cpp').write_text('#include <SDL3/SDL.h>\n#include <zlib.h>\n' + source.replace(point, hook + point))
link = Path(sys.argv[2]).read_text()
for old, new in [('video-boot.o','probe.o'),('game-video','probe')]:
    link, n = re.subn(r'\S*/'+re.escape(old)+r'(?=\s|$)', shlex.quote(str(out/new)), link)
    assert n == 1
(out/'link.sh').write_text(link.rstrip().removesuffix('&& :')+' -lz\n')
PY
c++ -std=gnu++20 -O3 -DNDEBUG -DDREAM_DEV_INTERPRETER=1 -DDREAM_WITH_AUDIO -DDREAM_WITH_RENDERER -DDREAMCOMP_PORT_ID='"sonicshuffle"' -DDREAMCOMP_PORT_TITLE='"Sonic Shuffle"' -I"$engine"/{runtime,translator,render,audio}/include -I"$engine/../include" -I"$engine/third_party/libchdr/include" -I/opt/homebrew/include -I"$engine/runtime/boot" -ffp-contract=off -frounding-math -c "$qa/boot.cpp" -o "$qa/probe.o"
bash "$qa/link.sh"
