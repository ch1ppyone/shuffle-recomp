#pragma once

#include <algorithm>
#include <array>
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>

namespace shuffle_online {

// Regional versions move the table but keep the player and VMU layouts.
#if defined(SS_EU_LANGUAGE)
inline constexpr unsigned player_base = 0x8c23cf00u;
#elif defined(SS_NTSC_LANGUAGE)
inline constexpr unsigned player_base = 0x8c21ef40u;
#else
inline constexpr unsigned player_base = 0x8c21d940u;
#endif

// Mirror the retail VMU's seven slots (0x8c0a4264) and status modifiers
// (0x8c0a3fe8). Never expose a different controller's cards to the UI.
template<class Memory>
std::string hand(Memory& mem, unsigned port) {
    if (port >= 4) return {};
    for (unsigned i = 0; i < 4; ++i) {
        const auto base = player_base + i * 512u;
        if (mem.read8(base+3) != port || mem.read8(base+2) != 0 ||
            !mem.read8(base+4) || mem.read8(base+4)>8) continue;
        const auto flags = mem.read32(base+64);
        const auto global = mem.read32(player_base-0x118u);
        std::string result;
        for (unsigned j = 0; j < 7; ++j) {
            unsigned card = mem.read8(base+28+j);
            if (!card) continue;
            if (card>8) return {};
            if (flags & 8) card = 10; // hidden
            else if (flags & 0x80000010u) card = 8;
            else if ((global & 16) && card==1) card = 4;
            result += "0123456789X"[card];
        }
        if (result.size() == mem.read8(base+35)) return result;
    }
    return {};
}

// PUBSPR.PVM contains the ten faces across the first 72 rows of a
// 512x512 twiddled ARGB4444 texture. Send only this strip over the local pipe.
inline std::string faces(const std::vector<std::uint8_t>& pvm) {
    if (pvm.size() < 96+512*512*2 || std::memcmp(pvm.data()+80,"PVRT",4) ||
        pvm[88]!=2 || pvm[89]!=1 || pvm[93]!=2 || pvm[95]!=2) return {};
    std::array<unsigned,512> spread{};
    for (unsigned i=1;i<512;++i) spread[i] = 4*spread[i/2] + (i&1);
    std::string out;
    out.reserve(480*72*4);
    for (unsigned y=0;y<72;++y)
        for (unsigned x=0;x<480;++x) {
            const auto offset = 96+2*(2*spread[x]+spread[y]);
            for (unsigned k : {1u,0u}) {
                const auto b = pvm[offset+k];
                out += "0123456789abcdef"[b>>4];
                out += "0123456789abcdef"[b&15];
            }
        }
    return out;
}

// A checkpoint stays local. A peer can only identify unchanged pages.
// A tentative restoration must match the complete RAM + PC + cycle fingerprint.
class Snapshot {
    static constexpr unsigned size = 16*1024*1024, page = 8192;
    std::vector<std::uint8_t> saved;
public:
    static std::uint64_t digest(const std::uint8_t* ram, unsigned pc, std::uint64_t cycles) {
        std::uint64_t hash = 14695981039346656037ull;
        for (unsigned i=0; i<size; i+=8) {
            std::uint64_t word;
            std::memcpy(&word,ram+i,8);
            hash = (hash ^ word) * 1099511628211ull;
        }
        return (hash ^ pc) * 1099511628211ull ^ cycles;
    }
    void capture(const std::uint8_t* ram) { saved.assign(ram,ram+size); }
    std::string unchanged(const std::uint8_t* ram) const {
        if (saved.empty()) return "-";
        std::string bits;
        for (unsigned i=0;i<size;i+=4*page) {
            unsigned chunk = 0;
            for (unsigned j=0;j<4;++j) {
                unsigned pos = i+j*page;
                if (!std::memcmp(ram+pos,saved.data()+pos,page)) chunk |= 1u<<j;
            }
            bits += "0123456789abcdef"[chunk];
        }
        return bits;
    }
    bool restore(std::uint8_t* ram, const std::string& bits, unsigned pc,
                 std::uint64_t cycles, std::uint64_t expected) const {
        if (saved.empty() || bits.size()!=size/(4*page)) return false;
        std::vector<std::uint8_t> candidate(ram,ram+size);
        for (unsigned i=0;i<bits.size();++i) {
            const auto c = bits[i];
            if (!(c>='0' && c<='9') && !(c>='a' && c<='f')) return false;
            const unsigned flags = c<='9' ? c-'0' : c-'a'+10;
            for (unsigned j=0;j<4;++j) if (flags & (1u<<j)) {
                const auto pos = (i*4+j)*page;
                std::memcpy(candidate.data()+pos,saved.data()+pos,page);
            }
        }
        if (digest(candidate.data(),pc,cycles)!=expected) return false;
        std::memcpy(ram,candidate.data(),size);
        return true;
    }
};
} // namespace shuffle_online
