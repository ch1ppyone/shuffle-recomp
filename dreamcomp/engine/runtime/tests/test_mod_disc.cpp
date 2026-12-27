// ModDisc and the ISO9660 walker (dreamcomp addition), on the synthetic GD-ROM fixture.
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

#include "dream/runtime/gdrom/disc.h"
#include "dream/runtime/gdrom/mod_disc.h"

#include "doctest.h"

using namespace dream::gdrom;

namespace {

const char* kFixture = DREAM_DCDISC_FIXTURES "/synthetic.chd";

std::filesystem::path scratch(const char* name) {
    auto p = std::filesystem::temp_directory_path() / "dream_mod_disc_test" / name;
    std::filesystem::remove_all(p);
    std::filesystem::create_directories(p);
    return p;
}

void write_file(const std::filesystem::path& p, const std::string& bytes) {
    std::filesystem::create_directories(p.parent_path());
    std::ofstream(p, std::ios::binary) << bytes;
}

std::string read(Disc& d, const char* name) {
    std::vector<std::uint8_t> out;
    if (!read_root_file(d, name, out))
        return "<missing>";
    return std::string(out.begin(), out.end());
}

const IsoEntry* find(const std::vector<IsoEntry>& v, const std::string& path) {
    for (const auto& e : v)
        if (e.path == path)
            return &e;
    return nullptr;
}

}  // namespace

TEST_CASE("iso9660: the walker lists nested files of the fixture") {
    std::string err;
    auto disc = open_disc(kFixture, err);
    REQUIRE_MESSAGE(disc, err);
    std::vector<IsoEntry> files;
    REQUIRE(list_iso9660(*disc, files));
    REQUIRE(find(files, "README.TXT"));
    REQUIRE(find(files, "DATA/LEVEL01.BIN"));
    REQUIRE(find(files, "SOUND/BGM01.ADX"));
    CHECK(find(files, "DATA")->dir);
    CHECK(find(files, "DATA/LEVEL01.BIN")->size == 8192);
    CHECK(read(*disc, "readme.txt") == "synthetic test disc for dcdisc\n");
}

TEST_CASE("iso9660: a file name must fit inside its directory record") {
    const auto root = scratch("truncated-record");
    std::string image(18 * kUserBytes, '\0');
    auto* volume = image.data() + 16 * kUserBytes;
    std::memcpy(volume + 1, "CD001", 5);
    volume[156 + 2] = 17;
    volume[156 + 10] = 68;
    auto* dir = volume + kUserBytes;
    dir[0] = 34;
    dir[2] = 17;
    dir[32] = 1;  // "."
    dir[34] = 34;
    dir[34 + 32] = 2;
    dir[34 + 33] = 'A';  // only one byte remains
    write_file(root / "track.bin", image);
    write_file(root / "test.gdi", "1\n1 0 4 2048 track.bin 0\n");
    std::string error;
    auto disc = open_disc(root / "test.gdi", error);
    REQUIRE_MESSAGE(disc, error);
    std::vector<IsoEntry> files;
    CHECK_FALSE(list_iso9660(*disc, files));
}

TEST_CASE("mods: a smaller replacement is served in place, a larger one relocated") {
    std::string err;
    auto base = open_disc(kFixture, err);
    REQUIRE(base);
    std::vector<IsoEntry> before;
    REQUIRE(list_iso9660(*base, before));
    const std::uint32_t old_end = base->hd_track()->end_lba();

    const auto root = scratch("basic");
    write_file(root / "README.TXT", "modded!\n");
    write_file(root / "data" / "level01.bin", std::string(10000, 'Q'));  // 8192 -> 10000: grows
    write_file(root / "NOT_ON_DISC.TXT", "ignored");

    std::string log;
    auto disc = ModDisc::wrap(std::move(base), {root}, log);
    REQUIRE(disc);
    CHECK(log.find("README.TXT") != std::string::npos);
    CHECK(log.find("ignored NOT_ON_DISC.TXT") != std::string::npos);

    CHECK(read(*disc, "README.TXT") == "modded!\n");
    std::vector<IsoEntry> after;
    REQUIRE(list_iso9660(*disc, after));
    // In place: same LBA, new size.
    CHECK(find(after, "README.TXT")->lba == find(before, "README.TXT")->lba);
    CHECK(find(after, "README.TXT")->size == 8);
    // Relocated past the old end of the track, which grew to hold it.
    const IsoEntry* lvl = find(after, "DATA/LEVEL01.BIN");
    REQUIRE(lvl);
    CHECK(lvl->size == 10000);
    CHECK(lvl->lba >= old_end);
    CHECK(disc->hd_track()->end_lba() >= lvl->lba + 5);
    std::uint8_t sec[2048];
    REQUIRE(disc->read_user(lvl->lba + 4, sec));  // last sector: 10000 - 4*2048 = 1808 bytes
    CHECK(sec[0] == 'Q');
    CHECK(sec[1807] == 'Q');
    CHECK(sec[1808] == 0);
    // Untouched files still read from the base image.
    const IsoEntry* bgm = find(after, "SOUND/BGM01.ADX");
    REQUIRE(bgm);
    REQUIRE(disc->read_user(bgm->lba, sec));
    CHECK(sec[0] == 0x80);
}

