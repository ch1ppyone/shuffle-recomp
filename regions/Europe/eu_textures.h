#pragma once
#include "eu_ru.h"
#include "dream/render/vk/texture_cache.h"

#include <cstdlib>
#include <cstdio>
#include <utility>

namespace eu_ru {
struct Textures {
    dream::render::TextureReplacer alternate;
    bool russian = false;

    void sync(dream::render::vk::TextureCache& cache) {
        const bool next = selected();
        if (next == russian) return;
        if (next && !alternate.replacing()) {
            const char* dir = std::getenv("SS_EU_TEXTURES");
            if (!dir || !*dir) return;
            std::string error;
            if (!alternate.open_pack(dir, &error)) {
                std::fprintf(stderr, "Europe: Russian textures unavailable: %s\n", error.c_str());
                return;
            }
        }
        cache.invalidate();
        std::swap(alternate, cache.replacer());
        russian = next;
    }
};
}
