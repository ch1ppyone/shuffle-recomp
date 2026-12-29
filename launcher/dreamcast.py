"""Export a separate Dreamcast CDI from a verified original disc and its regional RU delta."""
from concurrent.futures import CancelledError
import hashlib
import os
from pathlib import Path
from typing import NamedTuple
import shutil
import subprocess
import sys
import tempfile

if __package__:
    from .dreamcast_track import get_track
else:
    from dreamcast_track import get_track


class Translation(NamedTuple):
    name: str
    size: int
    sha256: str
    cdi_sha256: str


PATCHES = {
    'USA': Translation(
        'Sonic-Shuffle-USA-RU-1.0-track3.xdelta', 23_644_301,
        '523364240cbabebec841bbc46ad365f9558564bbe3264b543632a4a81b682a87',
        '52428ee45d18459d50bca64bd228bea2c6ca03d4d5114a17b5d042bb1c65a9f3',
    ),
    'Europe': Translation(
        'Sonic-Shuffle-Europe-RU-1.0-track3.xdelta', 24_145_331,
        'db351821fd532a4f6ab7ee8e0ccb1377b3bf70e44b670af91eaf571b1e5e329b',
        'b65384a63291e422255a51374cbb4b9a3128e4868dfd2d3c54d62abd75c0ecdc',
    ),
    'Japan': Translation(
        'Sonic-Shuffle-Japan-RU-1.0-track3.xdelta', 39_676_024,
        '5c22cedd97390a3e513a3f173e441ff23b446f8bf2d1ffa8a6dc9a1caa69c287',
        '10fbdfd8a6d4f4d1abd5439d42fab6f9463d2e36b02aaf7b355f34a024c5e31e',
    ),
}
CDI_BYTES = 409_440_951


def decoder(tools):
    exe = 'xdelta3.exe' if os.name == 'nt' else 'xdelta3'
    candidates = [tools / exe]
    if sys.platform == 'darwin':
        candidates.extend([Path('/opt/homebrew/bin/xdelta3'), Path('/usr/local/bin/xdelta3')])
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    if found := shutil.which(exe):
        return found
    raise FileNotFoundError('Install xdelta3 with LZMA support to export a Dreamcast CDI.')


def export_cdi(image, patch, output, tools, progress, cancelled):
    if output.suffix.lower() != '.cdi' or output.exists() or output.is_symlink():
        raise ValueError('Choose a new .cdi filename. Existing images are never overwritten.')
    exe = decoder(tools)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.shuffle-') as tmp:
        work = Path(tmp)
        track, region = get_track(image, work, tools, progress, cancelled)
        expected = PATCHES[region]
        if patch is None:
            patch = tools / expected.name
        if not patch.is_file() or patch.stat().st_size != expected.size:
            raise ValueError(f'Missing or damaged patch for {region}. Use {expected.name}.')
        with patch.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != expected.sha256:
                raise ValueError(f'Wrong or damaged patch for {region}. Use {expected.name}.')
        if cancelled():
            raise CancelledError
        result = work / 'translated.cdi'
        env = os.environ.copy()
        env.pop('XDELTA', None)
        args = [exe, '-d', '-D', '-R', '-s', str(track), str(patch.resolve()), str(result)]
        with subprocess.Popen(args, stdin=subprocess.DEVNULL, env=env,
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as proc:
            try:
                while proc.poll() is None:
                    if cancelled():
                        raise CancelledError
                    if result.exists():
                        progress(55 + min(34, 34 * result.stat().st_size // CDI_BYTES))
                    try:
                        proc.wait(timeout=0.15)
                    except subprocess.TimeoutExpired:
                        pass
            finally:
                if proc.poll() is None:
                    proc.kill()
        if proc.returncode or not result.is_file() or result.stat().st_size != CDI_BYTES:
            raise ValueError('CDI export failed. Check free space and xdelta3 LZMA support.')
        progress(90)
        with result.open('rb') as src:
            if hashlib.file_digest(src, 'sha256').hexdigest() != expected.cdi_sha256:
                raise ValueError('CDI verification failed. No image was exported.')
        if cancelled():
            raise CancelledError
        # A link publishes atomically without replacing a file created while exporting.
        try:
            os.link(result, output)
        except FileExistsError:
            raise
        except OSError:
            # FAT and exFAT cannot create hard links.
            with result.open('rb') as src, output.open('xb') as dst:
                try:
                    shutil.copyfileobj(src, dst, 1024 * 1024)
                    dst.flush()
                except OSError:
                    dst.close()
                    output.unlink()
                    raise
    progress(100)
    return output