TEST_CASE("mods: relocated sector addresses are independent of file creation order") {
    const auto a = scratch("lba-a"), b = scratch("lba-b");
    const std::string readme(kUserBytes + 1, 'R'), level(4 * kUserBytes + 1, 'L');
    write_file(a / "DATA/LEVEL01.BIN", level);
    write_file(a / "README.TXT", readme);
    write_file(b / "README.TXT", readme);
    write_file(b / "DATA/LEVEL01.BIN", level);

    for (const auto& root : {a, b}) {
        CAPTURE(root.string());
        std::string err, log;
        auto base = open_disc(kFixture, err);
        REQUIRE_MESSAGE(base, err);
        REQUIRE(base->hd_track());
        const auto first = base->hd_track()->end_lba();
        auto disc = ModDisc::wrap(std::move(base), {root}, log);
        REQUIRE(disc);
        std::vector<IsoEntry> files;
        REQUIRE(list_iso9660(*disc, files));
        const auto* txt = find(files, "README.TXT");
        const auto* bin = find(files, "DATA/LEVEL01.BIN");
        REQUIRE(txt);
        REQUIRE(bin);
        // DATA sorts first and occupies five sectors, then README occupies two.
        CHECK(bin->lba == first);
        CHECK(txt->lba == first + 5);
        CHECK(disc->hd_track()->end_lba() == first + 7);
    }
}

TEST_CASE("cue: sequential data files start after the previous file's actual sector count") {
    const auto root = scratch("cue-sectors");
    write_file(root / "test.cue", "FILE one.bin BINARY\n TRACK 01 MODE1/2048\n INDEX 01 00:00:00\n"
                                  "FILE two.bin BINARY\n TRACK 02 MODE2/2336\n INDEX 01 00:00:00\n"
                                  "FILE three.bin BINARY\n TRACK 03 MODE1/2352\n INDEX 01 00:00:00\n");
    write_file(root / "one.bin", std::string(2048, 'A'));
    write_file(root / "two.bin", std::string(8, '\0') + std::string(2328, 'B'));
    write_file(root / "three.bin", std::string(16, '\0') + std::string(2336, 'C'));
    std::string err;
    auto disc = open_disc(root / "test.cue", err);
    REQUIRE_MESSAGE(disc, err);
    CHECK(disc->leadout_lba() == 3);
    std::uint8_t user[kUserBytes];
    for (unsigned lba = 0; lba < 3; ++lba) {
        REQUIRE(disc->read_user(lba, user));
        CHECK(user[0] == "ABC"[lba]);
    }
}

TEST_CASE("mods: a Mode 2 raw track keeps its subheader in patched and relocated sectors") {
    std::string err, log;
    auto fixture = open_disc(kFixture, err);
    REQUIRE_MESSAGE(fixture, err);
    const auto* hd = fixture->hd_track();
    REQUIRE(hd);
    const auto root = scratch("mode2");
    write_file(root / "test.cue", "REM HIGH-DENSITY AREA\nFILE track.bin BINARY\n"
                                  "  TRACK 03 MODE2/2352\n  INDEX 01 00:00:00\n");
    {
        std::ofstream track(root / "track.bin", std::ios::binary);
        std::uint8_t raw[2352]{};
        raw[15] = 2;
        for (auto lba = hd->lba; lba < hd->end_lba(); ++lba) {
            REQUIRE(fixture->read_user(lba, raw + 24));
            track.write(reinterpret_cast<const char*>(raw), sizeof raw);
        }
        REQUIRE(track.good());
    }
    auto base = open_disc(root / "test.cue", err);
    REQUIRE_MESSAGE(base, err);
    REQUIRE(read(*base, "README.TXT") == "synthetic test disc for dcdisc\n");
    const std::string replacement = "header!!" + std::string(kUserBytes, 'x') + "trailer!";
    write_file(root / "mods/README.TXT", replacement);
    auto disc = ModDisc::wrap(std::move(base), {root / "mods"}, log);
    REQUIRE(read(*disc, "README.TXT") == replacement);
    std::uint8_t raw[2352];
    REQUIRE(disc->read_raw(hd->end_lba(), raw));
    CHECK(raw[15] == 2);
    CHECK(std::memcmp(raw + 24, replacement.data(), kUserBytes) == 0);
}

TEST_CASE("mods: the first root wins, and no matching file means no wrapper") {
    std::string err;
    const auto a = scratch("first"), b = scratch("second"), empty = scratch("empty");
    write_file(a / "README.TXT", "from a\n");
    write_file(b / "README.TXT", "from b\n");
    std::string log;
    auto disc = ModDisc::wrap(open_disc(kFixture, err), {a, b}, log);
    REQUIRE_MESSAGE(disc, err);
    CHECK(read(*disc, "README.TXT") == "from a\n");

    auto plain = ModDisc::wrap(open_disc(kFixture, err), {empty}, log);
    REQUIRE(plain);
    CHECK(dynamic_cast<ModDisc*>(plain.get()) == nullptr);
}
