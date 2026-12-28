"""Verify automatic patch selection and safe output without shipping disc data."""
from concurrent.futures import CancelledError
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from . import dreamcast as dc
from .dreamcast_track import TRACK_REGIONS


class ExportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.output = self.root / 'output.cdi'
        self.image = self.root / 'original.bin'
        self.image.write_bytes(b'original')
        self.enterContext(patch.object(dc, 'decoder', return_value='xdelta3'))
        self.track = self.enterContext(patch.object(dc, 'get_track', return_value=(self.image, 'USA')))
        self.proc = self.enterContext(patch.object(dc.subprocess, 'Popen'))
        self.proc.return_value.__enter__.return_value.returncode = 0

        def decode(args, **kwargs):
            Path(args[-1]).write_bytes(b'test')
            return self.proc.return_value

        self.proc.side_effect = decode
        self.enterContext(patch.object(dc, 'CDI_BYTES', 4))
        for region, entry in dc.PATCHES.items():
            source = region.encode().ljust(8)
            (self.root / entry.name).write_bytes(source)
            self.enterContext(patch.dict(dc.PATCHES, {region: entry._replace(
                size=len(source), sha256=hashlib.sha256(source).hexdigest(),
                cdi_sha256=hashlib.sha256(b'test').hexdigest())}))

    def export(self, selected=None, cancel=lambda: False):
        dc.export_cdi(self.image, selected, self.output, self.root, lambda _: None, cancel)

    def test_patch_for_each_disc(self):
        self.assertEqual(set(TRACK_REGIONS.values()), set(dc.PATCHES))
        for region, entry in dc.PATCHES.items():
            with self.subTest(region=region):
                self.track.return_value = (self.image, region)
                self.export()
                self.assertEqual(Path(self.proc.call_args.args[0][-2]), (self.root / entry.name).resolve())
                self.assertEqual(self.output.read_bytes(), b'test')
                self.output.unlink()

    def test_existing_image_and_wrong_patch(self):
        with self.assertRaisesRegex(ValueError, 'damaged patch for USA'):
            self.export(self.root / dc.PATCHES['Europe'].name)
        (self.root / dc.PATCHES['USA'].name).unlink()
        with self.assertRaisesRegex(ValueError, 'Missing'):
            self.export()
        self.proc.assert_not_called()
        self.assertFalse(self.output.exists())
        self.output.write_bytes(b'previous image')
        with self.assertRaisesRegex(ValueError, 'never overwritten'):
            self.export()
        self.assertEqual(self.output.read_bytes(), b'previous image')

    def test_verification_and_cancellation(self):
        before = set(self.root.iterdir())
        with self.assertRaises(CancelledError):
            self.export(cancel=lambda: True)
        self.proc.assert_not_called()
        bad = dc.PATCHES['USA']._replace(cdi_sha256='wrong')
        with patch.dict(dc.PATCHES, USA=bad), self.assertRaisesRegex(ValueError, 'verification failed'):
            self.export()
        self.assertEqual(set(self.root.iterdir()), before)
        self.assertEqual(self.image.read_bytes(), b'original')
        with patch.object(dc.os, 'link', side_effect=OSError):
            self.export(self.root / dc.PATCHES['USA'].name)
        self.assertEqual(self.output.read_bytes(), b'test')
