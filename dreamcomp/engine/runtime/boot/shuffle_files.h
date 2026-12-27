#pragma once
#include "dream/render/shuffle_dialog.h"
#include "dream/runtime/maple/maple.h"
#include <algorithm>
#include <array>
#include <chrono>
#include <cstring>
#include <memory>
#include <filesystem>
#include <string>
#include <string_view>

namespace shuffle_files {
using namespace dream::render;
namespace fs = std::filesystem;

// The native game always talks to A1. Only mount a different validated file
// while its file picker is active, before it begins its read/confirm transaction.
struct Picker {
    dream::maple::MemoryCard* card = nullptr;
    fs::path directory;
    int mounted = 0, selected = 0;
    bool picking = false, horizontal = false, failed = false;
    unsigned ticks = 0, reconnect = 0, settle = 0;
    bool confirm = false;
    std::array<bool,3> copied{};
    std::unique_ptr<dream::maple::Device> pending;
    dream::maple::Bus* bus = nullptr;
    std::array<bool,3> used{};

    fs::path path(int index) const {
        return directory / ("Slot-" + std::to_string(index+1) + ".sav");
    }
    void setup(const std::string& file, dream::maple::MemoryCard* device) {
        directory = fs::path(file).parent_path();
        for (int i=0;i<3;++i) if (path(i)==fs::path(file)) {
            card = device;
            mounted = selected = i;
        }
    }
    bool mount() {
        if (selected == mounted) return true;
        const auto file = path(selected);
        dream::maple::MemoryCard candidate;
        if (!candidate.open_shuffle_save(file.string())) return false;
        std::error_code ec;
        if (!copied[selected] && fs::exists(file,ec)) {
            auto backups = directory / "Backups" / file.stem();
            fs::create_directories(backups,ec);
            if (ec) return false;
            const auto stamp = std::chrono::system_clock::now().time_since_epoch().count();
            if (!fs::copy_file(file, backups / ("Before switch " + std::to_string(stamp) + ".sav"),ec))
                return false;
            copied[selected] = true;
        }
        if (ec) return false;
        *card = std::move(candidate);
        mounted = selected;
        // Trigger a media rescan. The original picker caches the directory
        // and would otherwise treat a newly selected blank file as occupied.
        if (!pending) pending = bus->detach_expansion(0,0);
        reconnect = 12;
        settle = 90;
        std::printf("Selected save file %s\n",file.string().c_str());
        return true;
    }
    void input(dream::maple::ControllerState& pad) {
        if (reconnect && --reconnect==0) bus->attach_expansion(0,0,std::move(pending));
        using namespace dream::maple;
        if (settle) {
            if (picking && card->block_reads >= 15 && settle > 12) settle = 12;
            --settle;
            if (!(pad.buttons & kA) || !(pad.buttons & kStart)) confirm = true;
            if (!(pad.buttons & kB)) confirm = false;
            pad.buttons |= kA | kStart;
        }
        if (!picking) {
            if (!settle) horizontal = confirm = false;
            return;
        }
        bool left = !(pad.buttons & kLeft) || pad.joy_x < 64;
        bool right = !(pad.buttons & kRight) || pad.joy_x > 192;
        if (left != right && !horizontal) {
            selected = (selected + (right ? 1 : 2)) % 3;
            confirm = false;
            failed = !mount();
        }
        horizontal = left || right;
        pad.buttons |= kLeft | kRight | kUp | kDown;
        pad.joy_x = pad.joy_y = 128;
        if (!(pad.buttons & kA) || !(pad.buttons & kStart)) {
            failed = !mount();
            if (failed || settle) pad.buttons |= kA | kStart;
            confirm = !failed && settle;
        }
        if (confirm && !settle && card->block_reads >= 15) {
            pad.buttons &= ~kA;
            confirm = false;
        }
    }

