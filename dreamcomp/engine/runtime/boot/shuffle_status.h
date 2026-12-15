#pragma once
#include "shuffle_cpu.h"
#include "dream/render/png.h"
#include <cstdio>
#include "dream/render/vk/present.h"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <filesystem>

namespace shuffle_online {

// A launcher-generated sheet: four controller badges and three notification rows.
// Read only local artwork. No clock or renderer state participates in lockstep.
class StatusHud {
    using Clock = std::chrono::steady_clock;
    static constexpr int width=320, height=140, row=20, badge=160;
    std::filesystem::path path;
    std::filesystem::file_time_type stamp{};
    Clock::time_point next{};
    dream::render::vk::Presenter layer;
    bool ready = false, notices = false;
    unsigned count = 0;
    const shuffle_cpu::Ownership* ownership = nullptr;

public:
    unsigned portraits = 0;
    void configure(const char* file, unsigned players, const shuffle_cpu::Ownership& seats) {
        ownership = &seats;
        if (file && players>=2 && players<=4) {
            path = file;
            count = players;
        }
    }

    template<class Window>
    void start(Window& window) {
        if (!count) return;
        layer.overlay_layer = true;
        if (!layer.create(window.context(),window.render_pass())) {
            std::fprintf(stderr,"Online HUD unavailable: %s\n",layer.error().c_str());
            count = 0;
        }
    }

    void update(VkCommandBuffer cmd) {
        if (!count || Clock::now()<next) return;
        next = Clock::now()+std::chrono::milliseconds(150);
        std::error_code ec;
        const auto modified = std::filesystem::last_write_time(path,ec);
        if (ec || (ready && stamp==modified)) return;
        dream::render::png::Image image;
        if (!dream::render::png::read_file(path,image) ||
            image.width!=width*3 || image.height!=height*3) return;
        notices = false;
        for (size_t i=0;i<image.pixels.size();++i) {
            auto& p = image.pixels[i];
            const unsigned a = p>>24;
            if (a && i>=4*row*3*image.width) notices = true;
            if (a==255) continue;
            unsigned src = a<<24;
            for (int shift : {0,8,16})
                src |= ((((p>>shift)&255)*a+127)/255)<<shift;
            p = src;
        }
        ready = layer.upload(cmd,image.pixels.data(),image.width,image.height);
        if (ready) stamp = modified;
    }

    void draw(VkCommandBuffer cmd, VkExtent2D size, const std::uint8_t* ram,
              float aspect, bool wide) {
        if (!ready || (!portraits && !notices)) return;
        const float w=float(size.width), h=float(size.height);
        const float field = wide && aspect>0 ? 480*aspect : 640;
        const float scale = std::min(h/480,w/field);
        if (scale<=0) return;
        // Offset the viewport and crop to the requested row in the atlas.
        auto tile = [&](float x,float y,int first,int columns,int rows) {
            const float dx=(w-field*scale)/2+x*scale, dy=(h-480*scale)/2+y*scale;
            const VkViewport view{dx,dy-scale*float(first*row),width*scale,height*scale,0,1};
            const VkRect2D clip{{int(std::round(dx)),int(std::round(dy))},
                {unsigned(std::round(float(columns)*scale)),unsigned(std::round(float(rows*row)*scale))}};
            vkCmdSetViewport(cmd,0,1,&view);
            vkCmdSetScissor(cmd,0,1,&clip);
            layer.draw(cmd,{unsigned(view.width),unsigned(view.height)});
        };
        unsigned used = 0;
        for (unsigned i=0;i<4;++i) {
            if (!(portraits & (1u<<i))) continue;
            const auto* player = ram+0x21d940+i*512;
            const unsigned port = player[3];
            if (port>=count || !player[4] || player[4]>8 || (used & (1u<<port))) continue;
            // Built-in opponents can share a placeholder port with a human.
            if (player[2]!=0 && !ownership->substituted(port,i)) continue;
            used |= 1u<<port;
            const float inset = wide ? 22.f : 6.f;
            tile(i%2 ? field-inset-badge : inset,i>=2 ? 367.f : 0.f,int(port),badge,1);
        }
        if (notices) tile((field-width)/2,4,4,width,3);
    }
};
}
