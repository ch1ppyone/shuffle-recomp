"""Prepare only the resources selected in the native NTSC title menu."""
from pathlib import Path
import shutil

if __package__:
    from .disc_region import open_game
    from .ntsc_art import add_language
else:
    from disc_region import open_game
    from ntsc_art import add_language


def selected(marker: Path, region: str) -> bool:
    # Existing USA installations already start in Russian when the pack is on.
    try:
        return marker.read_bytes().strip() == b'1'
    except FileNotFoundError:
        return region == 'USA'


def mount_menu(image, tools, resources, region, russian, mount):
    with open_game(image, tools) as (detected, fs):
        if detected != region:
            raise ValueError('The disc has changed. Prepare it again.')
        entry = fs.find('MISCDATA/TITLE.MDL')
        if not entry or entry.size != (1656832 if region == 'USA' else 1724416):
            raise ValueError('Invalid title menu on the selected disc.')
        misc = mount / 'MISCDATA'
        misc.mkdir(parents=True)
        (misc / 'TITLE.MDL').write_bytes(add_language(fs.read(entry), resources, region, bool(russian)))
        if region == 'Japan' and russian:
            if __package__:
                from .jp_text import prepare_text
            else:
                from jp_text import prepare_text
            shutil.copyfile(russian / 'Files/MISCDATA/KANJ.BIN', misc / 'KANJ.BIN')
            prepare_text(fs, resources / 'Japan', mount, russian)