    // Decode the original prompt before HD glyph substitution. Keep every
    // confirmation, error and cancel prompt under control of the guest.
    void prepare(Frame& f, bool visible, const std::uint8_t* ram) {
        picking = false;
        if (!visible || !card || !shuffle::dialog_atlas()) { ticks = 0; return; }
        if (!ticks++) {
            selected = mounted;
            failed = false;
            for (int i=0;i<3;++i) {
                std::error_code ec;
                used[i] = fs::is_regular_file(path(i),ec);
            }
        }
        if (!used[mounted] && card->block_writes) {
            std::error_code ec;
            used[mounted] = fs::is_regular_file(path(mounted),ec);
        }
        std::string message;
        for (auto& list:f.lists) for (auto& p:list) {
            if (p.tcw!=shuffle::kanj || p.count!=4) continue;
            auto& v=f.vertices[p.first];
            if (v.y>115 || v.u<0 || v.v<0 || v.u>.85f || v.v>.85f) continue;
            unsigned cell=unsigned(v.v*256/24)*10+unsigned(v.u*256/24);
            auto* entry=ram+0x1a5e1c+cell*8;
            if (!entry[1] && entry[0]>32 && entry[0]<127) message+=char(entry[0]);
        }
        picking = message.starts_with("SelectaVMU") ||
                  (settle && message.starts_with("NoVMU"));
        const bool create = message.starts_with("Doyouwanttosave");
        const bool replace = picking || create;
        for (auto& list:f.lists) std::erase_if(list,[&](const Polygon& p) {
            const auto& a=f.vertices[p.first];
            if ((p.pcw==0x80820022 || p.pcw==0x8082002a) && a.z>.01f && a.z<.05f) return true;
            if (p.tcw==0x10069600 && a.y>155 && a.x>=560) return true;
            if (p.tcw==0x500a7184 || (a.y>409 && p.count==4 && p.pcw==0x8282000a)) return true;
            return replace && p.tcw==shuffle::kanj && a.y<115;
        });
        draw(f,create);
    }

