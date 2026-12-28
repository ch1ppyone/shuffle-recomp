"""Small synthetic fixtures for the Dreamcast translation's raw-track reader."""
from concurrent.futures import CancelledError
from contextlib import nullcontext
import hashlib
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from launcher import dreamcast_track as tracks


class TrackTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.work = self.root / "work"
        self.work.mkdir()
        disc = self.root / "Мой диск"
        disc.mkdir()
        self.gdi = disc / "USA.gdi"
        self.raw = disc / "track 03.BIN"
        self.data = b"a" * 2352 + b"b" * 2352
        self.raw.write_bytes(self.data)
        self.events = []
        values = patch.multiple(tracks, TRACK_BYTES=len(self.data),
                                TRACK_REGIONS={hashlib.sha256(self.data).hexdigest(): "USA"})
        values.start()
        self.addCleanup(values.stop)

    def get(self, image, cancelled=lambda: False):
        return tracks.get_track(image, self.work, self.root / "tools", self.events.append, cancelled)

    def descriptor(self, row):
        self.gdi.write_text(f"3\n1 0 4 2352 01.bin 0\n2 9546 0 2352 02.raw 0\n{row}\n",
                            encoding="utf-8-sig")

    def test_bin_and_quoted_gdi_are_verified_in_place(self):
        self.descriptor('3 45000 4 2352 "track 03.BIN" 0')
        for image in (self.gdi, self.raw):
            self.events.clear()
            self.assertEqual(self.get(image), (self.raw, "USA"))
            self.assertEqual(self.events, sorted(set(self.events)))
            self.assertEqual((self.events[0], self.events[-1]), (0, 55))
        self.assertEqual(list(self.work.iterdir()), [])

    def test_wrong_hash_and_length(self):
        for invalid in (self.data[:-1], self.data[::-1]):
            self.raw.write_bytes(invalid)
            with self.assertRaisesRegex(ValueError, "MK-51060"):
                self.get(self.raw)
        self.assertNotIn(55, self.events)

    def test_invalid_layout(self):
        for row in ('3 0 4 2352', '3 45000 0 2352', '3 45000 4 2048', '2 45000 4 2352'):
            self.descriptor(row + ' "track 03.BIN" 0')
            with self.assertRaisesRegex(ValueError, "MK-51060"):
                self.get(self.gdi)

    def test_paths_outside_gdi_directory(self):
        outside = self.root / "secret.bin"
        outside.write_bytes(self.data)
        for name in (str(outside), "../secret.bin", "inside/../../secret.bin", r"C:\secret.bin",
                     r"..\secret.bin", r"\\host\share\secret.bin"):
            with self.subTest(path=name):
                self.descriptor(f'3 45000 4 2352 "{name}" 0')
                with self.assertRaisesRegex(ValueError, "path"):
                    self.get(self.gdi)

    @unittest.skipIf(os.name == "nt", "symlinks require Windows developer mode")
    def test_link_outside_gdi_directory(self):
        outside = self.root / "secret.bin"
        outside.write_bytes(self.data)
        (self.gdi.parent / "link.bin").symlink_to(outside)
        self.descriptor("3 45000 4 2352 link.bin 0")
        with self.assertRaisesRegex(ValueError, "outside"):
            self.get(self.gdi)

    def test_chd_stream_and_cancel(self):
        image = self.root / "USA.chd"
        image.touch()
        raw = SimpleNamespace(number=3, lba=45000, sector_size=2352, sectors=2)
        disc = SimpleNamespace(hd_track=raw, iter_track_raw=lambda t: iter((self.data[:2352], self.data[2352:])))
        backend = SimpleNamespace(ChdImage=lambda path: nullcontext(disc))
        with patch.object(tracks, "_chd_backend", return_value=backend):
            self.assertEqual(self.get(image)[0].read_bytes(), self.data)
            self.assertEqual(self.events, [0, 27, 54, 55])
            self.events.clear()
            (self.work / "track03.bin").unlink()
            with self.assertRaises(CancelledError):
                self.get(image, lambda: 27 in self.events)
            self.assertNotIn(55, self.events)
        self.assertEqual(image.stat().st_size, 0)

    def test_cancel_before_access(self):
        with self.assertRaises(CancelledError):
            self.get(self.root / "missing.chd", lambda: True)

    def test_missing_chd_backend(self):
        image = self.root / "USA.chd"
        image.touch()
        with patch.object(tracks, "_chd_backend", return_value=None), \
                patch.dict(os.environ, DCDISC_CHDMAN=""), patch.object(tracks.shutil, "which", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "libchdr or chdman"):
                self.get(image)

    def test_chdman_track_is_also_verified(self):
        image = self.root / "USA.chd"
        image.touch()
        raw = self.work / "disc (Track 3).bin"
        raw.write_bytes(self.data)
        self.gdi = self.work / "disc.gdi"
        self.descriptor('3 45000 4 2352 "disc (Track 3).bin" 0')
        job = MagicMock(returncode=0)
        job.poll.return_value = 0
        with patch.object(tracks, "_chd_backend", return_value=None), \
                patch.dict(os.environ, DCDISC_CHDMAN="chdman"), \
                patch.object(tracks.subprocess, "Popen", return_value=nullcontext(job)):
            self.assertEqual(self.get(image), (raw, "USA"))
            raw.write_bytes(self.data[::-1])
            with self.assertRaisesRegex(ValueError, "MK-51060"):
                self.get(image)

    def test_cancel_stops_chdman(self):
        image = self.root / "USA.chd"
        image.touch()
        job = MagicMock()
        job.poll.return_value = None
        with patch.object(tracks, "_chd_backend", return_value=None), \
                patch.dict(os.environ, DCDISC_CHDMAN="chdman"), \
                patch.object(tracks.subprocess, "Popen", return_value=nullcontext(job)):
            with self.assertRaises(CancelledError):
                self.get(image, lambda: bool(self.events))
            job.kill.assert_called_once_with()
