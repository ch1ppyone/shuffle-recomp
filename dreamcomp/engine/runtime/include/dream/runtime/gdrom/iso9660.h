#pragma once

#include <cstdint>
#include <filesystem>
#include <map>
#include <memory>
#include <string>
#include <vector>

#include "dream/runtime/gdrom/disc.h"

namespace dream::gdrom {

// One file or directory of a disc's ISO9660 filesystem (on a GD-ROM, the high-density one).
struct IsoEntry {
    std::string path;          // "STAGE.DAT", "DATA/FOO.BIN" (no ";1")
    std::uint32_t lba = 0;     // absolute LBA of the first sector
    std::uint32_t size = 0;    // bytes
    bool dir = false;
    std::uint32_t record_lba = 0;  // where its directory record lives
    std::uint32_t record_off = 0;  // byte offset of the record in that sector
};

// Walks the filesystem. Extents may be absolute LBAs, frame addresses (LBA + 150) or relative to
// the data track (all three exist in real dumps and tools); the convention whose root "." record
// points at itself is used. False if there is no readable ISO9660 filesystem.
bool list_iso9660(Disc& disc, std::vector<IsoEntry>& out);

}  // namespace dream::gdrom
