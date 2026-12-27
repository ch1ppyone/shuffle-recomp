#pragma once
#include "dream/render/display_list.h"
#include "dream/render/png.h"
#include <cmath>
#include <cstdlib>

namespace dream::render::shuffle {
// Synthetic key, isolated from the guest's mutable 256 x 256 glyph texture.
constexpr unsigned kanj = 0x04060300, dialog = kanj | (1u << 21);

inline bool original_text() {
    return std::getenv("SS_ORIGINAL") ||
           (std::getenv("SS_EN_FONT") && !std::getenv("SS_DIALOG_FONT"));
}

inline const png::Image* dialog_atlas() {
    static const png::Image image = [] {
        png::Image result;
        const char* file = std::getenv(original_text() ? "SS_EN_FONT" : "SS_DIALOG_FONT");
        if (!file) file = std::getenv("SS_SAVE_FONT");
        if (file && png::read_file(file,result)
            && result.width == 2048 && result.height == 2048) return result;
        return png::Image{};
    }();
    return image.pixels.empty() ? nullptr : &image;
}

// The original 24px cells have no gutter. MSAA can shade a covered sample
// with UVs evaluated at a pixel centre outside the quad. Trim half a texel
// from the geometry AND UVs so the letter keeps its scale and position.
inline void inset_glyph(auto* v) {
    const float cx=(v[0].x+v[3].x)*.5f, cy=(v[0].y+v[3].y)*.5f;
    const float cu=(v[0].u+v[3].u)*.5f, cv=(v[0].v+v[3].v)*.5f;
    for (int i=0;i<4;++i) {
        v[i].x += (cx-v[i].x)/24;
        v[i].y += (cy-v[i].y)/24;
        v[i].u += (cu-v[i].u)/24;
        v[i].v += (cv-v[i].v)/24;
    }
}

// Resolve the live 10 x 10 cache before frame interpolation.
inline void dialog_text(Frame& frame, const std::uint8_t* ram) {
    const bool english = original_text();
    const bool hd = std::getenv(english ? "SS_EN_FONT" : "SS_DIALOG_FONT") && dialog_atlas();
    for (auto& list : frame.lists) for (auto& p : list) {
        // English MOJI is a separate 8x8 sprite sheet. Map all four corners
        // independently so the two passes use the same inset and shadow placement.
        if (hd && english && p.tcw == 0x10064600 && p.count==4 && (p.tsp&63)==0x2d) {
            auto* v=frame.vertices.data()+p.first;
            float u=v->u*8, t=v->v*8;
            if (!(u>=0 && u<7.5f && t>=0 && t<7.5f && std::abs(u-std::round(u))<.02f &&
                  std::abs(t-std::round(t))<.02f && std::abs((v[3].u-v->u)*8-1)<.07f &&
                  std::abs((v[3].v-v->v)*8-1)<.07f)) continue;
            const int cell=128+int(t+.5f)*8+int(u+.5f);
            for (int i=0;i<4;++i) {
                v[i].u=(float(cell%16)*128+16+(v[i].u*8-u>.5f ? 96:0))/2048.f;
                v[i].v=(float(cell/16)*128+16+(v[i].v*8-t>.5f ? 96:0))/2048.f;
            }
            p.tcw=dialog;
            continue;
        }
        if (p.tcw != kanj || p.count != 4 || (p.tsp & 63) != 0x2d) continue;
        auto* v = frame.vertices.data() + p.first;
        const float u = v[0].u*256, t = v[0].v*256;
        if (!(u>=0 && t>=0 && u<=216 && t<=216) ||
            std::fmod(u,24.f)!=0 || std::fmod(t,24.f)!=0 ||
            v[3].u*256 != u+24 || v[3].v*256 != t+24) continue;
        if (!hd) { inset_glyph(v); continue; }
        const unsigned slot = unsigned(t/24)*10 + unsigned(u/24);
        const auto* entry = ram + 0x1a5e1c + slot*8;
        const unsigned code = entry[0] | (unsigned(entry[1]) << 8);
        unsigned cell;
        if (!english && code >= 681 && code < 747) cell = 128 + code-681;
        else if (code >= 33 && code <= 125) cell = code;
        else { inset_glyph(v); continue; }
        p.tcw = dialog;
        for (int i=0;i<4;++i) {
            v[i].u = (float(cell%16)*128 + 16 + (v[i].u*256-u)*4)/2048.f;
            v[i].v = (float(cell/16)*128 + 16 + (v[i].v*256-t)*4)/2048.f;
        }
    }
}
}
