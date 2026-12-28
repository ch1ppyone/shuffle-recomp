#include <vector>

#include "dream/runtime/sh4/abi.h"
#include "dream/runtime/system.h"

#include "doctest.h"

using namespace dream;

namespace {
int hits_a = 0, hits_b = 0;
void fa(sh4::Ctx&, Memory&) {
    ++hits_a;
}
void fb(sh4::Ctx&, Memory&) {
    ++hits_b;
}
const std::uint16_t sig_a[] = {0x6206, 0xD002};
const std::uint16_t sig_b[] = {0x64F6, 0x60F6};
const sh4::FunctionEntry overlay_table[] = {{0x8C0F0000u, &fa, sig_a, 2},
                                            {0x8C0F0000u, &fb, sig_b, 2}};
}  // namespace

TEST_CASE("guest task switches resume the requested code and unwind protected handlers") {
    BareMemory ram;
    sh4::Ctx ctx{};
    constexpr std::uint32_t pc = 0x0C0F1600u;
    const sh4::FunctionEntry target{pc, [](sh4::Ctx& c, Memory&) { ++c.r[0]; },
                                    nullptr, 0, pc + 2};
    sh4::register_functions(&target, 1);
    sh4::run_guest(ctx, ram, [](sh4::Ctx& c, Memory& m) {
        sh4::nonlocal_return(c, m, pc);
    });
    CHECK(ctx.r[0] == 1);
    sh4::run_guest(ctx, ram, [](sh4::Ctx& c, Memory& m) {
        sh4::FastReturnBlock protect;
        struct Cleanup {
            sh4::Ctx& c;
            ~Cleanup() { ++c.r[1]; }
        } cleanup{c};
        sh4::nonlocal_return(c, m, pc);
    });
    CHECK(ctx.r[0] == 2);
    CHECK(ctx.r[1] == 1);
}

TEST_CASE("overlay: one address dispatches to the translation whose code is in RAM") {
    System sys;
    sys.install();
    sh4::register_functions(overlay_table, 2);
    auto& m = sys.memory;
    m.write16(0x8C0F0000u, 0x6206);
    m.write16(0x8C0F0002u, 0xD002);
    sh4::call_indirect(sys.ctx, m, 0x8C0F0000u);
    CHECK(hits_a == 1);
    CHECK(hits_b == 0);
    m.write16(0x8C0F0000u, 0x64F6);
    m.write16(0x8C0F0002u, 0x60F6);
    sh4::call_indirect(sys.ctx, m, 0xAC0F0000u);  // any RAM alias
    CHECK(hits_a == 1);
    CHECK(hits_b == 1);
    CHECK(sh4::find_function(0x8C0F0000u) == nullptr);  // no memory to check against
    // Neither translation matches: the address is untranslated for the miss handler.
    m.write16(0x8C0F0000u, 0x000B);  // rts
    m.write16(0x8C0F0002u, 0x0009);  // nop
    sys.ctx.pr = 0x8C0F0100u;
    CHECK_THROWS_AS(sh4::call_indirect(sys.ctx, m, 0x8C0F0000u), UntranslatedCall);
    CHECK(hits_a == 1);
    CHECK(hits_b == 1);
    CHECK(sys.untranslated.total() == 1);
}

TEST_CASE("overlay: identical entry code uses the currently loaded image's literal pool") {
    System sys;
    sys.install();
    auto& m = sys.memory;
    constexpr std::uint32_t pc = 0x8c0f1200u;
    const sh4::FunctionEntry a{pc, &fa, sig_a, 2};
    const sh4::FunctionEntry b{pc, &fb, sig_a, 2};
    sh4::register_functions(&a, 1, [](Memory& ram) { return ram.read32(pc + 64) == 1; });
    sh4::register_functions(&b, 1, [](Memory& ram) { return ram.read32(pc + 64) == 2; });
    m.write16(pc, sig_a[0]);
    m.write16(pc + 2, sig_a[1]);
    m.write32(pc + 64, 1);
    CHECK(sh4::find_function(pc, &m) == &fa);
    m.write32(pc + 64, 2);
    CHECK(sh4::find_function(pc & 0x1fffffffu, &m) == &fb);
    m.write32(pc + 64, 0);
    CHECK(sh4::find_function(pc, &m) == nullptr);
}

TEST_CASE("overlay: internal calls and returns use the active translation's link address") {
    System sys;
    sys.install();
    auto& m = sys.memory;
    auto& c = sys.ctx;
    constexpr std::uint32_t base = 0x0C0F1400u;
    const auto resume = [](sh4::Ctx& ctx, Memory&, std::uint32_t pc) { ctx.r[0] = pc; };
    const sh4::FunctionEntry entries[] = {
        {base, &fa, sig_a, 2, base + 16, resume},
        {0x8C0F1400u, &fb, sig_b, 2, 0x8C0F1410u, resume},
    };
    sh4::register_functions(entries, 2);

    m.write16(base, sig_a[0]);
    m.write16(base + 2, sig_a[1]);
    sh4::call_indirect(c, m, 0x8C0F1404u);
    CHECK(c.r[0] == base + 4);
    CHECK(c.pc == 0x8C0F1404u);

    m.write16(base, sig_b[0]);
    m.write16(base + 2, sig_b[1]);
    sh4::resume_at(c, m, 0xAC0F1408u);
    CHECK(c.r[0] == 0x8C0F1408u);
    CHECK(c.pc == 0xAC0F1408u);
    CHECK(sys.untranslated.total() == 0);
}

TEST_CASE("overlay: a long function spans more than 1024 entries from other images") {
    System sys;
    sys.install();
    constexpr std::uint32_t base = 0x8C500478u;
    constexpr std::uint32_t end = 0x8C501090u;
    const auto resume = [](sh4::Ctx& c, Memory&, std::uint32_t pc) { c.r[0] = pc; };
    const sh4::FunctionEntry active{base, &fa, sig_a, 2, end, resume};
    sh4::register_functions(&active, 1);
    std::vector<sh4::FunctionEntry> others;
    for (std::uint32_t i = 0; i < 1227; ++i) {
        const auto pc = base + 4 + 2 * i;
        others.push_back({pc, &fb, sig_b, 1, pc + 2, resume});
    }
    sh4::register_functions(others.data(), others.size());

    sys.memory.write16(base, sig_a[0]);
    sys.memory.write16(base + 2, sig_a[1]);
    sh4::resume_at(sys.ctx, sys.memory, 0x0C50108Eu);
    CHECK(sys.ctx.r[0] == end - 2);
    sh4::call_indirect(sys.ctx, sys.memory, 0xAC50108Cu);
    CHECK(sys.ctx.r[0] == end - 4);
    CHECK(sys.untranslated.total() == 0);
    CHECK_THROWS_AS(sh4::resume_at(sys.ctx, sys.memory, end), UntranslatedCall);
}
