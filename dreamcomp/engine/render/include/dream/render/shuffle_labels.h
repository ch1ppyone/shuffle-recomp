#pragma once
#include "dream/render/png.h"
#include <cstdlib>
#include <string_view>

namespace dream::render::shuffle {
struct Label {
    std::string_view source;
    std::u32string_view ru;
};
inline constexpr Label words[] = {
    {"Space", U"Клеток"},
    {"PressStartButton", U"Нажмите START"},
    {"START", U"СТАРТ"},
    {"FINISH", U"ФИНИШ"},
    {"SUCCESS", U"УСПЕХ"},
    {"FAILURE", U"НЕУДАЧА"},
    {"WIN", U"ПОБЕДА"},
    {"LOSE", U"ПОРАЖЕНИЕ"},
    {"GO!!", U"ВПЕРЁД!"},
    {"PrecioustoneLocation", U"Где Прешастоун"},
    {"LookAcrossTheMap", U"Обзор поля"},
    {"Search", U"Поиск"},
    {"1P", U"И1"},
    {"2P", U"И2"},
    {"3P", U"И3"},
    {"4P", U"И4"},
    {"COM1", U"ИИ 1"},
    {"COM2", U"ИИ 2"},
    {"COM3", U"ИИ 3"},
    {"COM4", U"ИИ 4"},
    {"st", U"-е"},
    {"Rings", U"Кольца"},
    {"ToFinishPRESSSTART", U"Выход — START"},
    {"READY", U"ГОТОВЫ?"},
    {"BONUS", U"БОНУС"},
    {"nd", U"-е"},
    {"rd", U"-е"},
    {"th", U"-е"},
};
static_assert(sizeof(words)/sizeof(words[0]) <= 32);

// Bit 21 is outside the Dreamcast VRAM address. Use a separate descriptor
// for translated labels without modifying the guest font, numbers or buttons.
constexpr unsigned moji = 0x10064600, labels = moji | (1u << 21);
inline const png::Image* atlas() {
    static const png::Image image = [] {
        png::Image result;
        const char* file = std::getenv("SS_HUD_FONT");
        if (file && !std::getenv("SS_ORIGINAL") && png::read_file(file,result)
            && result.width == 2048 && result.height == 2048) return result;
        return png::Image{};
    }();
    return image.pixels.empty() ? nullptr : &image;
}
}
