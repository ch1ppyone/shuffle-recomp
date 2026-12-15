#include "dreamcomp/port.h"

#include "dream/runtime/system.h"
#include <cstdlib>
#include <cstring>

namespace {
// USA title overlay: keep the initialization sequence intact, then select
// the title loader in place of the movie when the launcher requests it.
unsigned debug_frames = 0;
void tick(dream::System& sys, dreamcomp::Settings&) {
    if (debug_frames && --debug_frames == 0) sys.memory.ram()[0xfb597] = 0;
}

void start(dream::System& sys, dreamcomp::Settings&) {
    auto* ram = sys.memory.ram();
    if (std::getenv("SS_SKIP_BOOT")) {
        const std::uint32_t title = 0x8c0942f2;
        std::memcpy(ram + 0xfaf78, &title, sizeof title);
    }
    if (!std::getenv("SS_DEBUG_MENU")) return;
    ram[0xfb597] = 1;
    if (const char* frames = std::getenv("SS_QUICK_FRAMES"))
        debug_frames = static_cast<unsigned>(std::strtoul(frames, nullptr, 10));
    auto select = [&](const char* name, unsigned offset, unsigned limit) {
        if (const char* value = std::getenv(name)) {
            const auto index = std::strtoul(value, nullptr, 10);
            if (index < limit) ram[offset] = static_cast<std::uint8_t>(index);
        }
    };
    select("SS_MG_GENERAL", 0xfb593, 35);
    select("SS_MG_SPECIAL", 0xfb594, 9);
    select("SS_MG_CLEAR", 0xfb595, 7);
    select("SS_EVENT_INDEX", 0xfb598, 17);
}


const dreamcomp::PortInfo kInfo = [] {
    dreamcomp::PortInfo port;
    port.id = "sonicshuffle";
    port.title = "Sonic Shuffle";
    port.on_start = &start;
    port.on_vblank = &tick;
    return port;
}();

dreamcomp::RegisterPort g_register(kInfo);

}  // namespace
