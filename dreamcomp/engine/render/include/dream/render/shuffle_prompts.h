#pragma once
#include "dream/render/display_list.h"
#include "dream/render/input.h"
#include "dream/render/png.h"
#include <algorithm>
#include <cmath>
#include <cstdlib>

namespace dream::render::shuffle::prompts {
constexpr unsigned pubspr = 0x10069600, atlas_key = pubspr | (1u << 21);
inline const Binding& primary(const DeviceBindings& map, PadControl action) {
    return map[action].bound() ? map[action] : map.slot(action,1);
}

// Cell IDs in launcher/tools/prompts.swift. The keyboard uses ASCII for printable keys.
inline int key_cell(const Binding& binding) {
    if (!binding.bound()) return 117;
    const auto& key = binding.code;
    if (key.size()==1) {
        char c=key[0];
        if (c>='a' && c<='z') c -= 'a'-'A';
        if (c>=33 && c<=95) return c;
    }
    constexpr std::string_view names[]={"Up","Down","Left","Right","Space","Return","Tab",
        "Backspace","Left Shift","Right Shift","Left Ctrl","Right Ctrl","Left Alt","Right Alt",
        "Home","End","PageUp","PageDown","Delete"};
    for (unsigned i=0;i<std::size(names);++i) if (names[i]==key) return 96+i;
    return 118;
}
inline int pad_cell(const Binding& binding) {
    constexpr std::string_view buttons[]={"a","b","x","y","start","back","dpup","dpdown","dpleft",
        "dpright","leftshoulder","rightshoulder","leftstick","rightstick","misc1","paddle1",
        "paddle2","paddle3","paddle4"};
    if (binding.source==BindSource::Button) {
        for (unsigned i=0;i<std::size(buttons);++i) if (buttons[i]==binding.code) return i;
    } else if (binding.source==BindSource::Axis) {
        if (binding.code=="lefttrigger") return 19;
        if (binding.code=="righttrigger") return 20;
        constexpr std::string_view axes[]={"lefty","leftx","righty","rightx"};
        for (unsigned i=0;i<std::size(axes);++i)
            if (axes[i]==binding.code) return 21+2*i+(binding.sign>0);
    }
    return 31;
}
inline PromptDevice family(PromptDevice device) {
    if (device==PromptDevice::PlayStation3) return PromptDevice::PlayStation;
    if (device==PromptDevice::Xbox360) return PromptDevice::Xbox;
    return device;
}

inline int icon(PromptDevice device, const Bindings& bindings, int sprite) {
    if (device==PromptDevice::Keyboard) {
        if (sprite>=7) return key_cell(primary(bindings.keyboard,PadControl(sprite-7)));
        const auto up = sprite==5 ? PadControl::StickUp : PadControl::Up;
        int keys[4];
        for (int i=0;i<4;++i)
            keys[i]=key_cell(primary(bindings.keyboard,PadControl(unsigned(up)+i)));
        if (keys[0]=='W' && keys[1]=='S' && keys[2]=='A' && keys[3]=='D') return 116;
        return 115;
    }
    const int base = family(device)==PromptDevice::PlayStation ? 160 : 128;
    if (sprite<7) return base+(sprite==5 ? 29:30);
    return base+pad_cell(primary(bindings.gamepad,PadControl(sprite-7)));
}

// The Russian title textures already say "Нажмите кнопку СТАРТ".
// Keep the device key last, including remapped keyboard bindings.
inline bool russian_title = false;
inline const png::Image* atlas(const Bindings* bindings = nullptr) {
    static const png::Image image = [bindings] {
        png::Image img;
        const char* path = std::getenv("SS_PROMPT_ATLAS");
        if (png::read_file(path ? path : "Prompts.png", img) &&
            img.width == 1280 && img.height == 960) {
#ifdef SS_RU_RUNTIME
            if (shuffle_ru::root) {
                png::Image row;
                const auto folder=std::filesystem::path(path ? path : "Prompts.png").parent_path();
                if (png::read_file(folder/"Prompts-ru.png",row) && row.width==1280 && row.height==80) {
                    std::copy(row.pixels.begin(),row.pixels.end(),img.pixels.begin()+1280*80);
                    russian_title = true;
                }
            }
#endif
            // The launcher loads bindings before the first texture upload.
            if (bindings && img.pixels[0]) {
                constexpr std::string_view glyphs="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789";
                for (int device=0; device<3; ++device) {
                    const auto& binding=primary(device ? bindings->gamepad : bindings->keyboard, PadControl::Start);
                    if (binding.code==(device ? "start" : "Return")) continue;
                    std::string text=binding.code;
                    if (device==1 && pad_cell(binding)<4)
                        text=std::array{"CROSS","CIRCLE","SQUARE","TRIANGLE"}[pad_cell(binding)];
                    if (text.empty() || text.size()>8) text="START";
                    for (auto& ch:text) if (ch>='a' && ch<='z') ch-='a'-'A';
                    if (text.find_first_not_of(glyphs)!=std::string::npos) text="START";
                    const int step=text.size()<4 ? 72 : 300/int(text.size());
                    const int left=(320-step*int(text.size()))/2;
                    for (int y=0;y<80;++y) for (int x=0;x<320;++x) {
                        auto& pixel=img.pixels[(80+y)*1280+320*device+x];
                        pixel=img.pixels[0];
                        if (x<left || x>=left+step*int(text.size())) continue;
                        const int cell=int(glyphs.find(text[(x-left)/step]));
                        pixel=img.pixels[y*1280+cell*35+(x-left)%step*35/step];
                    }
                }
            }
            return img;
        }
        return png::Image{};
    }();
    return image.pixels.empty() ? nullptr : &image;
}

inline void apply(Frame& frame, PromptDevice device, const Bindings& bindings) {
    static const std::string_view override_name = []() -> std::string_view {
        if (const char* s=std::getenv("SS_PROMPTS")) return s;
        return "auto";
    }();
#ifdef __ANDROID__
    // Touch controls use the original Dreamcast labels.
    if (override_name=="auto" && device==PromptDevice::Keyboard) return;
#endif
    if (override_name=="dc") return;
    if (override_name=="keyboard") device=PromptDevice::Keyboard;
    if (override_name=="ps" && device!=PromptDevice::PlayStation3) device=PromptDevice::PlayStation;
    if (override_name=="xbox" && device!=PromptDevice::Xbox360) device=PromptDevice::Xbox;
    if (override_name=="ps3") device=PromptDevice::PlayStation3;
    if (override_name=="xbox360") device=PromptDevice::Xbox360;
    // The original rotating ribbon already reads PRESS START BUTTON.
    // A remapped Start action still needs the actual binding on older pads.
    const bool nativeStart=family(device)!=device &&
        primary(bindings.gamepad,PadControl::Start).code=="start";
    device=family(device);
    const auto* sheet=atlas(&bindings);
    if (!sheet) return;
    // The title animates PRESS, START and BUTTON as separate curved strips.
    // Keep PRESS and the original pad suffix. Keyboard uses KEY instead of BUTTON.
    if (!nativeStart && sheet->pixels[0]) {
        for (auto& list:frame.lists) for (auto& p:list) {
            const bool label=p.tcw==0x080a6984 && p.count==26;
            const bool suffix=p.tcw==0x080a5984 && (p.count==17 || p.count==11 || p.count==28);
            const bool action=russian_title ? suffix : label;
            const bool keyName=device==PromptDevice::Keyboard && (russian_title ? label : suffix);
            if ((!action && !keyName) || p.pcw!=0x8282002a || p.tsp!=0x949024ea) continue;
            auto* v=frame.vertices.data()+p.first;
            p.tcw=atlas_key;
            for (unsigned i=0;i<p.count;++i) {
                float u=label ? (v[i].u-.125f)/.75f : v[i].u/.8125f;
                v[i].u=(float(320*(action ? int(device) : 3)+1)+318*u)/1280.f;
                v[i].v=(81+78*v[i].v)/960.f;
            }
        }
    }
    // PUBSPR row 408 contains the stick, D-pad and four face buttons.
    // Both dialogue and HUD use it, with slightly different texel insets.
    for (auto& list:frame.lists) for (auto& p:list) {
        if (p.tcw!=pubspr || p.count!=4 || !(p.pcw&8) || (p.tsp&63)!=0x36) continue;
        auto* v=frame.vertices.data()+p.first;
        float u=v->u*512, t=v->v*512;
        if (!(u>=119 && u<=241 && std::abs(t-408)<1)) continue;
        int sprite=int(std::round(u/24));
        if (std::abs(u-float(sprite)*24)>1 || std::abs(v[3].u*512-float(sprite)*24-24)>1 ||
            std::abs(v[3].v*512-432)>1) continue;
        int id=icon(device,bindings,sprite);
        p.tcw=atlas_key;
        for (int i=0;i<4;++i) {
            v[i].u=(float(id%16)+(v[i].u*512>u+12 ? .994f:.006f))/16;
            v[i].v=(float(id/16)+(v[i].v*512>t+12 ? .994f:.006f))/12;
        }
    }
}
}
