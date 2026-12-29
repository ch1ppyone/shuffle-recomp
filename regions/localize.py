"""Instrument the regional language menu and staff roll."""
from pathlib import Path
import sys


def localize(region, source, output):
    if source.stem == "sonicshuffle_reloc_8c500000_8":
        from credits_hook import instrument
        text = instrument(source.read_text(encoding="utf-8"), region)
    elif source.name == "sonicshuffle.cpp":
        if region == "Europe":
            from Europe.font import patch
        else:
            from Japan.font import patch
        text = patch(source.read_text(encoding="utf-8"))
    elif region == "Europe":
        from Europe.menu import instrument
        text = instrument(source.read_text(encoding="utf-8"))
    else:
        from Japan.menu import instrument
        text = instrument(source.read_text(encoding="utf-8"), region)
    output.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    localize(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]))
