"""Insert the Russian button in the EU TITLE.MDL. The original file stays untouched."""
from hashlib import sha256
from struct import pack_into, unpack_from

TITLE_SHA256 = 'a0f7f8e35e48f7fcb9cb8456537a3fe154926857748c380f01fb9874ea672d1c'
LABEL = 0x1B0
FLAG = 0x6570
BANK_SIZE = 0x82D6
MASK_SIZE = 128 * 32 // 2
PATCH_SIZE = MASK_SIZE + BANK_SIZE - FLAG - 16


def _anchor_flags(title):
    # The retail pulse scales the entire language button. Counter it on the flag
    # child only, leaving the bar, text, entrance and selection animations intact.
    entry = 8 + (23 + 18 + 3) * 12
    _, size, offset = unpack_from('<III', title, entry)
    count = 29
    motion = offset + 8
    tail = offset + size - 24
    positions = tail - motion
    scales = positions + count * 16
    extra = count * 32
    # The original POF0 already covers all four nodes' position and scale pointers.
    title[tail + extra:tail + extra + 24] = title[tail:tail + 24]
    pack_into('<I', title, entry + 4, size + extra)
    pack_into('<I', title, offset + 4, positions + extra)
    table, = unpack_from('<I', title, motion)
    pack_into('<6I', title, motion + table + 3 * 24, positions, 0, scales, count, 0, count)
    for step in range(0, count * 16, 16):
        frame, sx, sy, _ = unpack_from('<Ifff', title, motion + 12 + step)
        pack_into('<Ifff', title, motion + positions + step, frame, -56 / sx, 3.75 / sy, 0)
        pack_into('<Ifff', title, motion + scales + step, frame, .8 / sx, .8 / sy, 1)


def add_russian_button(source: bytes, artwork: bytes) -> bytes:
    """Apply EU-RU-Language.bin only when the European localization mod is enabled."""
    if sha256(source).hexdigest() != TITLE_SHA256:
        raise ValueError('Expected an unmodified Sonic Shuffle Europe MISCDATA/TITLE.MDL')
    if len(artwork) != PATCH_SIZE:
        raise ValueError('Incorrect EU-RU-Language.bin size')

    # Share the English NJCM model and keep its five materials in the same order.
    bank = bytearray(source[0x51000:0x51000 + BANK_SIZE])
    for i, name in enumerate((b'dark', b'russian', b'f_bace', b'light', b'ru')):
        pack_into('<28s', bank, 14 + i * 38, name)
        pack_into('<I', bank, 46 + i * 38, 0x9D80 + i)
    for i, pair in enumerate(artwork[:MASK_SIZE]):
        bank[LABEL + 17 + 4 * i] = 0x0F | ((pair & 15) << 4)
        bank[LABEL + 19 + 4 * i] = 0x0F | (pair & 0xF0)
    bank[FLAG + 16:] = artwork[MASK_SIZE:]

    # The loader walks to the first record of a type and indexes from there.
    # Keep all texture records together. Payloads are read by absolute offset.
    title = bytearray(source)
    _anchor_flags(title)
    entry, end = 8 + 23 * 12, 8 + 50 * 12
    title[entry + 12:end + 12] = title[entry:end]
    pack_into('<H', title, 2, 51)
    pack_into('<III', title, entry, 1, len(bank), len(source))
    title.extend(bank)
    title.extend(bytes(-len(title) % 2048))
    return bytes(title)


def prepare_language(image, tools, resources, russian, dest):
    """Build two temporary resource files. No American code or save is mounted."""
    if __package__:
        from .disc_region import open_game
    else:
        from disc_region import open_game

    glyphs = slice(0x800 + 425 * 72, 0x800 + 491 * 72)
    mod_font = (russian / 'Files/MISCDATA/KANJ.BIN').read_bytes()
    with open_game(image, tools) as (region, fs):
        if region != 'Europe':
            raise ValueError('The European language menu needs the European disc.')
        title = fs.find('MISCDATA/TITLE.MDL')
        font = fs.find('MISCDATA/KANJ.BIN')
        if not title or not font or title.size != 1886208 or font.size != 267008:
            raise ValueError('Missing or invalid European language resources.')
        data = add_russian_button(fs.read(title), (resources / 'EU-RU-Language.bin').read_bytes())
        bitmap = bytearray(fs.read(font))
    bitmap[glyphs] = mod_font[glyphs]
    if sha256(bitmap).hexdigest() != 'ee11fe5bab5e21a77059cb663894bf6c6ff0220365b43182143a9d764a1b43a2':
        raise ValueError('The Russian font or the European disc has an unsupported revision.')
    messages = resources / 'MESRUS.BIN'
    if sha256(messages.read_bytes()).hexdigest() != '64511413cbf5727460f905ff19e578c4e34fc4ab1eb3aa62995e5db85900320c':
        raise ValueError('The European Russian message table is incomplete.')
    misc = dest / 'MISCDATA'
    misc.mkdir(parents=True)
    (misc / 'TITLE.MDL').write_bytes(data)
    (misc / 'KANJ.BIN').write_bytes(bitmap)
    return messages
