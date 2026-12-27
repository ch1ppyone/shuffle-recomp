"""Inject the opt-in Russian decoder and text advances in the generated European boot unit."""


def patch(source: str) -> str:
    """The EU language stays live. Do not overwrite the system's Shift-JIS table."""
    byte_test = "// 0x0c095500: tst r2,r3"
    glyph_lookup = "void fn_0c08f5f0(Ctx& c, Memory& m) {"
    advance = "// 0x0c08f110: mova 0xc08f23c,r0"
    for marker, count in (
        ("c.r[0] = 0x8c0f30e4u;", 1),
        (byte_test, 1),
        (glyph_lookup, 1),
        ("// 0x0c08f736: bsr 0xc08f5f0", 1),
        ("// 0x0c08f02e: bsr 0xc08f490", 2),
        ("// 0x0c08f0fc: mov.w @r13,r7", 2),
        (advance, 2),
        ("// 0x0c08f114: sub r12,r2", 2),
        ("// 0x0c08f126: add r12,r10 (delay slot)", 2),
        ("// Russian byte classification", 0),
    ):
        if source.count(marker) != count:
            raise ValueError(f"Unexpected European dialog code at {marker!r}")

    # r4 contains the unsigned byte, r3 the table flags. Keep the original
    # flags for button icons, Latin text and all four stock languages.
    source = source.replace(byte_test, """// Russian byte classification
    if ((c.r[3] & 0x80u) && shuffle_ru::glyph(c.r[4]) && eu_ru::selected())
        c.r[3] &= 0x7fu;
    """ + byte_test)
    source = source.replace(glyph_lookup, glyph_lookup + """
    if (const unsigned index = shuffle_ru::glyph(c.r[4] & 0xffffu); index && eu_ru::selected()) {
        c.r[0] = index;
        c.cycles += 12;
        return;
    }
   """)
    # r13 indexes the coloured glyph, r12 is the advance before the spare
    # pixel. Use the same width even on frames when the cache is still cold.
    source = source.replace(advance, """if (eu_ru::selected())
        c.r[12] = shuffle_ru::width(m.read16(c.r[13]) & 0xfffu, c.r[12]);
    """ + advance)
    marker = "L_0c090fa4:;"
    if source.count(marker) != 1:
        raise ValueError("Missing EU message table setup")
    source = source.replace(marker, marker + "\n    eu_ru::load_messages(m, c.r[13]);")
    return '#include "eu_ru.h"\n#include "RuntimeRu.h"\n' + source
