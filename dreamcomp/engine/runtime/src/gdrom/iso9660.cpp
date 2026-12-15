#include "dream/runtime/gdrom/iso9660.h"

#include <algorithm>
#include <cctype>
#include <cstdio>
#include <cstring>
#include <functional>

namespace dream::gdrom {

namespace {

std::uint32_t le32(const std::uint8_t* p) {
    return static_cast<std::uint32_t>(p[0] | p[1] << 8 | p[2] << 16) |
           static_cast<std::uint32_t>(p[3]) << 24;
}

}  // namespace

bool list_iso9660(Disc& disc, std::vector<IsoEntry>& out) {
    out.clear();
    const Track* hd = disc.hd_track();
    if (!hd)
        return false;
    std::uint8_t sec[kUserBytes];
    if (!disc.read_user(hd->lba + 16, sec) || std::memcmp(sec + 1, "CD001", 5) != 0)
        return false;
    const std::uint32_t root_ext = le32(sec + 156 + 2), root_size = le32(sec + 156 + 10);
    std::int64_t fix = 0;
    bool found = false;
    for (std::int64_t cand : {std::int64_t{0}, -std::int64_t{kFadOffset}, std::int64_t{hd->lba},
                              std::int64_t{hd->lba} - std::int64_t{kFadOffset}}) {
        const std::int64_t at = root_ext + cand;
        if (at < 0 || !disc.read_user(static_cast<std::uint32_t>(at), sec))
            continue;
        if (le32(sec + 2) == root_ext && sec[32] == 1 && sec[33] == 0) {
            fix = cand;
            found = true;
            break;
        }
    }
    if (!found)
        return false;
    std::function<bool(std::uint32_t, std::uint32_t, const std::string&, int)> walk =
        [&](std::uint32_t ext, std::uint32_t size, const std::string& prefix, int depth) {
            if (depth > 16)
                return false;
            for (std::uint32_t off = 0; off < size; off += kUserBytes) {
                const auto lba = static_cast<std::uint32_t>(ext + fix + off / kUserBytes);
                std::uint8_t s[kUserBytes];
                if (!disc.read_user(lba, s))
                    return false;
                for (std::uint32_t pos = 0; pos + 33 < kUserBytes && s[pos] != 0; pos += s[pos]) {
                    const std::uint8_t* r = s + pos;
                    if (r[32] == 1 && (r[33] == 0 || r[33] == 1))
                        continue;  // "." and ".."
                    std::string name(reinterpret_cast<const char*>(r + 33), r[32]);
                    name = name.substr(0, name.find(';'));
                    IsoEntry e;
                    e.path = prefix.empty() ? name : prefix + "/" + name;
                    e.lba = static_cast<std::uint32_t>(le32(r + 2) + fix);
                    e.size = le32(r + 10);
                    e.dir = (r[25] & 2) != 0;
                    e.record_lba = lba;
                    e.record_off = pos;
                    out.push_back(e);
                    if (e.dir && !walk(le32(r + 2), e.size, e.path, depth + 1))
                        return false;
                }
            }
            return true;
        };
    return walk(root_ext, root_size, "", 0);
}

}  // namespace dream::gdrom
