#pragma once
#include <cstdint>

namespace dream { class Memory; }

namespace eu_ru {
bool installed();
bool selected();
void select(bool russian);
void load_messages(dream::Memory& memory, std::uint32_t buffer);
}
