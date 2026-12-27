"""Check incremental compilation on a synthetic SH-4 return instruction."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def check(translator):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        (root / "main.bin").write_bytes(b"\x0b\x00\x09\x00")  # rts, nop
        profile = root / "tiny.toml"
        profile.write_text("""[game]
id = "tiny"
title = "Synthetic"
[binary]
path = "main.bin"
load_address = 0x8c010000
link_address = 0x0c010000
entry = 0x8c010000
""")
        cmd = [translator, "game", "--config", profile, "--out-dir", root]
        subprocess.run(cmd, check=True)
        source, header = root / "tiny.cpp", root / "tiny.h"
        expected = source.read_bytes()
        for path in (source, header):
            os.utime(path, (1000000000, 1000000000))
        stamps = [p.stat().st_mtime_ns for p in (source, header)]
        subprocess.run(cmd, check=True)
        assert stamps == [p.stat().st_mtime_ns for p in (source, header)]
        for broken in (expected[:-1], expected + b"x", b"!" + expected[1:]):
            source.write_bytes(broken)
            subprocess.run(cmd, check=True)
            assert source.read_bytes() == expected
            assert header.stat().st_mtime_ns == stamps[1]


if __name__ == "__main__":
    check(sys.argv[1])
