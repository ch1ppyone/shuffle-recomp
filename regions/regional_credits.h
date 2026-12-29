// Used only in the JP and EU ENDING translation, before its CSV parser starts.
#include "dream/runtime/memory.h"
#include <array>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <string>

namespace shuffle_staff {
inline void apply(dream::Memory& memory, const char* version, std::uint32_t csv,
                  std::uint32_t widths, std::uint32_t size, std::uint32_t expected, unsigned roles) {
    const char* path = std::getenv("SS_RU_CREDITS");
    const auto length = csv + 0x40000u;
    if (!path || !*path || memory.read32(length) != size) return;
    std::ifstream input(path, std::ios::binary | std::ios::ate);
    if (!input || input.tellg() > 8192) return;
    std::string label;
    if (!std::getline(input.seekg(0), label) || label != version) return;
    std::array<unsigned char, 60> advances{};
    if (!input.read(reinterpret_cast<char*>(advances.data()), 60)) return;
    for (auto width : advances) if (width < 4 || width > 32) return;

    // Use the disc's lines, names, colours and cue fields. Do not write to guest
    // memory until all replacement fields pass validation.
    std::string script(size, '\0');
    std::uint32_t checksum = 2166136261u;
    for (std::uint32_t i = 0; i < size; ++i) {
        const auto byte = static_cast<std::uint8_t>(memory.read8(csv + i));
        checksum = (checksum ^ byte) * 16777619u;
        script[i] = static_cast<char>(byte);
    }
    if (checksum != expected) return;
    std::size_t row = 0;
    while (std::getline(input, label)) {
        auto end = script.find("\r\n", row);
        if (end == std::string::npos) return;
        if (!label.empty()) {
            if (!roles || label.size() >= 64 ||
                label.find_first_not_of(" ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz.$()-@&%")
                    != std::string::npos) return;
            const auto first = script.find(',', row);
            if (first >= end || script[row] == '7') return;
            const auto last = script.find(',', first + 1);
            if (last >= end || last == first + 1 || script[first+1] == ' ') return;
            script.replace(first + 1, last - first - 1, label);
            end = first + 1 + label.size() + (end - last);
            --roles;
        }
        row = end + 2;
    }
    if (!input.eof() || roles || script.size() >= 0x40000u) return;
    const auto bytes = static_cast<std::uint32_t>(script.size());
    for (std::uint32_t i = 0; i < bytes; ++i)
        memory.write8(csv + i, static_cast<std::uint8_t>(script[i]));
    memory.write8(csv + bytes, 0);
    memory.write32(length, bytes);
    for (std::uint32_t i = 0; i < advances.size(); ++i)
        memory.write32(widths + 4*i, advances[i]);
}
} // namespace shuffle_staff
