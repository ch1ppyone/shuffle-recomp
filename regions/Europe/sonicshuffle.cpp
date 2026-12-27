#include "dreamcomp/port.h"
#include "dream/runtime/system.h"
#include "eu_labels.h"
#include "eu_ru.h"
#include "dream/runtime/memory.h"

#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <vector>

namespace {
// The USA menu shortcuts patch addresses in the American release only.
const dreamcomp::PortInfo kInfo = [] {
    dreamcomp::PortInfo port;
    port.id = "sonicshuffle";
    port.title = "Sonic Shuffle";
    port.on_vblank = [](dream::System& sys, dreamcomp::Settings&) {
        if (eu_ru::installed()) eu_ru::sync_labels(sys.memory.ram(), eu_ru::selected(), true);
    };
    return port;
}();
dreamcomp::RegisterPort g_register(kInfo);
}

namespace eu_ru {
namespace {
struct Language {
    std::vector<std::uint8_t> messages;
    std::filesystem::path preference;
    std::atomic<bool> active{false};

    Language() {
        const auto* file = std::getenv("SS_EU_MESSAGES");
        const auto* marker = std::getenv("SS_EU_LANGUAGE");
        if (!file || !marker || !*file || !*marker) return;
        std::ifstream input(file, std::ios::binary | std::ios::ate);
        const auto size = input.tellg();
        if (size <= 0 || size > 0x20000) return;
        std::vector<std::uint8_t> bytes(static_cast<std::size_t>(size));
        if (!input.seekg(0).read(reinterpret_cast<char*>(bytes.data()), size)) return;
        // The game walks 1435 length-prefixed records without checking their bounds.
        std::size_t pos = 0;
        for (unsigned i = 0; i < 1435; ++i) {
            if (bytes.size() - pos < 8) return;
            std::uint32_t len = 0;
            for (unsigned j = 0; j < 4; ++j) len |= std::uint32_t(bytes[pos + j]) << (8 * j);
            if (len < 8 || len % 4 || len > bytes.size() - pos || bytes[pos + len - 1]) return;
            pos += len;
        }
        if (pos != bytes.size()) return;
        preference = marker;
        messages = std::move(bytes);
        active = std::ifstream(preference).get() == '1';
        std::fprintf(stderr, "Europe: Russian language available, selected=%d\n", int(active.load()));
    }
};
Language& language() {
    static Language value;
    return value;
}
}

bool installed() { return !language().messages.empty(); }
bool selected() { return language().active.load(std::memory_order_relaxed); }

void select(bool russian) {
    auto& l = language();
    if (!installed() || l.active.exchange(russian) == russian) return;
    std::ofstream out(l.preference);
    out << (russian ? '1' : '0') << '\n';
    if (!out.flush()) std::fprintf(stderr, "Europe: could not save language preference\n");
    std::fprintf(stderr, "Europe: Russian selected=%d\n", int(russian));
}

void load_messages(dream::Memory& memory, std::uint32_t buffer) {
    if (!selected() || buffer != 0x8c1a9894u) return;
    // Keep retail language 1 for the four-way minigame tables.
    memory.write32(0x8c1a5818u, 1);
    const auto& text = language().messages;
    for (std::uint32_t i = 0; i < text.size(); ++i) memory.write8(buffer + i, text[i]);
    std::fprintf(stderr, "Europe: loaded 1435 Russian messages\n");
}
}
