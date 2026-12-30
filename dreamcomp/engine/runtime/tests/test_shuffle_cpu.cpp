#include "../boot/shuffle_cpu.h"
#include "dream/runtime/memory.h"
#include "doctest.h"

#include <algorithm>
#include <vector>

TEST_CASE("Versus CPU handoff changes only the disconnected port's owner and levels") {
    dream::BareMemory ram;
    shuffle_cpu::Ownership ownership;
    CHECK_FALSE(shuffle_cpu::supported(ram));
    ram.write32(0x8c099d64, 0x04544400);
    ram.write32(0x8c099ef0, 0x8c21d942);
    ram.write32(0x8c09720c, 0x2ed03e3c);
    ram.write32(0x8c096824, 0x8c21d800);
    REQUIRE(shuffle_cpu::supported(ram));

    // Swap ports 0 and 1. Player 3 was already CPU at a different difficulty.
    for (unsigned i = 0; i < 4; ++i) {
        const auto addr = 0x8c21d942u + i * 512;
        ram.write8(addr, i == 2 ? 1 : 0);
        ram.write8(addr + 1, static_cast<std::uint8_t>(i < 2 ? 1-i : i));
        ram.write8(addr + 2, static_cast<std::uint8_t>(i+1));
        ram.write8(0x8c21d818 + i, 2);
    }
    std::vector<std::uint8_t> expected(ram.ram(), ram.ram() + ram.kRamSize);
    ownership.update(ram, 0);
    CHECK(std::equal(expected.begin(), expected.end(), ram.ram()));
    for (unsigned i : {0u, 3u}) {
        expected[0x21d942 + i*512] = 1;
        expected[0x21d818 + i] = 1;
        expected[0xfb118 + i] = 1;
    }
    ownership.update(ram, 0b1110);
    CHECK(ownership.substituted(1,0));
    CHECK_FALSE(ownership.substituted(0,1));
    CHECK_FALSE(ownership.substituted(2,2));
    CHECK(std::equal(expected.begin(), expected.end(), ram.ram()));
    ram.write8(0x8c21d818, 3);
    ownership.update(ram, 0b1110);
    CHECK(ram.read8(0x8c21d818) == 3);
    ram.write32(0x8c099ef0, 0);
    CHECK_FALSE(shuffle_cpu::supported(ram));
}

TEST_CASE("Versus handoff ignores uninitialized characters and missing controllers") {
    dream::BareMemory ram;
    shuffle_cpu::Ownership ownership;
    ram.write8(0x8c21d943, 0xff);
    ram.write8(0x8c21d944, 1);
    ownership.update(ram, 1);
    for (unsigned i = 0; i < 4; ++i)
        CHECK(ram.read8(0x8c21d942 + i*512) == 0);
}

TEST_CASE("Only the returning port's next board turn gives control back") {
    dream::BareMemory ram;
    shuffle_cpu::Ownership ownership;
    // Port 3 is player 1. Player 2 was always CPU.
    ram.write8(0x8c21d943, 2);
    ram.write8(0x8c21d944, 5);
    ram.write8(0x8c21d818, 3);
    ram.write8(0x8c0fb118, 2);
    ram.write8(0x8c21db42, 1);
    ram.write8(0x8c21db43, 1);
    std::vector<std::uint8_t> original(ram.ram(), ram.ram() + ram.kRamSize);
    ownership.update(ram, 4);
    ownership.on_active_player(ram, 0x0c088d76, 0);
    CHECK(ram.read8(0x8c21d942) == 1);
    ownership.update(ram, 0);
    CHECK(ownership.waiting() == 4);
    ownership.on_active_player(ram, 0x0c086258, 0);
    ownership.on_active_player(ram, 0x0c088d76, 1);
    CHECK(ram.read8(0x8c21d942) == 1);
    CHECK(ram.read8(0x8c21db42) == 1);
    // Disconnect a second time before the turn.
    ownership.update(ram, 4);
    ownership.on_active_player(ram, 0x0c088d76, 0);
    CHECK(ram.read8(0x8c21d942) == 1);
    ownership.update(ram, 0);
    ownership.on_active_player(ram, 0x8c088d76, 0);
    CHECK(ownership.waiting() == 0);
    CHECK_FALSE(ownership.substituted(2,0));
    CHECK(std::equal(original.begin(),original.end(),ram.ram()));
}

#include "../boot/shuffle_online.h"
#include "../boot/shuffle_hand.h"

TEST_CASE("Offline cards require exactly one human and three initialized opponents") {
    dream::BareMemory ram;
    CHECK(shuffle_online::solo_port(ram,shuffle_online::player_base)==4);
    for (unsigned i=0;i<4;++i) {
        auto p=shuffle_online::player_base+i*512;
        ram.write8(p+2,1);
        ram.write8(p+3,0);
        ram.write8(p+4,1);
    }
    CHECK(shuffle_online::solo_port(ram,shuffle_online::player_base)==4);
    const auto p=shuffle_online::player_base+512;
    ram.write8(p+2,0);
    ram.write8(p+3,2);
    CHECK(shuffle_online::solo_port(ram,shuffle_online::player_base)==2);
    ram.write8(p+2+512,0);
    CHECK(shuffle_online::solo_port(ram,shuffle_online::player_base)==4);
    ram.write8(p+2+512,1);
    ram.write8(p+3,255);
    CHECK(shuffle_online::solo_port(ram,shuffle_online::player_base)==4);
}

