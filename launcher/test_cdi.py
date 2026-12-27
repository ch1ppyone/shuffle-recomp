"""Run from the repository root with python3 -m unittest launcher.test_cdi."""
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
import zipfile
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
        # This small DiscJuggler fixture has a track table but no retail boot program.
        self.enterContext(patch.object(launcher, "identify", return_value="USA"))
        data = patch.object(launcher, "data_dir", return_value=self.root)
        data.start()
        self.addCleanup(data.stop)

    def test_trailer(self):
        for version in (0x80000004, 0x80000005, 0x80000006):
            self.source.write_bytes(synthetic_cdi(version))
            self.assertTrue(Model.validate_image(self.source)[0])
        self.source.write_bytes(b"CDI" + bytes(80))
        self.assertFalse(Model.validate_image(self.source)[0])

    def test_bad_settings_and_manifest(self):
        for bad in ("null", "[]", "123", '"old"', "{"):
            launcher.settings_file().write_text(bad)
            Model.manifest_path().write_text(bad)
            self.assertEqual(Model.load_manifest(), {})
            self.assertEqual(Model().deadzone, 20)
        launcher.settings_file().write_text('{"slot": 7, "volume": null, "bindings": [], "music": 35}')
        settings = Model().data
        self.assertNotIn("slot", settings)
        self.assertNotIn("volume", settings)
        self.assertEqual(settings["music"], 35)

    def test_interrupted_settings_write_preserves_previous_file(self):
        model = Model()
        model.save_settings("first", {"music": 35})
        with patch.object(Path, "replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                model.save_settings("second", {"music": 77})
        data = Model().data
        self.assertEqual((data["disc"], data["music"]), ("first", 35))

    def test_bad_mod_paths_do_not_discard_valid_settings(self):
        launcher.settings_file().write_text(
            '{"station_folder": ["old"], "russian_folder": 5, "city_folder": "bad\\u0000path", '
            '"upscale_folder": {}, "characters_folder": "Heroes", "slot": 2}'
        )
        data = Model().data
        self.assertEqual((data['characters_folder'], data['slot']), ('Heroes', 2))
        for key in ('station_folder', 'russian_folder', 'city_folder', 'upscale_folder'):
            self.assertNotIn(key, data)

    def test_zip_tracks_survive_switching_images(self):
        image = self.root / 'Japanese dump.zip'
        with zipfile.ZipFile(image, 'w') as archive:
            archive.writestr('game.gdi', '1\n1 45000 4 2048 track.bin 0\n')
            archive.writestr('track.bin', bytes(2048))
        with patch.object(launcher, 'identify', return_value='Japan'):
            jp = Model.prepare_image(image)
        self.assertEqual(jp['region'], 'Japan')
        self.assertEqual(Path(jp['prepared_path']).name, 'disc.gdi')
        second = self.root / 'disc.chd'
        second.write_bytes(b'MComprHD' + bytes(7) + b'\5')
        self.assertEqual(Model.prepare_image(second)['region'], 'USA')
        with patch.object(launcher, 'unpack_gdi', side_effect=AssertionError):
            self.assertEqual(Model.prepare_image(image), jp)
        (Path(jp['cache_dir']) / 'track01.bin').unlink()
        self.assertIsNone(Model.prepared_for(image))

    def test_rebuild_keeps_working_disc_until_success(self):
        helper = Model.cdirip() or launcher.app_dir() / ".deps/cdirip/cdirip"
        if not helper.is_file():
            self.skipTest("build cdirip first")
        with patch.object(Model, "cdirip", return_value=helper):
            old = Model.prepare_image(self.source)
            with patch.object(Model, "cdirip", return_value=None):
                self.assertEqual(Model.prepare_image(self.source), old)
                with self.assertRaises(FileNotFoundError):
                    Model.prepare_image(self.source, rebuild=True)
            with patch.object(Model, "save_manifest", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    Model.prepare_image(self.source, rebuild=True)
            self.assertEqual(Model.prepared_for(self.source), old)
            self.assertEqual(list(Model.image_cache().iterdir()), [Path(old["cache_dir"])])
            new = Model.prepare_image(self.source, rebuild=True)
            self.assertNotEqual(new["cache_dir"], old["cache_dir"])
            self.assertFalse(Path(old["cache_dir"]).exists())
            self.assertEqual(Model.prepared_for(self.source), new)

    def test_unrelated_folder_is_never_a_cache(self):
        helper = Model.cdirip() or launcher.app_dir() / ".deps/cdirip/cdirip"
        if not helper.is_file():
            self.skipTest("build cdirip first")
        with patch.object(Model, "cdirip", return_value=helper):
            result = Model.prepare_image(self.source)
            other = Model.image_cache() / "mine"
            other.mkdir()
            keep = other / "save.dat"
            keep.write_bytes(b"keep")
            Model.save_manifest(dict(result, cache_dir=str(other)))
            self.assertIsNone(Model.prepared_for(self.source))
            Model.prepare_image(self.source, rebuild=True)
            self.assertEqual(keep.read_bytes(), b"keep")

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

    def test_invalid_track_returns_failure_without_a_dialog(self):
        helper = Model.cdirip()
        if not helper:
            self.skipTest("build cdirip first")
        damaged = bytearray(synthetic_cdi())
        damaged[4 * 2048 + 8] ^= 1  # invalidate the first track marker
        self.source.write_bytes(damaged)
        job = subprocess.run(
            [str(helper.resolve()), self.source.name, ".", "-iso", "-raw", "-full"],
            cwd=self.root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, timeout=15,
        )
        self.assertNotEqual(job.returncode, 0)
        self.assertIn(b"Could not find the track start mark", job.stdout)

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
                self.assertFalse(list(Model.image_cache().iterdir()))
