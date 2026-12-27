#pragma once
#define SS_RU_RUNTIME 1
#include <cstdint>
#include <cstdlib>

namespace shuffle_ru {
// The retail disc uses the very same byte ranges for Shift-JIS. The custom
// encoding must stay out of ordinary online rooms. Modded peers agree on
// the translation as part of the room signature before starting the game.
inline const char* const root = []() -> const char* {
    const auto* path=std::getenv("SS_RU_DATA");
    if (!path || !*path) return nullptr;
#ifdef SS_HAS_ROOM_POLICY
    return shuffle_room::vanilla() ? nullptr : path;
#else
    return std::getenv("SS_ONLINE_PLAYERS") ? nullptr : path;
#endif
}();

inline unsigned glyph(unsigned code){
    if(code>=0x80 && code<=0xa0)return 256+425+code-0x80;
    if(code>=0xc2 && code<=0xdf)return 256+458+code-0xc2;
    if(code>=0xfd && code<=0xff)return 256+488+code-0xfd;
    return 0;
}

// Width of the compact bitmap in KANJ plus its margins. The caller adds
// one pixel after the quad. Leave the guest's choice for all other glyphs.
inline unsigned width(unsigned code,unsigned original){
    constexpr std::uint8_t advance[]={
        13,12,12,10,13,12,12,18,11,13,13,12,13,15,13,14,13,12,13,12,13,14,
        14,14,12,16,18,16,16,12,13,18,13,10,10,10,8,12,10,10,14,9,10,10,
        9,12,12,10,10,10,10,9,10,11,16,11,10,10,14,15,12,13,9,9,14,11
    };
    unsigned i=code-(256+425);
    return i<sizeof(advance) ? advance[i]-1u : original;
}
}