    void draw(Frame& f, bool create) const {
#ifdef SS_RU_RUNTIME
        const bool ru = shuffle_ru::root && ru_pack::dialog_atlas();
#else
        constexpr bool ru = false;
#endif
        const float span = 168.f;
        float z=.001f;
        auto rect=[&](float x,float y,float w,float h,unsigned color,unsigned tex=0,
                      float u=0,float v=0,float du=0,float dv=0) {
            const auto start=static_cast<unsigned>(f.vertices.size());
            for (float dx : {0.f, 1.f}) for (float dy : {0.f, 1.f})
                f.vertices.push_back({x+dx*w, y+dy*h, z, u+dx*du, v+dy*dv, color});
            f.lists[2].push_back({start,4,tex?0x8282000au:0x82820002u,0xc8000000u,
                tex==0x500a7184 ? 0x949024f6u : tex?0x949024edu:0x949024edu,tex});
            ++f.strips;
            z+=.00001f;
        };
        auto text=[&](std::u32string_view line,float x,float y,float size,unsigned color,bool center) {
            float advance=size*(ru ? .59f : .53f);
            if(center) x-=advance*float(line.size())*.5f;
            // Same order as dialog-font.png. Retain the guest's original
            // English prompts for prepare() to recognise the picker state.
            constexpr std::u32string_view alphabet=U"АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ"
                                                   U"абвгдеёжзийклмнопрстуфхцчшщъыьэюя";
            static_assert(alphabet.size()==66);
            for(char32_t ch:line) {
                const auto i=alphabet.find(ch);
                const unsigned c=ch<128 ? unsigned(ch) : i==alphabet.npos ? '?' : 128+unsigned(i);
                if(c!=' ') rect(x,y,size,size,color,shuffle::dialog,
                    float(c%16*128+16)/2048.f,float(c/16*128+16)/2048.f,96/2048.f,96/2048.f);
#ifdef SS_RU_RUNTIME
                if(c>=128 && !center) {
                    x+=size*float(shuffle_ru::width(681+c-128,11)+1)/24.f;
                    continue;
                }
#endif
                x+=center ? advance : size*(std::strchr("ilrtf.",int(c)) ? .31f : c==' ' ? .43f : .52f);
            }
        };
        auto file=[&](int i) {
            return std::u32string(ru ? U"ФАЙЛ " : U"FILE ")+char32_t(U'1'+i);
        };
        // Slice the original arch above the baked port labels. Repeat its
        // plain yellow centre and join the three columns with the original lip.
        for(int i=0;i<3;++i) {
            float x=320+float(i-1)*span;
            rect(x-64,128,128,108,0xffffffff,0x500a7184,0,0,.25f,108/512.f);
            rect(x-64,236,128,188,0xffffffff,0x500a7184,0,94/512.f,.25f,10/512.f);
        }
        rect(88,422,464,48,0xffffae00);
        rect(88,422,464,3,0xffffed54);
        rect(88,467,464,3,0xffd87100);
        for(int i=0;i<3;++i) {
            const bool focus = i==selected;
            float x=320+float(i-1)*span, y=227+(focus?5*std::sin(float(ticks)*.065f):0);
            float scale=focus?1.18f:.91f;
            float angle=focus?.11f*std::sin(float(ticks)*.046f):-.08f;
            float cs=std::cos(angle)*scale, sn=std::sin(angle)*scale;
            auto sheet=[&](float l,float t,float w,float h,unsigned color) {
                rect(l,t,w,h,color);
                for(auto it=f.vertices.end()-4;it!=f.vertices.end();++it) {
                    const float a=it->x,b=it->y;
                    it->x=x+a*cs-b*sn;
                    it->y=y+a*sn+b*cs;
                }
            };
            constexpr unsigned ink=0xff55270e;
            sheet(-30,-37,74,92,0xffcd6e0a);
            for(int n=2;n>=0;--n) {
                const float dx=float(n)*3.f,dy=dx;
                sheet(-37+dx,-47+dy,70,90,ink);
                sheet(-35+dx,-45+dy,66,86,n?0xffffda8b:0xfffff4d0);
            }
            sheet(-30,-39,58,75,0xfffff9e3);
            // Red paper clip and two ink strokes.
            sheet(-26,-52,14,24,ink);
            sheet(-24,-50,10,20,0xfffa4033);
            sheet(-21,-47,4,14,0xffffebbc);
            sheet(-6,-31,28,3,0xff214bc5);
            sheet(-23,-21,45,3,0xff214bc5);
            sheet(-23,-13,32,3,0xff214bc5);
            if(used[i]) {
                for(int layer=0;layer<2;++layer) {
                    const float r=layer?17:21;
                    for(int j=0;j<10;j++) {
                        sheet(0,0,0,0,layer?0xffffce15:0xff1345ab);
                        auto* v=f.vertices.data()+f.vertices.size()-4;
                        for(int k=0;k<4;k++) {
                            int m=j+(k==2);
                            float a=float(m)*.62831853f-1.57079633f;
                            float d=(k==0||k==3)?0:r*(m%2?.48f:1.f);
                            float px=d*std::cos(a),py=13+d*std::sin(a);
                            v[k].x=x+px*cs-py*sn; v[k].y=y+px*sn+py*cs;
                        }
                    }
                }
            } else {
                sheet(-11,11,22,5,0xff83a0cc);
                sheet(-2,2,5,23,0xff83a0cc);
            }
            rect(x-49,307,98,36,focus?0xff11307c:0xff934500);
            text(file(i),x,312,22,0xffffffff,true);
            text(used[i] ? (ru ? U"СОХРАНЕНО" : U"SAVED") : (ru ? U"НОВЫЙ" : U"NEW"),
                 x,ru ? 364 : 363,ru ? 18 : 20,0xff502309,true);
        }
        text(failed ? (ru ? U"НЕ УДАЛОСЬ ОТКРЫТЬ ФАЙЛ" : U"UNABLE TO OPEN FILE") : file(selected),
             320,431,26,0xff633005,true);
        if(picking || create) {
            z=.31f;
            text(picking ? (ru ? U"Выберите файл сохранения." : U"Select a save file.")
                         : (ru ? U"Сохранить в этот файл?" : U"Save to this file?"),151,40,24,0xffffffff,false);
            if(picking) text(failed ? (ru ? U"Выберите другой файл." : U"Choose another file.")
                                    : (ru ? U"Нажимайте влево или вправо." : U"Use left or right to choose."),
                             151,67,24,0xffffffff,false);
            f.max_z=std::max(f.max_z,z);
        }
    }
};
}
