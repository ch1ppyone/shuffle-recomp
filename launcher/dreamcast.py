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
        'Sonic-Shuffle-USA-RU-alpha4.3.2-track3.xdelta', 23_762_024,
        'e681ac20ea421863bf9722247dc5a40f48cb00d4effb979c1c21bd06027603a9',
        'ab0028c1379ad6cf6bd06bad58473cda204d466d3952dc37f065e926f353af33',
    ),
    'Europe': Translation(
        'Sonic-Shuffle-Europe-RU-alpha4.3.2-track3.xdelta', 23_878_712,
        '9b930a4161987031c357697f0f8dabf845ffea05f283efdef78883062e8a20b0',
        '2a1ad9f2f167cd4f8fbb41c9d0e8a16483481975d650c6e01b703bf0c97107ba',
    ),
    'Japan': Translation(
        'Sonic-Shuffle-Japan-RU-alpha4.3.2-track3.xdelta', 39_407_869,
        '25af8e6064e74dc100dac4e03963c78cc3eceefd3ce5613ce92f1c174cb5baea',
        'b5b5d200482a427bb2874bed602691a20af4eb9c1ec40d25d8d74a264a1a33a5',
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
