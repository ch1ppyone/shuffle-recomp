#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <string>
#include <vector>

namespace shuffle_online {

// Only one human may see their VMU hand on a shared display.
template<class Memory>
unsigned solo_port(Memory& mem, unsigned base) {
    unsigned port = 4;
    for (unsigned i = 0; i < 4; ++i) {
        const auto player = base + i * 512u;
        const auto cpu = mem.read8(player+2);
        if (cpu > 1 || !mem.read8(player+4) || mem.read8(player+4) > 8) return 4;
        if (cpu) continue;
        if (port != 4 || mem.read8(player+3) >= 4) return 4;
        port = mem.read8(player+3);
    }
    return port;
}

// The retail no-VMU fallback exposes the current hand on the TV. Replace
// only picker sprites, before interpolation. The committed card is enlarged
// to 38x56 during its flight. The discard pile stays public.
template<class Frame>
bool private_picker(Frame& frame, unsigned character, const std::string& local) {
    float row = -1000;
    float origin = -1000;
    for (auto& list : frame.lists) for (const auto& p : list) {
        if (p.tcw != 0x10069600 || p.count != 4) continue;
        const auto* v = frame.vertices.data() + p.first;
        // The entire card table slides horizontally. Use the portrait as
        // the origin, including when the current player moves to the top.
        if (character >= 1 && character <= 8 && std::abs(v->z-.125016f)<.000003f &&
            std::abs(v[3].x-v->x-56)<1 && std::abs(v[3].y-v->y-56)<1 &&
            std::abs(v->u*512 - float(std::min(character-1,6u)*72))<1 &&
            std::abs(v->v*512 - (character==8 ? 184 : 112))<1) {
            row = (v->y+v[3].y)*.5f;
            origin = v->x+84;
        }
    }
    auto set_cell = [](auto* v, unsigned cell) {
        const float mid = (v->u+v[3].u)*.5f;
        for (int i=0;i<4;++i)
            v[i].u = (float(48*cell) + (v[i].u>mid ? 47.65f : .35f))/512.f;
    };
    unsigned slots[7]{}, present = 0;
    for (auto& list : frame.lists) for (const auto& p : list) {
        if (p.tcw != 0x10069600 || p.count != 4) continue;
        auto* v = frame.vertices.data() + p.first;
        // The next card is raised to the flight depth during slide-out.
        const bool raised = std::abs(v->z-.125047f)<.000003f;
        if (raised && std::abs(v[3].x-v->x-38)<1 && std::abs(v[3].y-v->y-56)<1) continue;
        if ((!raised && std::abs(v->z-.12503126f)>.000003f) || std::abs(v->v)>.002f ||
            std::abs(v[3].v-.1404f)>.002f || std::abs(v[3].u-v->u-.093f)>.003f) continue;
        set_cell(v,9);
        const float col = ((v->x+v[3].x)*.5f-origin)/40;
        if (std::abs((v->y+v[3].y)*.5f-row)<16 && col>-.1f && col<6.1f &&
            std::abs(col-std::round(col))<.1f) {
            const unsigned slot = unsigned(col+.5f);
            slots[slot] = p.first;
            present |= 1u<<slot;
        }
    }
    // A card can leave a gap before the table closes. Walk occupied
    // columns, not draw order. Fall back to the fan during transitions.
    unsigned seen = 0;
    for (unsigned bits=present;bits;bits&=bits-1) ++seen;
    if (!seen || seen!=local.size()) return false;
    unsigned index = 0;
    for (unsigned i=0;i<7;++i) if (present & (1u<<i)) {
        const char card = local[index++];
        if (card>='1' && card<='8')
            set_cell(frame.vertices.data()+slots[i],unsigned(card-'1'));
    }
    return true;
}

// A small premultiplied RGBA overlay, independent of the emulated framebuffer.
class HandHud {
    using Pixel = std::uint32_t;
    std::vector<Pixel> strip;
    int unit = 0;
    bool held = false, hidden = false;
    std::string uploaded;

    static Pixel over(Pixel src, Pixel dst) {
        const unsigned a = 255 - (src >> 24);
        Pixel out = src;
        for (int shift : {0,8,16,24})
            out += ((((dst >> shift) & 255) * a + 127) / 255) << shift;
        return out;
    }

public:
    static constexpr int width = 720, height = 216;
    std::string cards;
    bool board = false, cpu = false;

    void toggle(bool down) {
        if (down && !held) hidden = !hidden;
        held = down;
    }
    bool visible() const {
        return board && !cpu && !hidden && unit && !cards.empty() && cards.size() <= 7 &&
               cards.find_first_not_of("12345678X") == std::string::npos;
    }
    bool dirty() const { return cards != uploaded; }
    void mark_uploaded() { uploaded = cards; }

    bool atlas(const std::vector<Pixel>& pixels, unsigned side) {
        if (!side || side%512 || side>16384 || pixels.size()!=size_t(side)*side) return false;
        unit = 48*(side/512);
        strip.clear();
        for (int y=0; y<unit*3/2; ++y)
            strip.insert(strip.end(),pixels.begin()+y*side,pixels.begin()+y*side+10*unit);
        uploaded.clear();
        return true;
    }
    void disc(const std::string& hex) {
        if (hex.size()!=480*72*4) return;
        auto nibble = [](char c) -> Pixel { return (c<='9' ? c-'0' : c-'a'+10)*17; };
        unit = 48;
        strip.resize(480*72);
        for (size_t i=0;i<strip.size();++i) {
            const char* p = hex.data()+4*i;
            strip[i] = nibble(p[1]) | nibble(p[2])<<8 | nibble(p[3])<<16 | nibble(p[0])<<24;
        }
        uploaded.clear();
    }

    std::vector<Pixel> render() const {
        std::vector<Pixel> out(width*height);
        if (!visible()) return out;
        for (int i=0;i<int(cards.size());++i) {
            const float d = float(i) - float(cards.size()-1)*.5f;
            const float cx = width*.5f + d*92, cy = 92 + d*d*3;
            const float c = std::cos(.056f*d), s = std::sin(.056f*d);
            const int face = cards[i]=='X' ? 9 : cards[i]-'1';
            for (int y=0;y<height;++y) for (int x=int(cx)-72;x<int(cx)+72;++x) {
                const float u = (float(x)-cx)*c + (float(y)-cy)*s + 51;
                const float v = (float(y)-cy)*c - (float(x)-cx)*s + 76.5f;
                if (u<0 || u>=102 || v<0 || v>=153) continue;
                const int tx = face*unit + std::min(unit-1,int(u*float(unit)/102));
                const int ty = std::min(unit*3/2-1,int(v*float(unit)/102));
                const Pixel p = strip[ty*10*unit+tx], a = p>>24;
                Pixel src = a<<24;
                for (int shift : {0,8,16})
                    src |= ((((p>>shift)&255)*a+127)/255)<<shift;
                auto& dst = out[y*width+x];
                dst = over(src,dst);
            }
        }
        return out;
    }
};
}
