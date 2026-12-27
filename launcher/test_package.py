"""Exercise desktop staging with fake clients, without running PyInstaller."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from . import package


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.output = self.work / "Release"
        self.freeze = self.enterContext(patch.object(package.subprocess, "run"))

    def stage(self, platform, *options):
        with patch.object(package.sys, "platform", platform), patch.object(
            package.sys, "argv", ["package.py", "--output", str(self.output), *map(str, options)]
        ):
            return package.main()

    def test_windows_bundle_includes_runtime_and_region_but_no_disc(self):
        exe = self.work / "sonic-shuffle-recomp.exe"
        japan = self.work / "Japanese client" / exe.name
        japan.parent.mkdir()
        exe.write_bytes(b"USA")
        japan.write_bytes(b"Japan")
        japan.with_name("sonicshuffle.toml").write_text('[game]\nregion = "Japan"\n')
        japan.with_name("private.gdi").touch()
        sdl = self.work / "SDL3.dll"
        chdr = self.work / "chdr.dll"
        sdl.touch()
        chdr.touch()
        self.assertEqual(self.stage("win32", "--game", exe, "--japan", japan, "--libchdr", chdr), 0)
        game = self.output / "game"
        self.assertEqual((game / exe.name).read_bytes(), b"USA")
        self.assertEqual((game / "Japan" / exe.name).read_bytes(), b"Japan")
        self.assertTrue((game / "Japan/sonicshuffle.toml").is_file())
        self.assertTrue((game / "Japan/SDL3.dll").is_file())
        self.assertTrue((game / "SDL3.dll").is_file())
        self.assertTrue((self.output / "tools/chdr.dll").is_file())
        self.assertFalse((game / "Europe").exists())
        self.assertFalse(any(self.output.rglob("*.gdi")))

    def test_linux_base_preserves_soname_without_windows_dependencies(self):
        exe = self.work / "sonic-shuffle-recomp"
        chdr = self.work / "libchdr.so.0"
        exe.touch()
        chdr.touch()
        self.assertEqual(self.stage("linux", "--game", exe, "--libchdr", chdr), 0)
        self.assertTrue((self.output / "tools/libchdr.so.0").is_file())
        self.assertFalse((self.output / "game/Europe").exists())

    def test_rejects_mismatched_profile_before_freezing(self):
        exe = self.work / "sonic-shuffle-recomp.exe"
        exe.touch()
        exe.with_name("sonicshuffle.toml").write_text('[game]\nregion = "Japan"\n')
        with self.assertRaises(SystemExit), patch("sys.stderr"):
            self.stage("win32", "--game", exe, "--europe", exe)
        self.freeze.assert_not_called()
        self.assertFalse(self.output.exists())
