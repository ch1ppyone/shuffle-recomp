"""Export a separate Dreamcast CDI from a verified USA disc and the RU delta."""
from concurrent.futures import CancelledError
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

if __package__:
    from .dreamcast_track import get_track
else:
    from dreamcast_track import get_track

PATCH = 'Sonic-Shuffle-USA-RU-alpha4.3.2-track3.xdelta'
PATCH_SHA256 = 'e681ac20ea421863bf9722247dc5a40f48cb00d4effb979c1c21bd06027603a9'
CDI_SHA256 = 'ab0028c1379ad6cf6bd06bad58473cda204d466d3952dc37f065e926f353af33'
CDI_BYTES = 409440951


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
    if patch.stat().st_size != 23762024 or hashlib.sha256(patch.read_bytes()).hexdigest() != PATCH_SHA256:
        raise ValueError(f'Wrong or damaged patch. Select {PATCH}.')
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.shuffle-') as tmp:
        work = Path(tmp)
        track = get_track(image, work, tools, progress, cancelled)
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
            if hashlib.file_digest(src, 'sha256').hexdigest() != CDI_SHA256:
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
