"""Inject the Japanese port's opt-in glyph mapping into the generated boot unit."""


def patch(source: str) -> str:
    glyph = "void fn_0c08f444(Ctx& c, Memory& m) {"
    step = "// 0x0c08ef4e: add #4,r15"
    for marker, expected in (
        (glyph, 1),
        (step, 2),
        ("// 0x0c08ef3e: mov.w @r13,r7", 2),
        ("// 0x0c08eec8: bsr 0xc08f2fc", 2),
        ("// 0x0c08f568: bsr 0xc08f444", 1),
        ("c.r[0] = 0x8c0f1cc0u;", 1),
        ("jp_ru::active", 0),
    ):
        if source.count(marker) != expected:
            raise ValueError(f"Unexpected Japanese dialog code at {marker!r}")

    # The JP single-byte table has 64 free half-width values and two unused
    # bytes. Preserve all Shift-JIS lead bytes and ordinary double-byte glyphs.
    source = source.replace(glyph, glyph + """
    if (jp_ru::active) {
        const auto code = c.r[4] & 0xffffu;
        if ((code >= 0xa0 && code <= 0xdf) || code == 0xfd || code == 0xfe) {
            c.r[0] = 256 + 425 + (code < 0xfd ? code - 0xa0 : code - 0xfd + 64);
            c.cycles += 12;
            return;
        }
    }
   """)
    source = source.replace(step, """if (jp_ru::active)
        c.r[12] = shuffle_ru::width(m.read16(c.r[13]) & 0xfffu, c.r[12]);
    """ + step)
    return '#include "jp_ru.h"\n#include "RuntimeRu.h"\n' + source
