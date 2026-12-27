#include "dreamcomp/port.h"
#include "dream/runtime/system.h"
#include "jp_ru.h"
#include <cstdio>
#include <cstring>

namespace {
// A language change restarts the port. Install text once after the boot image is in RAM.
void install_text(dream::System& sys, dreamcomp::Settings&) {
    static bool installed = false;
    if (installed) return;
    auto* ram = sys.memory.ram();
    if (!ram || std::memcmp(ram + 0xf1314, "$@6%s$@7", 8) != 0) return;
    static constexpr struct { unsigned offset, size; const char* text; } entries[] = {
#include "jp_boot.inc"
    };
    for (const auto& entry : entries)
        std::memcpy(ram + entry.offset, entry.text, entry.size);
    installed = true;
    std::fprintf(stderr, "Japan: loaded %zu Russian boot strings\n", std::size(entries));
}

const dreamcomp::PortInfo kInfo = [] {
    dreamcomp::PortInfo port;
    port.id = "sonicshuffle";
    port.title = "Sonic Shuffle";
    if (jp_ru::active) port.on_vblank = install_text;
    return port;
}();
dreamcomp::RegisterPort g_register(kInfo);
}
