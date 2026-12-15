#pragma once

#include "dream/render/display_list.h"
#include "dream/render/png.h"
#include <algorithm>
#include <cstdlib>

namespace dream::render::shuffle::logo {
// USA TITLE.BIN. The logo backing, SONIC, TM and the seven animated cards
// are independent meshes. Keep the tunnel, button ribbon and copyright.
constexpr unsigned backing = 0x100aac38, sonic = 0x100b3990, mark = 0xd00b37e4;
constexpr unsigned replacement = backing | (1u << 21);

inline const png::Image* image() {
    static const png::Image cached = [] {
        png::Image result;
        const char* file = std::getenv("SS_TITLE_LOGO");
        if (file && *file && png::read_file(file, result) && result.width * 3 == result.height * 4)
            return result;
        return png::Image{};
    }();
    return cached.pixels.empty() ? nullptr : &cached;
}

inline bool part(const Polygon& p) {
    // Card edges are untextured strips. Their TCW is not a texture ID.
    if (p.pcw == 0x82820022 && p.tsp == 0x949024e4) return true;
    if (!(p.pcw & 8)) return false;
    const auto id = p.tcw;
    return id == backing || id == sonic || id == mark || id == 0xc80b3438 ||
           (id >= 0xc80a9284 && id <= 0xc80aa88c && (id - 0xc80a9284) % 0x3ac == 0);
}

class Title {
    unsigned fade = 0;
public:
    void apply(Frame& frame, bool tunnel) {
        if (!tunnel) { fade = 0; return; }
        Polygon face{};
        bool letters = false, trademark = false, ready = false;
        for (const auto& list : frame.lists) for (const auto& p : list) {
            if (p.tcw == backing && p.count == 4 && p.tsp == 0x949024f5) face = p;
            letters |= p.tcw == sonic && p.count == 4;
            trademark |= p.tcw == mark && p.count == 4;
            ready |= p.tcw == 0x080a6984 && p.count == 26;
        }
        if (!face.count || !letters || !trademark) { fade = 0; return; }
        // The START ribbon enters after the last card turns. Latch it so a
        // blinking prompt cannot restart the transition.
        if ((!ready && !fade) || !image()) return;
        constexpr unsigned duration = 6;
        fade = std::min(fade + 1, duration);
        const unsigned alpha = 255 * fade / duration;
        const auto* v = frame.vertices.data() + face.first;
        const auto origin = v[0], right = v[2], bottom = v[1];
        for (auto& list : frame.lists) {
            if (fade == duration) {
                auto removed = std::erase_if(list, part);
                frame.strips -= std::min(frame.strips, static_cast<unsigned>(removed));
            } else {
                for (auto& p : list) if (part(p)) {
                    for (unsigned i=0; i<p.count; ++i) {
                        auto& color = frame.vertices[p.first+i].base;
                        color = (color & 0xffffffu) | (((color >> 24) * (255-alpha) / 255) << 24);
                    }
                }
            }
        }
        // The original face spans 625.78 by 328.21 units. Fit the PNG in
        // that local coordinate system, including any title rotation/zoom.
        face.first = static_cast<unsigned>(frame.vertices.size());
        face.tcw = replacement;
        constexpr float width = 446.f / 625.78f, height = 334.5f / 328.21f;
        for (unsigned i=0; i<4; ++i) {
            auto out = origin;
            out.u = float(i / 2);
            out.v = float(i % 2);
            float x = .5f + (out.u-.5f)*width;
            float y = .475f + (out.v-.5f)*height;
            out.x += x*(right.x-origin.x) + y*(bottom.x-origin.x);
            out.y += x*(right.y-origin.y) + y*(bottom.y-origin.y);
            out.z = origin.z * 1.04f;
            out.base = (alpha << 24) | 0xffffffu;
            frame.vertices.push_back(out);
        }
        frame.lists[static_cast<unsigned>(ListType::Translucent)].push_back(face);
        ++frame.strips;
    }
};
}
