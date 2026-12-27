"""Identify a prepared disc by the same boot executable the native runtime reads."""
from contextlib import contextmanager
import hashlib
from pathlib import Path
import struct

if __package__:
    from .dreamcast_track import _chd_backend
else:
    from dreamcast_track import _chd_backend


_REVISIONS = {
    "1a3b3633ac9f54168246f14828621b14ceceb2c0": "USA",
    "ce08aa2cab9e5b77dc7d3d7e974e5ff41e8382eb": "Japan",
    "47d0d17915bc77550b68feb6ce730a43d1b94f8c": "Europe",
}


@contextmanager
def open_game(image: Path, tools: Path):
    """Validate the boot file before reading any game resources. CDI must first be converted by the launcher."""
    suffix = image.suffix.lower()
    if suffix not in (".chd", ".gdi", ".cue") or not image.is_file():
        raise ValueError("Select an existing CHD, GDI or CUE disc image.")
    try:
        # Also resolves dcdisc in source, frozen and portable Windows installations.
        backend = _chd_backend(tools)
        from dcdisc import open_image
        from dcdisc.iso9660 import Iso9660

        if suffix == ".chd":
            if not backend:
                raise ValueError("CHD support requires libchdr.")
            disc = backend.ChdImage(str(image))
        else:
            if image.stat().st_size > 64 * 1024:
                raise ValueError("Disc descriptor is too large.")
            disc = open_image(str(image))
        with disc:
            if suffix != ".chd":
                # GdiImage and CueImage defer opening tracks until the first sector read.
                folder = image.parent.resolve()
                for track in disc.files.values():
                    path = Path(track).resolve()
                    if not path.is_relative_to(folder) or not path.is_file():
                        raise ValueError("Track files must be inside the disc folder.")
            header = disc.read_sector(disc.hd_track.lba)
            if header[0x60:0x70].rstrip(b" \0").upper() != b"1ST_READ.BIN":
                raise ValueError("No Sonic Shuffle boot file on this disc.")
            fs = Iso9660(disc)
            boot = fs.find("1ST_READ.BIN")
            if not boot or boot.is_dir or not 0 < boot.size <= 16 * 1024 * 1024:
                raise ValueError("Missing or invalid 1ST_READ.BIN.")
            digest = hashlib.sha1(fs.read(boot)).hexdigest()
            if digest not in _REVISIONS:
                raise ValueError("Unsupported Sonic Shuffle disc. Use USA MK-51060 V1.000, Europe MK-5106050 V1.000 or Japan HDR-0125 V1.001.")
            yield _REVISIONS[digest], fs
    except (OSError, ImportError, RuntimeError, IndexError, AttributeError, TypeError,
            ArithmeticError, struct.error) as error:
        raise ValueError(f"Could not read the disc image: {error}") from error


def identify(image: Path, tools: Path) -> str:
    with open_game(image, tools) as (region, _):
        return region
