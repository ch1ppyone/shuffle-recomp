"""Insert Language and its two flagged buttons into a verified NTSC title archive."""
from hashlib import sha256
from pathlib import Path
from struct import pack_into, unpack_from
import zlib


_TITLES = {
    'USA': '5168af57e71c99a2956b3a7e1b97312019cccd78e1f7371adab4b36ff865666e',
    'Japan': 'c34a3ed943a885893c3315ea7973f0093f0d271dc813466bd761d1c3b77f83f3',
}
_PATCH = '02c82c01ba81de7c9cb283b3eea7b4b1620b34787fda26b3de3a3a2ca9110b80'


def add_language(source: bytes, resources: Path, region: str, russian: bool) -> bytes:
    """Return a temporary TITLE.MDL. The original 38 payloads keep their addresses."""
    if sha256(source).hexdigest() != _TITLES.get(region):
        raise ValueError('Expected an unmodified Sonic Shuffle USA or Japan TITLE.MDL.')
    patch = (resources / 'NTSC-Language.bin').read_bytes()
    if sha256(patch).hexdigest() != _PATCH:
        raise ValueError('The NTSC language button data is missing or damaged.')

    records = [unpack_from('<III', source, 8 + i * 12) for i in range(38)]

    def original(index):
        _, length, offset = records[index]
        return source[offset:offset+length]

    # The patch uses the stock Story textures, geometry and motions as a dictionary.
    button = bytearray(original(0))
    model = original(18)
    dictionary = button[0x270:0x4290] + model + original(31) + original(32)
    raw = zlib.decompressobj(zdict=dictionary).decompress(patch)
    if len(raw) != 0x8000 + 3 * 0x82d6 + 0x2450 + 0x30c + 0x5fc:
        raise ValueError('Invalid NTSC language button data.')

    # Story uses four materials. Replace the last stencil and assign fresh global IDs.
    for i in range(4):
        pack_into('<I', button, 46 + 38 * i, 0x9d3a + i)
    pack_into('<28s', button, 14 + 38 * 3, b'lang')
    button[0x42a0:] = raw[0x4000:0x8000] if russian else raw[:0x4000]

    title = bytearray(source)

    def append(kind, data):
        record = (kind, len(data), len(title))
        title.extend(data)
        title.extend(bytes(-len(title) % 2048))
        return record

    # Group records by type. The loader finds the first of each group then adds an index.
    bank = 0x82d6
    native = 0x8000 + (bank if region == 'Japan' else 0)
    ru = 0x8000 + 2 * bank
    flag_model = ru + bank
    entrance = flag_model + 0x2450
    pulse = entrance + 0x30c
    ordered = [
        *records[:18], append(1, button), append(1, raw[native:native+bank]), append(1, raw[ru:flag_model]),
        *records[18:31], append(2, model), append(2, raw[flag_model:entrance]),
        *records[31:], append(4, raw[entrance:pulse]), append(4, raw[pulse:]),
    ]
    pack_into('<H', title, 2, len(ordered))
    for i, record in enumerate(ordered):
        pack_into('<III', title, 8 + 12 * i, *record)
    return bytes(title)
