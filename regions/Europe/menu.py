"""Extend the PAL TITLE Language submenu in the generated C++ translation only."""
import re

MARKER = "// PAL TITLE: optional Russian language row"
HEADER = MARKER + """
#include "eu_ru.h"
#include <bit>

// The first eight menu positions never change. The original four flags are
// spaced by 20 units. Keep the last flag at -20 above the Language label
// and use 19 units between flags to fit the extra row.
static void eu_language_positions(dream::Memory& m) {
    constexpr std::uint32_t positions = 0x8c511040u;
    for (unsigned i = 0; i < 8u * 12u; i += 4u)
        m.write32(positions + i, m.read32(0x8c50ac78u + i));

    for (unsigned i = 0; i < 5; ++i) {
        const auto row = positions + (8u + i) * 12u;
        m.write32(row, 0u);
        m.write32(row + 4u, std::bit_cast<std::uint32_t>(56.f - 19.f * static_cast<float>(i)));
        m.write32(row + 8u, std::bit_cast<std::uint32_t>(-150.f));
    }
}
"""


def instrument(text: str) -> str:
    """Fail closed if the generated overlay no longer has the expected layout."""
    if MARKER in text:
        return text
    namespace = "namespace dream::gen {"
    if text.count(namespace) != 1 or "fn_0c50309c_8c500000_81(" not in text:
        raise ValueError("Expected the European TITLE.BIN translation (overlay 81)")

    # TITLE.BIN and the guest signature tables remain byte-identical. Its BSS
    # ends below 8c511000. Move the adjacent hints so the 13th handle fits.
    for old, new, count in (("0x8c51082cu", "0x8c511000u", 11),
                            ("0x8c50ac78u", "0x8c511040u", 20)):
        if text.count(old) != count:
            raise ValueError(f"Unexpected reference count for {old}")
        text = text.replace(old, f"(eu_ru::installed() ? {new} : {old})")

    # The translator emits both normal and resumed execution paths. Instrument
    # both and verify that none were missed, including SH4 delay slots.
    def patch(pc, old, new, count=2):
        nonlocal text
        anchor = rf"(// 0x0c50{pc:04x}: [^\n]+\n +){re.escape(old)}"
        text, matches = re.subn(anchor, lambda m: m[1] + new, text)
        if matches != count:
            raise ValueError(f"TITLE {pc:04x}: expected {count} sites, found {matches}")

    def before(pc, old, code, count=2):
        patch(pc, old, code + "\n    " + old, count)

    def limit(pc, reg, old, new, *, add=False, count=2):
        lhs = f"c.r[{reg}] {'+=' if add else '='} static_cast<std::uint32_t>"
        original = f"({old})" if old < 0 else str(old)
        patch(pc, f"{lhs}({original});", f"{lhs}(eu_ru::installed() ? {new} : {old});", count)

    before(0x367e, "c.r[13] = 0x8c5107fcu;", "if (eu_ru::installed()) eu_language_positions(m);")
    # New PVMH 23 (Russian text and flag) on the stock English NJCM 8.
    for pc, index in ((0x374c, 23), (0x3762, 8)):
        patch(pc, "c.r[5] = c.r[9];",
              f"c.r[5] = c.r[10] == 12u && eu_ru::installed() ? {index}u : c.r[9];")

    for pc in (0x37ee, 0x444a, 0x46b0):  # create, animate in, animate out
        limit(pc, 2, 12, 13)
    for pc, reg in ((0x393a, 10), (0x4ba0, 12), (0x46ca, 13)):  # release / hide
        limit(pc, reg, 48, 52, add=True, count=1 if pc == 0x393a else 2)
    limit(0x42be, 9, 144, 156)  # end pointer of the position array
    limit(0x4762, 11, 11, 12)  # last selectable index, Language submenu only

    # Both animations copy 10 float timers into their local stack frame.
    # Room for one more, with the same delay as the fifth main-menu row.
    for pc in (0x429c, 0x44c8):
        limit(pc, 15, -76, -80, add=True)
    for pc in (0x4494, 0x46ee):
        limit(pc, 15, 76, 80, add=True)
    for pc, old in ((0x42ae, "c.r[1] = 0x8c0924a8u;"), (0x44dc, "c.r[1] = m.read32(c.r[15]);")):
        before(pc, old, "if (eu_ru::installed()) m.write32(c.r[15] + 76u, m.read32(c.r[15] + 52u));")

    # The guest uses English resources for RU. Only the menu needs a fifth
    # index. Update the external choice before the stock resource reload.
    before(0x30a4, "c.t = c.r[0] == static_cast<std::uint32_t>(1);",
           "if (eu_ru::installed() && eu_ru::selected()) { c.r[0] = 4u; goto L_0c5030cc; }", 1)
    before(0x498e, "c.t = c.r[13] == c.r[0];",
           "if (eu_ru::installed() && c.r[13] <= 4u && c.r[13] != c.r[0]) eu_ru::select(c.r[13] == 4u);", 1)
    return text.replace(namespace, HEADER + "\n" + namespace)
