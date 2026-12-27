"""Compatibility-cache checks with synthetic files only."""
from contextlib import nullcontext
import gzip
import hashlib
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from . import disc_compat as compat


class CompatibilityCache(unittest.TestCase):
    def test_patch_signed_seek_and_literals(self):
        diff = struct.pack('<iii', 2, 1, -3) + bytes([1, 255, 7])
        diff += struct.pack('<iii', 3, 0, 0) + bytes([8, 255, 0])
        self.assertEqual(compat._apply(b'\xff\x00', diff, 6), bytes([0,255,7,8,254,0]))
        for invalid in (diff[:-1], struct.pack('<iii', -1, 0, 0), b''):
            with self.assertRaises(ValueError):
                compat._apply(b'\x00', invalid, 6)

    def test_build_reuse_reject_corruption_and_recover(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        recipe = root/'Compatibility/Europe.sscompat'
        recipe.parent.mkdir()
        sector = b'test'.ljust(2048, b'\0')
        sha = hashlib.sha256(sector).digest()
        records = [struct.pack('<5i', 45000+i, 2048, 45000+i, 2048, 0)+sha for i in range(486)]
        recipe.write_bytes(gzip.compress(b'SSGDI01\n'+b''.join(records)))
        self.enterContext(patch.dict(compat._PATCHES, Europe=hashlib.sha256(recipe.read_bytes()).hexdigest()))
        self.enterContext(patch.dict(compat._TRACKS, {'t1.bin':2048,'t2.raw':2352,'t3.bin':486*2048}))
        self.enterContext(patch.object(compat,'_TRACK_SHA',hashlib.sha256(sector*486).hexdigest()))
        fs = Mock()
        fs.image.read_sectors.return_value = sector
        self.enterContext(patch.object(compat,'open_game',return_value=nullcontext(('Europe',fs))))
        def prepare(key):
            return compat.prepare(root/'original.chd', 'Europe', root, root, root, lambda _: None,
                                  fingerprint=key)
        stamp = prepare('a')
        manifest = dict(region='Europe', compatibility=stamp)
        sheet = compat.runtime_image(root,manifest)
        track = sheet.parent/'t3.bin'
        self.assertEqual(prepare('a'), stamp)
        self.assertEqual(fs.image.read_sectors.call_count, 486)
        fs.image.read_sectors.return_value = b'x'*2048
        with self.assertRaisesRegex(ValueError, 'sector'):
            prepare('b')
        self.assertEqual(compat.runtime_image(root,manifest), sheet)
        self.assertTrue(compat._verified(track))
        track.write_bytes(b'bad')
        with self.assertRaises(ValueError):
            compat.runtime_image(root,manifest)
        fs.image.read_sectors.return_value = sector
        prepare('a')
        self.assertTrue(compat._verified(track))
        recipe.write_bytes(b'bad')
        with self.assertRaisesRegex(ValueError, 'Reinstall'):
            prepare('b')
        self.assertTrue(compat._verified(track))
