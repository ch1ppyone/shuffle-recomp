// Per-game configuration (ADR 14): one TOML file under games/<id>/ describing the disc, the
// executable's load and link addresses, relocated regions, extra discovery seeds, symbol names and
// HLE/hook overrides. Schema in docs/game-config.md.
#pragma once

#include <cstdint>
#include <filesystem>
#include <map>
#include <optional>
#include <string>
#include <vector>

namespace dream::translator {

struct Relocation {
    // A copy whose bytes are not a region of the image: an overlay read from its own file on the
    // disc (resolved against the config directory). `source`/`size` are then unused.
    std::filesystem::path file;
    std::uint32_t source = 0;  // link-space address of the first byte copied
    std::uint32_t size = 0;
    std::uint32_t dest = 0;          // load address, also identifies the overlay slot
    std::uint32_t link_address = 0;  // execution alias used by the guest module
    std::vector<std::uint32_t> entries;  // discovery seeds inside the copy (`entry` or `entries`)
    // PCs a saved guest context resumes at inside a translated function, where no branch or call
    // makes them an ordinary block start (`resume`). Traced from a run, never guessed.
    std::vector<std::uint32_t> resume;
    bool no_fold =
        false;  // read every literal at run time: the copy is a template the program patches
    std::vector<std::uint32_t> overlay_keys;  // immutable 32-bit words, relative to load base
    bool overlay = false;  // other code occupies `dest` at other times: dispatch checks the bytes
};

struct GameConfig {
    std::filesystem::path dir;  // directory of the config file; relative paths resolve against it

    std::string id, title, region, product;
    std::string sha1_1st_read, chd_sha1;
    std::optional<std::filesystem::path>
        disc_image;  // [disc] image, resolved; the GDI/CHD to mount

    std::filesystem::path binary_path;  // resolved
    std::uint32_t load_address = 0, link_address = 0, entry = 0;

    std::vector<Relocation> relocations;
    std::vector<std::uint32_t> extra_functions, resume, exclude;
    std::optional<std::filesystem::path> symbols;  // resolved
    bool pointers = true, sweep = true;

    std::map<std::uint32_t, std::string> hle;    // guest address -> runtime handler name
    std::map<std::uint32_t, std::string> hooks;  // guest address -> hook name
};

// Loads and validates. On failure returns false and sets `error` to one line naming the field.
bool load_game_config(const std::filesystem::path& path, GameConfig& out, std::string& error);

// Parses from text (for tests and tools); `dir` is what relative paths resolve against.
bool parse_game_config(const std::string& text, const std::filesystem::path& dir, GameConfig& out,
                       std::string& error);

}  // namespace dream::translator
