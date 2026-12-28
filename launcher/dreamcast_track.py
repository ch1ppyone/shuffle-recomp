"""Find and verify the raw GD-ROM track for a regional Dreamcast translation patch."""
from __future__ import annotations

import hashlib
import os
import shlex
import shutil
import subprocess
import sys
from concurrent.futures import CancelledError
from pathlib import Path

TRACK_BYTES = 1_185_760_800
TRACK_REGIONS = {
    "4f1f29cd8a3a1de848ae2beb87a1083e7cdb689dfd6ce962b45790c5895bde45": "USA",
    "2b46fdf41e607fcc9c9ecdf1265796a10f5038066dcb37dee95bb14661543b6e": "Europe",
    "51b3f697982aa1003c5e352de10f77b6af79113b6c7889d85d0caeee08da80cf": "Japan",
}
WRONG_DISC = ("Expected Sonic Shuffle USA MK-51060 V1.000, Europe MK-5106050 V1.000 or "
              "Japan HDR-0125 V1.001, raw track 3 (2352 bytes per sector).")


def _gdi_track(image: Path) -> Path:
    if image.stat().st_size > 64 * 1024:
        raise ValueError("Invalid GDI descriptor.")
    rows = [s.strip() for s in image.read_text(encoding="utf-8-sig").splitlines() if s.strip()]
    if len(rows) != 4 or rows[0] != "3":
        raise ValueError(WRONG_DISC)
    # Only track 3 is needed. Never open other paths from the descriptor.
    row = rows[3]
    if "\\" in row or ":" in row:
        raise ValueError("Invalid GDI track path.")
    fields = shlex.split(row)
    if fields[:4] != ["3", "45000", "4", "2352"] or len(fields) != 6 or fields[5] != "0":
        raise ValueError(WRONG_DISC)
    name = Path(fields[4])
    if not name.name or name.is_absolute() or ".." in name.parts:
        raise ValueError("Invalid GDI track path.")
    root = image.parent.resolve()
    track = (root / name).resolve()
    if not track.is_relative_to(root):
        raise ValueError("GDI track is outside the disc folder.")
    return track


def _chd_backend(tools: Path):
    # The installer can bundle dcdisc with PyInstaller or ship tools/dcdisc/*.py.
    source = Path(__file__).resolve().parents[1] / "dreamcomp/engine/tools/dcdisc"
    root = next((p for p in (tools, tools / "dcdisc") if (p / "dcdisc/__init__.py").is_file()), source)
    sys.path.insert(0, str(root))
    try:
        from dcdisc import chd
    except ModuleNotFoundError as error:
        if error.name != "dcdisc":
            raise
        return None
    finally:
        sys.path.remove(str(root))

    libraries = ("libchdr.dylib", "libchdr.0.dylib", "libchdr.0.3.dylib",
                 "libchdr.so.0", "libchdr.so", "chdr.dll", "libchdr.dll")
    lib = next((tools / name for name in libraries if (tools / name).is_file()), None)
    if lib and "DCDISC_LIBCHDR" not in os.environ:
        os.environ["DCDISC_LIBCHDR"] = str(lib)
        try:
            return chd if chd.load_libchdr() else None
        finally:
            os.environ.pop("DCDISC_LIBCHDR", None)
    return chd if chd.load_libchdr() else None


def _extract_gdi(image: Path, work: Path, tools: Path, cancelled) -> Path:
    bundled = tools / ("chdman.exe" if os.name == "nt" else "chdman")
    helper = bundled.resolve() if bundled.is_file() else os.getenv("DCDISC_CHDMAN") or shutil.which("chdman")
    if not helper:
        raise RuntimeError("CHD support needs libchdr or chdman. You can also select a GDI or track03.bin.")
    output = work / "disc.gdi"
    with subprocess.Popen([helper, "extractcd", "-i", image.resolve(), "-o", output.resolve()],
                          cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as job:
        while job.poll() is None:
            if cancelled():
                job.kill()
                raise CancelledError
            try:
                job.wait(timeout=0.1)
            except subprocess.TimeoutExpired:
                continue
        if job.returncode:
            raise RuntimeError("chdman could not extract the CHD.")
    return _gdi_track(output)


def get_track(image: Path, work: Path, tools: Path, progress, cancelled) -> tuple[Path, str]:
    """Return the raw track and its region, verified in a single pass."""
    if cancelled():
        raise CancelledError
    progress(0)
    if not image.is_file():
        raise FileNotFoundError(image)
    suffix = image.suffix.lower()
    chd = None
    if suffix == ".chd":
        chd = _chd_backend(tools)
        track = work / "track03.bin" if chd else _extract_gdi(image, work, tools, cancelled)
    elif suffix == ".gdi":
        track = _gdi_track(image)
    elif suffix == ".bin":
        track = image.resolve()
    else:
        raise ValueError("Select the original CHD, GDI or raw track03.bin.")

    def verify(chunks, output=None):
        digest = hashlib.sha256()
        size = last = 0
        for data in chunks:
            if cancelled():
                raise CancelledError
            if output is not None:
                output.write(data)
            digest.update(data)
            size += len(data)
            percent = min(54, size * 55 // TRACK_BYTES)
            if percent != last:
                progress(percent)
                last = percent
        if cancelled():
            raise CancelledError
        region = TRACK_REGIONS.get(digest.hexdigest())
        if size != TRACK_BYTES or not region:
            raise ValueError(WRONG_DISC)
        return region

    if chd:
        with chd.ChdImage(str(image)) as disc:
            raw = disc.hd_track
            if ((raw.number, raw.lba, raw.sector_size) != (3, 45000, 2352)
                    or raw.sectors * raw.sector_size != TRACK_BYTES):
                raise ValueError(WRONG_DISC)
            with track.open("xb", buffering=1024 * 1024) as output:
                region = verify(disc.iter_track_raw(raw), output)
    else:
        if not track.is_file() or track.stat().st_size != TRACK_BYTES:
            raise ValueError(WRONG_DISC)
        with track.open("rb") as stream:
            region = verify(iter(lambda: stream.read(1024 * 1024), b""))
    progress(55)
    return track, region
