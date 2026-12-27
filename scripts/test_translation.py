"""Check incremental compilation and SH-4 guest addresses using synthetic code."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def check(translator):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        (root / "main.bin").write_bytes(b"\x0b\x00\x09\x00")  # rts, nop
        # Save PR, nop, bsr to the final rts, nop, restore PR, rts, nop, rts, nop.
        (root / "overlay.bin").write_bytes(bytes.fromhex("224f 0900 03b0 0900 264f 0b00 0900 0b00 0900"))
        profile = root / "tiny.toml"
        profile.write_text("""[game]
id = "tiny"
title = "Synthetic"
[binary]
path = "main.bin"
load_address = 0x8c010000
link_address = 0x0c010000
entry = 0x8c010000
[[relocations]]
file = "overlay.bin"
dest = 0x8c500000
entries = [0x8c500000]
[[relocations]]
file = "overlay.bin"
dest = 0x8c500000
link_address = 0x8c500000
entries = [0x0c500000]
resume = [0x0c500002]
""")
        cmd = [translator, "game", "--config", profile, "--out-dir", root]
        subprocess.run(cmd, check=True)
        source, header = root / "tiny.cpp", root / "tiny.h"
        # Two modules share the same slot but save different return-address aliases.
        default = (root / "tiny_reloc_8c500000.cpp").read_text()
        cached = (root / "tiny_reloc_8c500000_2.cpp").read_text()
        assert "c.pr = 0x0c500008u;" in default
        assert "c.pr = 0x8c500008u;" in cached
        assert "case 0x8c500002u:" in cached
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

        profile.write_text(profile.read_text().replace("link_address = 0x8c500000",
                                                       "link_address = 0x8c600000"))
        invalid = subprocess.run(cmd, capture_output=True, text=True)
        assert invalid.returncode != 0 and "relocations.link_address" in invalid.stderr


if __name__ == "__main__":
    check(sys.argv[1])
