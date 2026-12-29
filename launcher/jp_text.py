"""Mount translated text from the verified HDR-0125 disc, preserving its own code."""
from hashlib import sha256
import json

MESSAGES_SHA256 = '90b5607dd0795893cbaa4a9bdebddae980caa2129b59b8272f45077c1a226ab4'


def _loading_art(fs, source, target):
    # These nine original assets are byte-identical on the US and JP discs.
    # Older translation packs may contain just the font.
    for name in ['BMTEX.BIN', *(f'LP{i}.LPC' for i in range(8))]:
        path = source / name
        if not path.is_file():
            continue
        entry = fs.find('MISCDATA/' + name)
        if not entry or entry.is_dir or not 0 < entry.size <= 65536 or path.stat().st_size != entry.size:
            raise ValueError(f'Unsupported loading artwork: {name}')
        data = path.read_bytes()
        if name == 'BMTEX.BIN':
            original = fs.read(entry)
            # Only replace the last two LPAC sprites (loading and demo).
            # The first sprite contains US-specific rearranged banner letters.
            if (sha256(original).hexdigest() != '17f0c58cb201f62ef9a9f72f77cc410165bef5e7af48ae1d8349274e4a678a48'
                    or original[:24] != data[:24]):
                raise ValueError('Unsupported loading sprite directory.')
            start = int.from_bytes(original[12:16], 'little')
            data = original[:start] + data[start:]
        (target / name).write_bytes(data)


def prepare_text(fs, resources, mount, russian):
    raw = (resources / 'messages.json').read_bytes()
    if sha256(raw).hexdigest() != MESSAGES_SHA256:
        raise ValueError('Missing or damaged Japanese translation table.')
    _loading_art(fs, russian / 'Files/MISCDATA', mount / 'MISCDATA')
    folder = mount / 'SUBPROG'
    folder.mkdir()
    for module, (expected, entries) in json.loads(raw).items():
        name = module + '.BIN'
        file = fs.find('SUBPROG/' + name)
        if not file or file.is_dir or not 0 < file.size <= 0x100000:
            raise ValueError(f'Missing Japanese language resource: {name}')
        data = bytearray(fs.read(file))
        if sha256(data).hexdigest() != expected:
            raise ValueError(f'Unsupported Japanese disc revision: {name}')
        for offset, encoded in entries:
            text = bytes.fromhex(encoded) + b'\0'
            data[offset:offset+len(text)] = text
        (folder / name).write_bytes(data)
