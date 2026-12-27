#include "dreamcomp/port.h"

namespace {
// The American debug shortcuts use addresses that differ on PAL and Japanese discs.
const dreamcomp::PortInfo info = [] {
    dreamcomp::PortInfo port;
    port.id = "sonicshuffle";
    port.title = "Sonic Shuffle";
    return port;
}();
dreamcomp::RegisterPort register_port(info);
}
