"""Use the NTSC TITLE menu's own buttons, transitions and controller loop."""
import re

MARKER = "// NTSC TITLE: optional Language submenu"
HEADER = MARKER + """
#include "ntsc_language.h"
#include <bit>

namespace ntsc_menu {
// TITLE's highest BSS reference is below 8c510400 in both NTSC revisions.
// Keep the larger tables in the overlay so the stock hint array stays in place.
constexpr std::uint32_t buttons = 0x8c511000u;
constexpr std::uint32_t mode = buttons + 40u;
constexpr std::uint32_t coords = 0x8c511040u;
constexpr std::uint32_t main_delays = 0x8c5110c0u;
constexpr std::uint32_t sub_delays = 0x8c5110e0u;

static void initialize(dream::Memory& m) {
    constexpr float y[] = {37.5f, 22.5f, 7.5f, -7.5f, -22.5f, -37.5f,
                           7.5f, -7.5f, 14.f, -6.f};
    constexpr float delays[] = {0.f, 90.f, 108.f, 126.f, 144.f, 162.f, 90.f, 108.f};
    m.write32(mode, 0u);
    for (unsigned i = 0; i < 10; ++i) {
        auto row = coords + 12*i;
        m.write32(row, 0);
        m.write32(row + 4, std::bit_cast<std::uint32_t>(y[i]));
        m.write32(row + 8, std::bit_cast<std::uint32_t>(-150.f));
    }
    for (unsigned i = 0; i < 6; ++i)
        m.write32(main_delays + 4*i, std::bit_cast<std::uint32_t>(90.f + 18.f*float(i)));
    for (unsigned i = 0; i < 8; ++i)
        m.write32(sub_delays + 4*i, std::bit_cast<std::uint32_t>(delays[i]));
}

static bool choosing(dream::Memory& m) {
    return ntsc_language::installed() && m.read32(mode) == 1;
}

// The original Story submenu leaves row 0 visible and animates rows 6 and 7.
// Temporarily give those slots the Language title and its two options.
static void language_rows(dream::Memory& m, bool entering) {
    const auto swap = [&](unsigned a, unsigned b) {
        auto t = m.read32(a);
        m.write32(a, m.read32(b));
        m.write32(b, t);
    };
    const auto exchange = [&](unsigned a, unsigned b) {
        swap(buttons + 4*a, buttons + 4*b);
        swap(coords + 12*a + 4, coords + 12*b + 4);
    };
    exchange(0,5);
    exchange(6,8);
    exchange(7,9);
    m.write32(mode, entering ? 1u : 2u);
}
}
"""


