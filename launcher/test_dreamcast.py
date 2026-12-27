"""Small export failure cases. Only the optional local check uses an actual USA image."""
from concurrent.futures import CancelledError
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from . import dreamcast as dc


class ExportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.output = self.root / 'output.cdi'
        self.image = self.root / 'original.bin'
        self.image.write_bytes(b'original')
        self.patch = self.root / dc.PATCH
        self.patch.write_bytes(b'wrong')
        self.enterContext(patch.object(dc, 'decoder', return_value='xdelta3'))

    def export(self, cancel=lambda: False):
        dc.export_cdi(self.image, self.patch, self.output, self.root, lambda _: None, cancel)

    def test_existing_image_and_wrong_patch(self):
        with self.assertRaisesRegex(ValueError, 'damaged patch'):
            self.export()
        self.assertFalse(self.output.exists())
        self.output.write_bytes(b'previous image')
        with self.assertRaisesRegex(ValueError, 'never overwritten'):
            self.export()
        self.assertEqual(self.output.read_bytes(), b'previous image')

    def test_verification_and_cancellation(self):
        self.patch.write_bytes(bytes(23762024))
        digest = hashlib.sha256(self.patch.read_bytes()).hexdigest()
        self.enterContext(patch.object(dc, 'PATCH_SHA256', digest))
        self.enterContext(patch.object(dc, 'CDI_BYTES', 4))
        self.enterContext(patch.object(dc, 'get_track', return_value=self.image))
        proc = self.enterContext(patch.object(dc.subprocess, 'Popen'))
        proc.return_value.__enter__.return_value.returncode = 0

        def decode(args, **kwargs):
            Path(args[-1]).write_bytes(b'test')
            return proc.return_value

        proc.side_effect = decode
        with self.assertRaises(CancelledError):
            self.export(lambda: True)
        proc.assert_not_called()
        with self.assertRaisesRegex(ValueError, 'verification failed'):
            self.export()
        self.assertEqual(set(self.root.iterdir()), {self.image, self.patch})
        self.assertEqual(self.image.read_bytes(), b'original')
        with patch.object(dc, 'CDI_SHA256', hashlib.sha256(b'test').hexdigest()), \
                patch.object(dc.os, 'link', side_effect=OSError):
            self.export()
        self.assertEqual(self.output.read_bytes(), b'test')
