#include <cstring>

#include "dream/runtime/fenv.h"
#include "dream/runtime/sh4/ops.h"

#include "doctest.h"

namespace {

// Operands go through volatile so the compiler cannot fold the arithmetic at build time under the
// build machine's default rounding; the point is to observe the host control register at run time.
float divide(float a, float b) {
    volatile float va = a, vb = b;
    return va / vb;
}

std::uint32_t bits(float f) {
    std::uint32_t u;
    std::memcpy(&u, &f, sizeof u);
    return u;
}

}  // namespace

TEST_CASE("fpscr decoding") {
    using namespace dream::fenv;
    CHECK(from_fpscr(kKatanaDefaultFpscr) == Mode{Rounding::TowardZero, true});
    CHECK(from_fpscr(0) == Mode{Rounding::Nearest, false});
    CHECK(from_fpscr(0x00040000) == Mode{Rounding::Nearest, true});
    CHECK(from_fpscr(0x3) == Mode{Rounding::TowardZero, false});  // reserved RM maps to toward-zero
}

TEST_CASE("rounding mode changes 1/3 in the last bit") {
    using namespace dream::fenv;
    apply(Mode{Rounding::Nearest, false});
    const std::uint32_t nearest = bits(divide(1.0f, 3.0f));
    apply(Mode{Rounding::TowardZero, false});
    const std::uint32_t toward_zero = bits(divide(1.0f, 3.0f));
    reset_host();
    CHECK(nearest == 0x3EAAAAABu);
    CHECK(toward_zero == 0x3EAAAAAAu);
}

TEST_CASE("denormal flushing") {
    using namespace dream::fenv;
    volatile float tiny = 1e-40f;  // a denormal
    volatile float one = 1.0f;

    apply(Mode{Rounding::Nearest, false});
    const float kept = tiny * one;
    apply(Mode{Rounding::Nearest, true});
    const float flushed = tiny * one;
    reset_host();

    CHECK(kept != 0.0f);
    CHECK(flushed == 0.0f);
}

TEST_CASE("current() reads back what apply() set") {
    using namespace dream::fenv;
    apply(Mode{Rounding::TowardZero, true});
    CHECK(current() == Mode{Rounding::TowardZero, true});
    apply(Mode{Rounding::Nearest, false});
    CHECK(current() == Mode{Rounding::Nearest, false});
    reset_host();
}

TEST_CASE("FDIV gives guest code a stable invalid-result sign") {
    using dream::sh4::guest_fdiv;
    volatile float zero = 0.0f;
    const auto infinity = std::bit_cast<float>(0x7f800000u);
    CHECK(bits(guest_fdiv(float(zero), -zero)) == 0xffc00000u);
    CHECK(bits(guest_fdiv(infinity, infinity)) == 0xffc00000u);
    CHECK(std::bit_cast<std::uint64_t>(guest_fdiv(double(zero), 0.0)) == 0xfff8000000000000ull);
    CHECK(bits(guest_fdiv(std::bit_cast<float>(0x7fc00123u), 1.0f)) == 0x7fc00123u);
    CHECK(bits(guest_fdiv(-0.0f, 1.0f)) == 0x80000000u);
    CHECK(bits(guest_fdiv(1.0f, -zero)) == 0xff800000u);
    CHECK(guest_fdiv(3.0f, 2.0f) == 1.5f);
}

TEST_CASE("Invalid SH4 arithmetic uses the same NaN sign across hosts") {
    using namespace dream::sh4;
    volatile float zero = 0.0f;
    const float inf = std::bit_cast<float>(0x7f800000u);
    CHECK(bits(guest_fmul(float(zero), inf)) == 0xffc00000u);
    CHECK(bits(guest_fadd(inf, -inf)) == 0xffc00000u);
    CHECK(bits(guest_fsub(inf, inf)) == 0xffc00000u);
    CHECK(bits(guest_fsqrt(-1.0f)) == 0xffc00000u);
    CHECK(bits(fmac(inf, zero, 1.0f)) == 0xffc00000u);
    Ctx ctx{};
    ctx.fr[0] = inf;
    fipr(ctx, 4, 0);
    CHECK(bits(ctx.fr[3]) == 0xffc00000u);
    ctx.fr[3] = 0.0f;
    ftrv(ctx, 0);
    CHECK(bits(ctx.fr[0]) == 0xffc00000u);
}

TEST_CASE("FSUB preserves the operand sign on a zero-length line") {
    using namespace dream::sh4;
    volatile float zero = 0.0f;
    const auto offset = guest_fmul(float(zero), 1.0f / guest_fsqrt(float(zero)));
    CHECK(bits(guest_fsub(30.0f, offset)) == 0xffc00000u);
    CHECK(bits(guest_fsub(30.0f, u2f(0x7fc00123))) == 0x7fc00123u);
    CHECK(bits(guest_fsub(u2f(0xffc00123), 30.0f)) == 0xffc00123u);
    CHECK(bits(guest_fsub(-zero, float(zero))) == 0x80000000u);
    CHECK(guest_fsub(3.0f, 4.0f) == -1.0f);
    CHECK(std::bit_cast<std::uint64_t>(guest_fsub(30.0, std::bit_cast<double>(0xfff8000000000123ull))) ==
          0xfff8000000000123ull);
}
