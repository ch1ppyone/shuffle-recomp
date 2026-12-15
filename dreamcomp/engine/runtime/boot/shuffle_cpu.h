#pragma once

#include <cstdint>

namespace shuffle_cpu {

// MK-51060 V1.000. The Versus initializer at 0x8c09f728 sets the controller
// port at +3, character at +4 and calls 0x8c099d56 to set HUMAN=0 / COM=1.
// The level setter at 0x8c0971e6 stores one byte per player at config+24.
// Check both setters' instructions and literal pools before touching guest RAM.
template<class Memory>
bool supported(Memory& memory) {
    return memory.read32(0x8c099d64) == 0x04544400u &&
           memory.read32(0x8c099ef0) == 0x8c21d942u &&
           memory.read32(0x8c09720c) == 0x2ed03e3cu &&
           memory.read32(0x8c096824) == 0x8c21d800u;
}

// A falling CPU bit requests a return. Keep COM active until the board
// dispatches this player's own turn, even if a minigame changes the active ID.
class Ownership {
    struct Seat {
        unsigned player = 4;
        std::uint8_t level = 0, backup = 0;
    };
    Seat seats[4]{};
    unsigned owned = 0;
    unsigned disconnected = 0;

public:
    bool substituted(unsigned port, unsigned player) const {
        return port < 4 && player < 4 && seats[port].player == player;
    }

    unsigned waiting() const { return owned & ~disconnected; }

    template<class Memory>
    void update(Memory& memory, unsigned ports) {
        disconnected = ports;
        for (unsigned player = 0; player < 4; ++player) {
            const auto control = 0x8c21d942u + player * 0x200u;
            if (memory.read8(control) != 0)
                continue;
            const unsigned port = memory.read8(control + 1);
            const unsigned character = memory.read8(control + 2);
            if (port >= 4 || !((ports | owned) & (1u << port)) || character < 1 || character > 8)
                continue;
            auto& seat = seats[port];
            if (seat.player == 4) {
                seat = {player, memory.read8(0x8c21d818u + player),
                        memory.read8(0x8c0fb118u + player)};
                owned |= 1u << port;
            }
            if (seat.player != player)
                continue;
            memory.write8(0x8c21d818u + player, 1); // NORMAL
            memory.write8(0x8c0fb118u + player, 1); // minigame backup
            memory.write8(control, 1);
        }
    }

    // 0x088d72 calls the turn-order lookup, then 0x088d7a stores its
    // result at config+4 before board actions. Other writes are temporary.
    template<class Memory>
    void on_active_player(Memory& memory, unsigned pr, unsigned player) {
        if ((pr & 0x1fffffffu) != 0x0c088d76u || player >= 4)
            return;
        const auto control = 0x8c21d942u + player * 0x200u;
        const unsigned port = memory.read8(control + 1);
        if (port >= 4 || !(waiting() & (1u << port)) || seats[port].player != player)
            return;
        memory.write8(0x8c21d818u + player, seats[port].level);
        memory.write8(0x8c0fb118u + player, seats[port].backup);
        memory.write8(control, 0);
        seats[port] = {};
        owned &= ~(1u << port);
    }
};

} // namespace shuffle_cpu
