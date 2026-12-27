import os
import stat
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path


SCRIPT = Path(__file__).with_name("make-release-archive.py")


class ReleaseArchiveTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.package = self.root / "Game.app"
        self.package.mkdir()
        (self.package / "launcher").write_bytes(b"game")

    def archive(self, output, success=False):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.package), "--output", str(output)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode == 0, success, result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_rejects_private_data_before_overwriting(self):
        output = self.root / "game.zip"
        output.write_bytes(b"old")
        for name in ("disc.CHD", "track02.raw", "game.sav", "game.sav.resume", "online.sqlite3-wal",
                     "release.keystore", "certificate.PEM", "signing.key"):
            with self.subTest(name=name):
                path = self.package / name
                path.touch()
                self.archive(output)
                self.assertEqual(output.read_bytes(), b"old")
                path.unlink()

    def test_rejects_nested_output(self):
        output = self.package / "dist" / "game.tar.gz"
        self.archive(output)
        self.assertFalse(output.parent.exists())

    @unittest.skipIf(os.name == "nt", "symlinks require Windows developer mode")
    def test_rejects_invalid_links(self):
        (self.root / "external").write_bytes(b"outside")
        link = self.package / "alias"
        for target in ("../external", "../Game.app/launcher", ".", "missing", "alias",
                       self.package / "launcher"):
            with self.subTest(target=target):
                link.symlink_to(target)
                for suffix in (".zip", ".tar.gz"):
                    output = self.root / ("game" + suffix)
                    self.archive(output)
                    self.assertFalse(output.exists())
                link.unlink()

    def test_rejects_output_linked_to_game(self):
        output = self.root / "game.zip"
        launcher = self.package / "launcher"
        os.link(launcher, output)
        self.archive(output)
        self.assertEqual(launcher.read_bytes(), b"game")

    @unittest.skipIf(os.name == "nt", "symlinks require Windows developer mode")
    def test_preserves_internal_framework_links(self):
        versions = self.package / "Versions"
        (versions / "A").mkdir(parents=True)
        (versions / "Current").symlink_to("A", target_is_directory=True)
        name = "Game.app/Versions/Current"
        output = self.root / "game.zip"
        self.archive(output, success=True)
        with zipfile.ZipFile(output) as archive:
            self.assertTrue(stat.S_ISLNK(archive.getinfo(name).external_attr >> 16))
            self.assertEqual(archive.read(name), b"A")
            self.assertEqual(archive.read("Game.app/launcher"), b"game")
        output = self.root / "game.tar.gz"
        self.archive(output, success=True)
        with tarfile.open(output) as archive:
            self.assertTrue(archive.getmember(name).issym())
            self.assertEqual(archive.getmember(name).linkname, "A")
            self.assertEqual(archive.extractfile("Game.app/launcher").read(), b"game")
