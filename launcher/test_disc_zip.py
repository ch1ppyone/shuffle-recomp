"""Offline ZIP staging tests with synthetic GDI tracks."""
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from . import disc_zip


class DiscZipTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.cache = self.root / 'cache'
        self.cache.mkdir()
        self.archive = self.root / 'Игра.zip'

    def write(self, sheet='1\n1 45000 4 2048 a.bin 0', **extras):
        with zipfile.ZipFile(self.archive, 'w', compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr('folder/game.gdi', sheet)
            z.writestr('folder/a.bin', bytes(2048))
            for name, data in extras.items():
                z.writestr(name, data)

    def test_only_tracks_extracted_with_portable_names(self):
        self.write('2\n1 0 0 2352 "audio track.raw" 0\n2 45000 4 2048 A.BIN 0',
                   **{'folder/audio track.raw': b'x'*2352, 'extra.exe': b'ignored'})
        result = disc_zip.unpack_gdi(self.archive, self.cache)
        self.assertEqual(result, self.cache / 'disc.gdi')
        self.assertEqual(result.read_text(), '2\n1 0 0 2352 track01.raw 0\n2 45000 4 2048 track02.bin 0\n')
        self.assertEqual((self.cache / 'track01.raw').read_bytes(), b'x'*2352)
        self.assertEqual((self.cache / 'track02.bin').read_bytes(), bytes(2048))
        self.assertEqual(len(list(self.cache.iterdir())), 3)

    def test_unsafe_duplicate_or_incomplete_sources(self):
        for name in ('../escape.bin', '/absolute.bin', r'C:\drive.bin', 'folder/A.BIN', 'x.gdi'):
            with self.subTest(name=name):
                self.write(**{name: b'bad'})
                with self.assertRaises(ValueError):
                    disc_zip.unpack_gdi(self.archive, self.cache)
                self.assertFalse(any(self.cache.iterdir()))
        self.assertFalse((self.root / 'escape.bin').exists())
        for row in ('../a.bin 0', r'..\a.bin 0', 'b.bin 0', 'a.bin -1', 'a.bin 1', 'a.bin 0 junk'):
            with self.subTest(row=row):
                self.write(f'1\n1 45000 4 2048 {row}')
                with self.assertRaises(ValueError):
                    disc_zip.unpack_gdi(self.archive, self.cache)
                self.assertFalse(any(self.cache.iterdir()))

    def test_links_and_overwrites_rejected(self):
        self.write('1\n1 45000 4 2048 link.bin 0')
        entry = zipfile.ZipInfo('folder/link.bin')
        entry.external_attr = (stat.S_IFLNK | 0o777) << 16
        with zipfile.ZipFile(self.archive, 'a') as z:
            z.writestr(entry, b'a.bin')
        with self.assertRaises(ValueError):
            disc_zip.unpack_gdi(self.archive, self.cache)
        self.write()
        target = self.cache / 'track01.bin'
        target.write_bytes(b'old')
        with self.assertRaises(ValueError):
            disc_zip.unpack_gdi(self.archive, self.cache)
        self.assertEqual(target.read_bytes(), b'old')

    def test_corruption_and_inflated_size(self):
        self.archive.write_bytes(b'corrupt')
        with self.assertRaises(ValueError):
            disc_zip.unpack_gdi(self.archive, self.cache)
        self.write()
        with patch.object(disc_zip, 'MAX_DISC_BYTES', 1800):
            with self.assertRaisesRegex(ValueError, 'oversized'):
                disc_zip.unpack_gdi(self.archive, self.cache)
        self.write('3\n1 0 4 2048 a.bin 0')
        with self.assertRaisesRegex(ValueError, 'track count'):
            disc_zip.unpack_gdi(self.archive, self.cache)
        self.assertFalse(any(self.cache.iterdir()))
