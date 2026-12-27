#pragma once
#include <cstdlib>

namespace jp_ru {
inline const char* const resources = std::getenv("SS_JP_RU");
inline const bool active = resources && *resources;
}
