"""Prepare a GDI from a ZIP in a fresh, launcher-owned cache folder."""
from pathlib import Path
import re
import shlex
import shutil
import stat
import struct
import zipfile
import zlib


MAX_DISC_BYTES = 1536 * 1024 * 1024


def _tracks(source):
    if len(source.infolist()) > 1024:
        raise ValueError('Too many files in the disc ZIP.')
    files = {}
    for entry in source.infolist():
        if entry.is_dir():
            continue
        name = entry.orig_filename.casefold()
        if (name in files or any(not part or part.endswith((' ', '.')) for part in name.split('/'))
                or re.search(r'[\\:\x00-\x1f<>|?*"]', name)
                or stat.S_IFMT(entry.external_attr >> 16) not in (0, stat.S_IFREG)):
            raise ValueError(f'Unsafe or duplicate ZIP entry: {entry.orig_filename!r}')
        if entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise ValueError('Please use a stored or Deflate ZIP archive.')
        files[name] = entry
    sheets = [name for name in files if name.endswith('.gdi')]
    if len(sheets) != 1 or files[sheets[0]].file_size > 65536:
        raise ValueError('The ZIP must contain a single GDI descriptor of at most 64 KiB.')
    sheet = sheets[0]
    prefix = sheet[:sheet.rfind('/') + 1]
    text = source.read(files[sheet]).decode('utf-8-sig')
    rows = [line.strip() for line in text.splitlines() if line.strip()]
    if not 2 <= len(rows) <= 100 or int(rows[0]) != len(rows) - 1:
        raise ValueError('Incorrect track count in the archived GDI.')
    tracks = []
    used = set()
    total = 0
    for i, row in enumerate(rows[1:], 1):
        fields = shlex.split(row)
        if len(fields) not in (5, 6) or '\\' in row or '/' in fields[4]:
            raise ValueError(f'Invalid GDI track {i}.')
        number, lba, kind, size = map(int, fields[:4])
        offset = int(fields[5]) if len(fields) == 6 else 0
        name = fields[4].casefold()
        entry = files.get(prefix + name)
        if not entry or name in used or not name.endswith(('.raw', '.bin')):
            raise ValueError(f'Missing or invalid GDI track: {fields[4]!r}')
        used.add(name)
        total += entry.file_size
        if (number != i or not 0 <= lba < 600000 or kind not in (0, 4)
                or size not in (2048, 2336, 2352) or not 0 <= offset < entry.file_size
                or (entry.file_size - offset) % size or total > MAX_DISC_BYTES):
            raise ValueError(f'Invalid or oversized GDI track {i}.')
        # Only generated names reach the filesystem and the native GDI parser.
        output = f'track{i:02d}.bin' if kind == 4 else f'track{i:02d}.raw'
        tracks.append((entry, output, f'{i} {lba} {kind} {size} {output} {offset}'))
    return tracks


def unpack_gdi(archive: Path, cache: Path) -> Path:
    """The caller discards the staging folder on failure and validates the disc revision."""
    try:
        if cache.is_symlink() or any(cache.iterdir()):
            raise ValueError('The GDI staging folder must be empty.')
        if archive.stat().st_size > MAX_DISC_BYTES:
            raise ValueError('The disc ZIP is too large.')
        with zipfile.ZipFile(archive) as source:
            tracks = _tracks(source)
            lines = [str(len(tracks))]
            for entry, name, row in tracks:
                with source.open(entry) as src, (cache / name).open('xb') as dst:
                    shutil.copyfileobj(src, dst, 1024 * 1024)
                    if dst.tell() != entry.file_size:
                        raise ValueError(f'Incomplete GDI track: {entry.filename!r}')
                lines.append(row)
        sheet = cache / 'disc.gdi'
        with sheet.open('x', encoding='ascii', newline='\r\n') as out:
            out.write('\n'.join(lines) + '\n')
        return sheet
    except (OSError, EOFError, RuntimeError, zipfile.BadZipFile, struct.error, zlib.error) as error:
        raise ValueError(f'Cannot unpack the GDI archive: {error}') from error
