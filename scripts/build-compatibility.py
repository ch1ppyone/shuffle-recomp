"""Build a local compatibility file from a USA and one European or Japanese dump."""
import argparse
import gzip
import hashlib
from pathlib import Path
import struct
import sys
import tempfile

from bsdiff4 import core
from bsdiff4.format import unpack_control_block

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from launcher.disc_compat import _PATCHES
from launcher.disc_region import open_game


def delta(src, dst):
    if src == dst:
        return b''
    controls, diffs, extras = core.diff(src, dst)
    a = b = 0
    result = bytearray()
    for size, extra, seek in unpack_control_block(controls):
        result.extend(struct.pack('<iii', size, extra, seek))
        result.extend(diffs[a:a+size])
        result.extend(extras[b:b+extra])
        a += size
        b += extra
    if a != len(diffs) or b != len(extras) or a + b != len(dst):
        raise ValueError("Invalid BSDIFF control block")
    return result


def build(region, source, target, output):
    files = {f.path[1:].upper(): f for f in source.files()}
    targets = {f.path[1:].upper(): f for f in target.files()}
    if len(targets) != 485:
        raise ValueError("Unexpected USA file count")
    if region == "Europe":
        files["MISCDATA/MOJI.PVM"] = files["MISCDATA/MOJI1.PVM"]
    output.mkdir(parents=True, exist_ok=True)
    path = output / (region + ".sscompat")
    with tempfile.TemporaryDirectory(dir=output) as temp:
        candidate = Path(temp) / path.name
        with candidate.open("wb") as raw, gzip.GzipFile(
            filename="", fileobj=raw, mode="wb", mtime=0, compresslevel=6
        ) as out:
            out.write(b"SSGDI01\n")

            def entry(lba, src, dest_lba, dst):
                diff = delta(src, dst)
                out.write(struct.pack("<5i", lba, len(src), dest_lba, len(dst), len(diff)))
                out.write(hashlib.sha256(dst).digest())
                out.write(diff)

            entry(45000, source.image.read_sectors(45000, 36),
                  45000, target.image.read_sectors(45000, 36))
            for name, file in sorted(targets.items(), key=lambda item: item[1].lba):
                original = files[name]
                entry(original.lba, source.read(original), file.lba, target.read(file))
        digest = hashlib.sha256(candidate.read_bytes()).hexdigest()
        if digest != _PATCHES[region]:
            raise ValueError(f"{region} output {digest} differs from the launcher reference")
        candidate.replace(path)
        print(digest, path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("usa", type=Path)
    parser.add_argument("regional", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "launcher/assets/Compatibility")
    args = parser.parse_args()
    with open_game(args.usa, ROOT / "tools") as (base, target):
        if base != "USA":
            parser.error("First image must be USA MK-51060 V1.000")
        with open_game(args.regional, ROOT / "tools") as (region, source):
            if region not in _PATCHES:
                parser.error("Expected a European or Japanese source disc")
            build(region, source, target, args.output)
