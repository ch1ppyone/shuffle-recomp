"""Preserve original track addresses across all DiscJuggler sessions."""
from pathlib import Path
import os
import re
import shutil
import struct
import subprocess
import sys


def convert(helper: Path, source: Path, folder: Path) -> Path:
    with source.open('rb') as stream:
        size = stream.seek(0, 2)
        if size < 12:
            raise RuntimeError('Incomplete CDI')
        stream.seek(-8, 2)
        version, offset = struct.unpack('<II', stream.read(8))
        start = size-offset if version == 0x80000006 else offset
        if version not in range(0x80000004, 0x80000007) or not 0 < start <= size-10:
            raise RuntimeError('Invalid CDI version or session offset')
        stream.seek(start)
        sessions, = struct.unpack('<H', stream.read(2))
        if not 1 <= sessions <= 99:
            raise RuntimeError('Invalid CDI session count')

    # Short, fixed arguments for CDIrip. Never write into the original directory.
    link = folder/'source.cdi'
    if os.name == 'nt':
        try:
            os.link(source, link)
        except OSError:
            shutil.copyfile(source, link)
    else:
        link.symlink_to(source.resolve())
    try:
        job = subprocess.run([str(helper.resolve()), link.name, '.', '-iso', '-raw', '-full'],
                             cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, errors='replace')
    finally:
        link.unlink(missing_ok=True)
    if job.returncode:
        raise RuntimeError(f'CDI conversion failed ({job.returncode})')
    # A CUE per session resets LBA to zero. A single GDI retains absolute LBAs.
    pattern = r'Track:\s*(\d+)\s+Type: (Audio|Mode[12])/\d+\s+Size:\s*(\d+)\s+LBA:\s*(\d+)'
    tracks = re.findall(pattern, job.stdout)
    counts = re.findall(r'Session \d+ has (\d+) track', job.stdout)
    if len(counts)!=sessions or not 1<=len(tracks)<=99 or sum(map(int,counts))!=len(tracks):
        raise RuntimeError('Incomplete CDI track list')
    rows = []
    sizes = []
    for expected, (number, mode, count, lba) in enumerate(tracks, 1):
        audio = mode == 'Audio'
        stride = 2352 if audio else 2048
        path = folder / (f'taudio{expected:02}.raw' if audio else f'tdata{expected:02}.iso')
        if (int(number)!=expected or not int(count) or int(lba)+int(count)>0xffffff or
                not path.is_file() or path.stat().st_size != int(count)*stride):
            raise RuntimeError(f'Incomplete CDI track {number}')
        rows.append(f'{expected} {lba} {0 if audio else 4} {stride} {path.name} 0')
        sizes.append(f'{path.name} {path.stat().st_size}')
    if all(t[1]=='Audio' for t in tracks):
        raise RuntimeError('No CDI data track')
    sheet = folder/'disc.gdi'
    sheet.write_text('\n'.join([str(len(rows)),*rows,'']),encoding='ascii')
    (folder/'sizes.txt').write_text('\n'.join(sizes),encoding='ascii')
    return sheet


if __name__ == '__main__':
    convert(*map(Path,sys.argv[1:]))
