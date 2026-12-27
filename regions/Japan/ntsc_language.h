#pragma once
#include <cstdlib>

namespace ntsc_language {
inline bool installed() {
    static const bool enabled = std::getenv("SS_NTSC_MENU") && !std::getenv("SS_ONLINE_PLAYERS");
    return enabled;
}

inline bool selected() {
    return std::getenv("SS_RU_DATA") || std::getenv("SS_JP_RU");
}

// Each NTSC translation has its own boot text, font and overlays. Unwind
// the same way as StopRun so the VMU is flushed before the launcher reloads.
struct Reload {
    int status;
};
inline void select(bool russian) {
    if (installed() && selected() != russian)
        throw Reload{russian ? 79 : 78};
}
}