TEST_CASE("Private hand mirrors the local port and VMU status effects") {
    dream::BareMemory ram;
    constexpr unsigned player = 0x8c21db40;
    ram.write8(player+3,2);
    ram.write8(player+4,3);
    ram.write8(player+28,1);
    ram.write8(player+29,7);
    ram.write8(player+30,8);
    ram.write8(player+35,3);
    CHECK(shuffle_online::hand(ram,0).empty());
    CHECK(shuffle_online::hand(ram,2)=="178");
    ram.write32(0x8c21d828,16);
    CHECK(shuffle_online::hand(ram,2)=="478");
    ram.write32(player+64,8);
    CHECK(shuffle_online::hand(ram,2)=="XXX");
    ram.write32(player+64,16);
    CHECK(shuffle_online::hand(ram,2)=="888");
    ram.write8(player+2,1);
    CHECK(shuffle_online::hand(ram,2).empty());
}

TEST_CASE("Snapshot repair preserves changed pages and rejects a bad fingerprint") {
    dream::BareMemory mem;
    shuffle_online::Snapshot snapshot;
    snapshot.capture(mem.ram());
    mem.ram()[8800]=9;
    const auto mask = snapshot.unchanged(mem.ram());
    const auto digest = snapshot.digest(mem.ram(),123,777);
    mem.ram()[74]=4;
    CHECK_FALSE(snapshot.restore(mem.ram(),mask,123,778,digest));
    CHECK(mem.ram()[74]==4);
    CHECK(snapshot.restore(mem.ram(),mask,123,777,digest));
    CHECK(mem.ram()[74]==0);
    CHECK(mem.ram()[8800]==9);
    mem.ram()[8801]=5;
    CHECK_FALSE(snapshot.restore(mem.ram(),mask,123,777,digest));
    CHECK(mem.ram()[8801]==5);
}

TEST_CASE("Private fan requires board, local control and a valid hand") {
    shuffle_online::HandHud hud;
    hud.cards = "178";
    hud.disc(std::string(480*72*4,'f'));
    CHECK_FALSE(hud.visible());
    hud.board = true;
    CHECK(hud.visible());
    hud.toggle(true);
    hud.toggle(true);
    CHECK_FALSE(hud.visible());
    hud.toggle(false);
    hud.toggle(true);
    CHECK(hud.visible());
    hud.cpu = true;
    CHECK_FALSE(hud.visible());
    hud.cpu = false;
    hud.cards = "12345678";
    CHECK_FALSE(hud.visible());
    hud.cards = "0";
    CHECK_FALSE(hud.visible());
}

TEST_CASE("Private fan respects the concealed face and atlas order") {
    shuffle_online::HandHud hud;
    hud.board = true;
    hud.cards = "X";
    std::vector<std::uint32_t> atlas(512*512);
    for (unsigned i=0;i<atlas.size();++i) atlas[i] = 0xff000000u + (i%512)/48;
    REQUIRE(hud.atlas(atlas,512));
    const auto center = hud.width*92+hud.width/2;
    CHECK(hud.render()[center]==0xff000009u);
    hud.mark_uploaded();
    CHECK_FALSE(hud.dirty());
    hud.cards = "8";
    CHECK(hud.dirty());
    CHECK(hud.render()[center]==0xff000007u);
    hud.cards = "1234567";
    CHECK(hud.render()[center]==0xff000003u);
    hud.disc(std::string(480*72*4,'8'));
    CHECK(hud.render()[center]==0x88494949u);
}

TEST_CASE("Online picker shows only local faces, including when the active row moves") {
    struct Vertex { float x=0,y=0,z=0,u=0,v=0; };
    struct Quad { unsigned first, tcw=0x10069600, count=4; };
    struct Scene { std::vector<Vertex> vertices = std::vector<Vertex>(20); std::vector<Quad> lists[1]; } frame{};
    auto add = [&](unsigned i, float y, float z, float u, bool portrait=false) {
        frame.lists[0].push_back({i});
        frame.vertices[i]={portrait?92.f:160.f,y,z,u,portrait?.21875f:0.f};
        frame.vertices[i+3]={portrait?148.f:192.f,y+(portrait?56:48),z,
                             u+(portrait?.14f:.093f),portrait?.359f:.1404f};
    };
    add(0,108,.125016f,0,true);
    add(4,180,.125016f,.1407f,true);
    add(8,104,.125031f,.469f);
    add(12,184,.125031f,.8444f);
    add(16,100,.125047f,.469f);
    frame.vertices[19].x=198;
    frame.vertices[19].y=156;
    auto face = [&](unsigned i){ return int(frame.vertices[i].u*512/48+.5f); };
    CHECK(shuffle_online::private_picker(frame,2,"3"));
    CHECK(face(8)==9);
    CHECK(face(12)==2);
    CHECK(face(16)==5);
    frame.vertices[8].z=.125047f; // newly raised card after the first one leaves
    for (auto& vertex : frame.vertices) vertex.x-=160;
    CHECK(shuffle_online::private_picker(frame,1,"6"));
    CHECK(face(8)==5);
    CHECK(face(12)==9);
    CHECK(shuffle_online::private_picker(frame,1,"X"));
    CHECK(face(8)==9);
    CHECK_FALSE(shuffle_online::private_picker(frame,0,"6"));
    CHECK(face(8)==9);
    CHECK(face(16)==5);
}
