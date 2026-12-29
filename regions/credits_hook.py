"""Install the language switch at ENDING's successful CSV read, before parsing."""
from pathlib import Path

UNIT = 'sonicshuffle_reloc_8c500000_8'
REGIONS = {
    # header, activation, CSV buffer, width table, original bytes, FNV-1a, role count
    'Europe': ('eu_ru.h', 'eu_ru::selected()', 0x8c505adc, 0x8c5038a4, 6639, 0x24ec57af, 64),
    'Japan': ('jp_ru.h', 'jp_ru::active', 0x8c505bf0, 0x8c5039b8, 5910, 0x51b96b8f, 50),
}


def instrument(text, region):
    header, active, csv, widths, size, checksum, count = REGIONS[region]
    marker = 'L_0c5000ae:\n'
    anchors = (marker, 'goto L_0c5000ae;', 'namespace dream::gen {',
               'fn_0c500058_8c500000_8', *(f'{x:#x}u' for x in (csv, csv+0x40000, widths)))
    if text.count(marker) != 1 or not all(a in text for a in anchors) or 'shuffle_staff::' in text:
        raise ValueError(f'Unexpected {region} ENDING translation')
    runtime = Path(__file__).with_name('regional_credits.h').read_text(encoding='utf-8')
    call = (f'    if ({active}) shuffle_staff::apply(m, "SSCR1 {region}", '
            f'{csv:#x}u, {widths:#x}u, {size}u, {checksum:#x}u, {count}u);\n')
    return f'#include "{header}"\n' + runtime + '\n' + text.replace(marker, marker + call)