def instrument(text: str, region: str) -> str:
    if region not in ('USA', 'Japan'):
        raise ValueError(f'Unsupported NTSC region {region!r}')
    if MARKER in text:
        return text
    namespace = "namespace dream::gen {"
    japan = region == 'Japan'
    if text.count(namespace) != 1 or "fn_0c5041a2_8c500000" not in text:
        raise ValueError("Expected the NTSC TITLE.BIN translation")

    def move(address, destination, count):
        nonlocal text
        original = f"0x{address:x}u"
        if text.count(original) != count:
            raise ValueError(f"Unexpected reference count for {original}")
        text = text.replace(original, f"(ntsc_language::installed() ? ntsc_menu::{destination} : {original})")

    def patch(pc, old, new, count=2):
        nonlocal text
        anchor = rf"(// 0x0c50{pc:04x}: [^\n]+\n +){re.escape(old)}"
        text, matches = re.subn(anchor, lambda m: m[1]+new, text)
        if matches != count:
            raise ValueError(f"NTSC TITLE {pc:04x}: expected {count} sites, found {matches}")

    def before(pc, old, code, count=2):
        patch(pc, old, code+"\n    "+old, count)

    def limit(pc, reg, old, new, *, add=False, count=2):
        lhs = f"c.r[{reg}] {'+=' if add else '='} static_cast<std::uint32_t>"
        original = f"({old})" if old < 0 else str(old)
        patch(pc, f"{lhs}({original});", f"{lhs}(ntsc_language::installed() ? {new} : {old});", count)

    offset = 40 if japan else 0
    move(0x8c5102fc + offset, "buttons", 23)
    move(0x8c50a7e4 + offset, "coords", 12)
    move(0x8c50a7f0 + offset, "coords + 12u", 2)
    move(0x8c50a820 + offset, "coords + 72u", 2)

    # PAL's six-row layout. Preserve all original texture and motion indices.
    before(0x3634, "c.r[3] = static_cast<std::uint32_t>(0);",
           "if (ntsc_language::installed()) ntsc_menu::initialize(m);")
    limit(0x3780, 3, 7, 10)
    limit(0x38d6, 10, 28, 40, add=True, count=1)
    limit(0x45be, 12, 28, 40, add=True)
    for pc, banks in ((0x36fe, '18,4,5,19,20'), (0x3714, '13,4,5,14,14')):
        old = 'c.r[5] = m.read32(c.r[15] + 4u);'
        patch(pc, old, old + """
    if (ntsc_language::installed() && m.read32(c.r[15]) >= 5u) {
        constexpr unsigned banks[] = {""" + banks + """};
        c.r[5] = banks[m.read32(c.r[15])-5u];
    }""")
    for pc, value in ((0x3722, 0), (0x3732, 1)):
        patch(pc, f"c.r[5] = static_cast<std::uint32_t>({value});",
              f"c.r[5] = ntsc_language::installed() && m.read32(c.r[15]) >= 8u ? {value+7}u : {value}u;")

    # Extend all four animation stack frames and their delay tables together.
    for pc, length, size, offset, table in (
        (0x39e6, 0x39f4, 20, 0, 'main_delays'), (0x3ba6, 0x3bb4, 28, 20, 'sub_delays'),
        (0x3e16, 0x3e24, 28, 48, 'sub_delays'), (0x4064, 0x4072, 20, 76, 'main_delays')
    ):
        src = (0x8c5066e8 if japan else 0x8c5066cc) + offset
        patch(pc, f'c.r[2] = 0x{src:x}u;',
              f'c.r[2] = ntsc_language::installed() ? ntsc_menu::{table} : 0x{src:x}u;')
        # SH4's unrolled copy has a different entry point for an even word count.
        # Otherwise the last timer gets the byte count in r0 instead of the float.
        odd = 0x8c0df6f8 if japan else 0x8c0dde28
        patch(pc+4, f'c.r[3] = 0x{odd:x}u;',
              f'c.r[3] = ntsc_language::installed() ? 0x{odd - 12:x}u : 0x{odd:x}u;')
        limit(length, 0, size, size+4)
    for pc, end, size in ((0x39e4,0x3b70,44), (0x3ba4,0x3de0,72),
                          (0x3e14,0x402e,72), (0x4062,0x4186,40)):
        limit(pc, 15, -size, -size-4, add=True)
        limit(end, 15, size, size+4, add=True)
    for pc, reg, n in (
        (0x3a02,3,60), (0x3a6e,2,16), (0x4172,13,20),
        (0x3c0e,13,20), (0x3c6a,2,16), (0x3c6c,4,60), (0x3c70,1,20), (0x3db8,13,20),
        (0x3e66,3,48), (0x3ec6,2,16), (0x3ec8,4,60), (0x3ecc,1,20), (0x400a,14,20)
    ):
        limit(pc, reg, n, n+(12 if n>=48 else 4), add=True)
    for pc, reg, n in ((0x3b16,2,5), (0x4120,2,5), (0x3bba,10,5), (0x3be8,1,6),
                       (0x3cfa,12,20), (0x3e28,9,5), (0x3e58,2,6), (0x3f50,13,20),
                       (0x41d4,10,4), (0x41d6,4,6), (0x41da,11,5), (0x41e0,11,5), (0x4378,3,5)):
        limit(pc, reg, n, n+(4 if n==20 else 1))
    patch(0x3e2e, 'c.r[4] = m.read32(c.r[11] + 24u);',
          'c.r[4] = m.read32(c.r[11] + (ntsc_language::installed() ? 28u : 24u));')

    # Enter the native two-item flow without reading or changing the Story flags.
    check = "c.t = c.r[0] == static_cast<std::uint32_t>(0);"
    before(0x477a, check, """if (ntsc_language::installed() && c.r[0] == 5u) {
        ntsc_menu::language_rows(m, true);
        c.r[0] = 0u;
    }""")
    before(0x43a2, "c.r[3] = " + ("0x8c0a4b6au;" if japan else "0x8c0a34aeu;"),
           "if (ntsc_menu::choosing(m)) goto L_0c5043c2;", 1)
    patch(0x3dca, 'c.r[0] = m.read32(c.r[15] + 8u);',
          'c.r[0] = ntsc_menu::choosing(m) && !ntsc_language::selected() ? 6u : m.read32(c.r[15] + 8u);')
    patch(0x41de, 'c.r[14] = c.r[4];', """c.r[14] = c.r[4];
        if (ntsc_menu::choosing(m)) {
            c.r[14] = ntsc_language::selected() ? 7u : 6u;
        } else if (ntsc_language::installed() && m.read32(ntsc_menu::mode) == 2u) {
            c.r[14] = 5u;
            m.write32(ntsc_menu::mode, 0u);
        }""")
    before(0x43ca, check, """if (ntsc_menu::choosing(m)) {
        if (c.r[0] <= 1u && (c.r[0] == 1u) != ntsc_language::selected())
            ntsc_language::select(c.r[0] == 1u);
        c.r[0] = ~0u;
    }""", 1)
    before(0x43f4, 'c.pr = m.read32(c.r[15]); c.r[15] += 4;',
           'if (ntsc_menu::choosing(m)) ntsc_menu::language_rows(m, false);', 1)
    return text.replace(namespace, HEADER + "\n" + namespace)
