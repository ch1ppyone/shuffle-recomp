"""Disc detection with synthetic files only, no retail data."""
import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pycdlib

from launcher import disc_region


class RegionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "Диск"
        self.folder.mkdir()
        self.tools = self.folder / "tools"

    def test_prepared_gdi_and_cue_use_boot_content(self):
        boot = b"synthetic disc boot file"
        iso = pycdlib.PyCdlib()
        iso.new()
        iso.add_fp(io.BytesIO(boot), len(boot), "/1ST_READ.BIN;1")
        track = self.folder / "data track.iso"
        iso.write(str(track))
        iso.close()
        with track.open("r+b") as output:
            output.seek(0x60)
            output.write(b"1ST_READ.BIN    ")
        for name, sheet in (
            ("USA.gdi", '1\n1 45000 4 2048 "data track.iso" 0\n'),
            ("USA.cue", 'FILE "data track.iso" BINARY\n TRACK 01 MODE1/2048\n INDEX 01 00:00:00\n'),
        ):
            with self.subTest(name=name):
                image = self.folder / name
                image.write_text(sheet)
                with self.assertRaisesRegex(ValueError, "Unsupported"):
                    disc_region.identify(image, self.tools)
                with patch.dict(disc_region._REVISIONS, {hashlib.sha1(boot).hexdigest(): "Europe"}):
                    self.assertEqual(disc_region.identify(image, self.tools), "Europe")

    def test_track_paths_may_not_escape(self):
        (self.folder.parent / "other.bin").write_bytes(bytes(2352))
        for name, sheet in (
            ("disc.gdi", "1\n1 45000 4 2352 ../other.bin 0\n"),
            ("disc.cue", 'FILE "../other.bin" BINARY\n TRACK 01 MODE1/2352\n'),
        ):
            with self.subTest(name=name):
                image = self.folder / name
                image.write_text(sheet)
                with self.assertRaisesRegex(ValueError, "inside the disc folder"):
                    disc_region.identify(image, self.tools)

    def test_unreadable_images(self):
        for name, data in (
            ("missing.chd", None), ("bad.chd", b"MComprHD"),
            ("bad.cue", b"TRACK 01 AUDIO"), ("bad.gdi", b"1\n1 0 4 2048 missing.iso 0"),
            ("unprepared.cdi", b"not converted"),
        ):
            with self.subTest(name=name):
                image = self.folder / name
                if data:
                    image.write_bytes(data)
                with self.assertRaises(ValueError):
                    disc_region.identify(image, self.tools)

    def test_synthetic_chd_is_not_a_supported_game(self):
        fixture = Path(__file__).resolve().parents[1] / "dreamcomp/engine/tools/dcdisc/tests/fixtures/synthetic.chd"
        with self.assertRaisesRegex(ValueError, "Unsupported Sonic Shuffle|requires libchdr"):
            disc_region.identify(fixture, self.tools)
