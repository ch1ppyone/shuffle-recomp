"""Build the common VS data layout from a verified local disc, without changing it."""
import gzip
import hashlib
import os
from pathlib import Path
import struct
import tempfile

if __package__:
    from .disc_region import open_game
else:
    from disc_region import open_game


_PATCHES = {
    'Europe': '82ab820bc4ee32171dff9a3a33eda8bd18b1df644519d769c5b5f2000e4fea7b',
    'Japan': 'c7575e48a07bfc9b90fb5d06af547e3f6239252198c5291275db2652ae9ebe6c',
}
_TRACK_SHA = 'dae68527219e6686a79d87b7ed3ce65c5be01c7d0be214aab66eaf5bed23dbfd'
_TRACKS = {'t1.bin': 9396*2048, 't2.raw': 526*2352, 't3.bin': 504150*2048}
_GDI = b'3\n1 0 4 2048 t1.bin 0\n2 9546 0 2352 t2.raw 0\n3 45000 4 2048 t3.bin 0\n'
_BASE = 45000


def _apply(source, patch, size):
    """Interleaved BSDIFF records. A seek may move before the first source byte."""
    if not patch:
        if len(source) != size:
            raise ValueError('Missing compatibility patch.')
        return source
    result = bytearray()
    pos = offset = 0
    while pos < len(patch):
        diff, extra, seek = struct.unpack_from('<iii', patch, pos)
        pos += 12
        if min(diff, extra) < 0 or pos + diff + extra > len(patch) or len(result)+diff+extra > size:
            raise ValueError('Invalid compatibility record.')
        block = bytearray(patch[pos:pos+diff])
        for i in range(max(0, -offset), min(diff, len(source)-offset)):
            block[i] = (block[i] + source[offset+i]) & 255
        result.extend(block)
        result.extend(patch[pos+diff:pos+diff+extra])
        offset += diff + seek
        pos += diff + extra
    if len(result) != size:
        raise ValueError('Incomplete compatibility record.')
    return result


def _reserve_track(target, size):
    """Set the logical length without allocating empty ranges where supported."""
    if os.name == 'nt':
        import ctypes
        import msvcrt

        # NTFS needs FSCTL_SET_SPARSE before extending a new file. Other
        # filesystems may decline the request and store the full track.
        handle = ctypes.c_void_p(msvcrt.get_osfhandle(target.fileno()))
        returned = ctypes.c_uint32()
        ctypes.windll.kernel32.DeviceIoControl(
            handle, 0x900C4, None, 0, None, 0, ctypes.byref(returned), None)
    target.truncate(size)


def _write_track(disc, recipe, target, progress):
    # Keep untouched sectors sparse. The game observes both the filenames and
    # the sector addresses, including the first 36 sectors of the disc header.
    _reserve_track(target, _TRACKS['t3.bin'])
    with gzip.GzipFile(fileobj=recipe) as stream:
        if stream.read(8) != b'SSGDI01\n':
            raise ValueError('Unknown compatibility format.')
        for i in range(486):
            lba, length, dest, size, delta = struct.unpack('<5i', stream.read(20))
            expected = stream.read(32)
            raw = disc.read_sectors(lba, (length+2047)//2048)[:length]
            if len(raw) != length:
                raise ValueError(f'Incomplete data at disc sector {lba}.')
            data = _apply(raw, stream.read(delta), size)
            if hashlib.sha256(data).digest() != expected:
                raise ValueError(f'Disc data at sector {lba} does not match the supported revision.')
            target.seek((dest-_BASE)*2048)
            target.write(data)
            if i % 20 == 0:
                progress(f'Preparing mods and online play… {i*100//486}%')
        if stream.read(1):
            raise ValueError('Extra compatibility records.')


def _verified(path):
    with path.open('rb') as f:
        digest = hashlib.sha256()
        while chunk := f.read(1024*1024):
            digest.update(chunk)
    return digest.hexdigest() == _TRACK_SHA


def _stamp(folder):
    # Validate the expensive data hash on the preparation thread. Launch and
    # reconnect can then reject a changed track without blocking the Qt loop.
    stamp = []
    for name, size in _TRACKS.items():
        file = folder/name
        info = file.stat()
        if file.is_symlink() or not file.is_file() or info.st_size != size:
            return None
        stamp.append([info.st_ino, info.st_mtime_ns, info.st_ctime_ns])
    sheet = folder/'runtime.gdi'
    if sheet.is_symlink() or sheet.stat().st_size != len(_GDI) or sheet.read_bytes() != _GDI:
        return None
    return repr(stamp)


def _folder(cache, region):
    if region not in _PATCHES:
        raise ValueError('Unknown disc revision.')
    folder = cache/('vs-'+region)
    if folder.is_symlink():
        raise ValueError('Invalid compatibility cache.')
    return folder


def runtime_image(cache, manifest):
    folder = _folder(cache, manifest['region'])
    stamp = manifest.get('compatibility')
    if not stamp or stamp != _stamp(folder):
        raise ValueError('Game data changed. Prepare the disc again before launching mods or online play.')
    return folder/'runtime.gdi'


def prepare(image, region, tools, assets, cache, progress, *, rebuild=False, fingerprint=''):
    folder = _folder(cache, region)
    folder.mkdir(parents=True, exist_ok=True)
    if not rebuild:
        try:
            stamp = _stamp(folder)
            origin = folder/'source.txt'
            if (stamp and origin.is_file() and not origin.is_symlink() and origin.stat().st_size <= 64
                    and origin.read_bytes() == fingerprint.encode('ascii') and _verified(folder/'t3.bin')):
                return stamp
        except FileNotFoundError:
            pass
    with (assets/'Compatibility'/(region+'.sscompat')).open('rb') as recipe:
        if hashlib.sha256(recipe.read()).hexdigest() != _PATCHES[region]:
            raise ValueError('Invalid compatibility data. Reinstall the launcher.')
        recipe.seek(0)
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            stage = Path(tmp)
            with open_game(image, tools) as (detected, fs):
                if detected != region:
                    raise ValueError('The selected disc has changed.')
                with (stage/'t3.bin').open('xb') as target:
                    _write_track(fs.image, recipe, target, progress)
            if not _verified(stage/'t3.bin'):
                raise ValueError('Compatibility data failed verification.')
            # The two low-density tracks only supply the original track geometry.
            for name in ('t1.bin', 't2.raw'):
                with (stage/name).open('xb') as f:
                    _reserve_track(f, _TRACKS[name])
            (stage/'runtime.gdi').write_bytes(_GDI)
            (stage/'source.txt').write_bytes(fingerprint.encode('ascii'))
            for name in (*_TRACKS, 'runtime.gdi', 'source.txt'):
                os.replace(stage/name, folder/name)
    return _stamp(folder)
