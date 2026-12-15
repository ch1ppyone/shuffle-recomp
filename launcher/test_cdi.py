"""Run from the repository root with python3 -m unittest launcher.test_cdi."""
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from launcher import launcher

Model = launcher.LauncherModel


def synthetic_cdi(version=0x80000004):
    # One session, one four-sector Mode 1 track, following third_party/cdirip/cdi.c.
    data = bytes(4 * 2048)
    mark = bytes.fromhex("000001000000ffffffff")
    header = (struct.pack("<HH", 1, 1) + bytes(4) + mark * 2 + bytes(34)
              + struct.pack("<I", 4) + bytes(6) + struct.pack("<I", 1)
              + bytes(16) + struct.pack("<I", 4) + bytes(20 + 29 + 12))
    if version != 0x80000004:
        header += bytes(10)
    offset = len(header) + 8 if version == 0x80000006 else len(data)
    return data + header + struct.pack("<II", version, offset)


class Conversion(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "sample.cdi"
        self.source.write_bytes(synthetic_cdi())
        data = patch.object(launcher, "data_dir", return_value=self.root)
        data.start()
        self.addCleanup(data.stop)

    def test_trailer(self):
        for version in (0x80000004, 0x80000005, 0x80000006):
            self.source.write_bytes(synthetic_cdi(version))
            self.assertTrue(Model.validate_image(self.source)[0])
        self.source.write_bytes(b"CDI" + bytes(80))
        self.assertFalse(Model.validate_image(self.source)[0])

    def test_native_converter_and_cache(self):
        helper = Model.cdirip() or launcher.app_dir() / ".deps/cdirip/cdirip"
        if not helper.is_file():
            self.skipTest("build cdirip first")
        with patch.object(Model, "cdirip", return_value=helper):
            result = Model.prepare_image(self.source)
            self.assertEqual(result, Model.prepared_for(self.source))
            cue = Path(result["prepared_path"])
            track, = Model._track_files(cue, cue.read_text())
            self.assertEqual(track.stat().st_size, 8192)
            track.write_bytes(b"")
            self.assertIsNone(Model.prepared_for(self.source))
            self.assertNotEqual(result["cache_dir"], Model.prepare_image(self.source)["cache_dir"])

    def test_multisession_track_addresses(self):
        helper = Model.cdirip() or launcher.app_dir() / ".deps/cdirip/cdirip"
        if not helper.is_file():
            self.skipTest("build cdirip first")
        first = synthetic_cdi()[8192 + 4:-8]
        second = bytearray(first)
        struct.pack_into("<I", second, 84, 45000)
        data = bytes(8 * 2048)
        self.source.write_bytes(data + struct.pack("<HH", 2, 1) + first
                                + struct.pack("<H", 1) + second
                                + struct.pack("<II", 0x80000004, len(data)))
        with patch.object(Model, "cdirip", return_value=helper):
            gdi = Path(Model.prepare_image(self.source)["prepared_path"])
            lines = gdi.read_text().splitlines()
            self.assertEqual(lines[0], "2")
            self.assertEqual([int(line.split()[1]) for line in lines[1:]], [0, 45000])

    def test_partial_conversion(self):
        for code, length in ((1, 2352), (0, 0), (0, 47)):
            def convert(cmd, **kwargs):
                cache = Path(kwargs["cwd"])
                (cache / "tdisc.cue").write_text("FILE a.bin BINARY\n TRACK 01 MODE1/2352\n INDEX 01 00:00:00\n")
                if length:
                    (cache / "a.bin").write_bytes(bytes(length))
                return subprocess.CompletedProcess(cmd, code, stdout="incomplete")

            with patch.object(Model, "cdirip", return_value=Path("cdirip")), \
                    patch.object(subprocess, "run", side_effect=convert):
                with self.assertRaises(RuntimeError):
                    Model.prepare_image(self.source)
                self.assertIsNone(Model.prepared_for(self.source))
                self.assertFalse(list((self.root / "images").iterdir()))
