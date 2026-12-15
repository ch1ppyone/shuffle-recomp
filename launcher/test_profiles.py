import binascii
from pathlib import Path
import tempfile
import unittest

from launcher.profiles import Slots, validate


class FileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Slots(Path(tmp.name))
        data = bytearray(2080)
        data[0] = 0x33
        data[4:16] = b'SSHUFFLE.DAT'
        data[24] = 4
        data[32:48] = b'SONIC   SHUFFLE '
        data[96] = 1
        data[104:108] = (976).to_bytes(4, 'little')
        data[102:104] = binascii.crc_hqx(data[32:1648], 0).to_bytes(2, 'little')
        self.data = bytes(data)

    def test_fragmented_import_once(self):
        raw = bytearray(131072)
        raw[253*512:253*512+32] = self.data[:32]
        blocks = [0, 25, 16, 95, 0xfffa]
        for n, block in enumerate(blocks[:-1]):
            offset = 254*512 + block*2
            raw[offset:offset+2] = blocks[n+1].to_bytes(2, 'little')
            raw[block*512:(block+1)*512] = self.data[32+n*512:32+(n+1)*512]
        source = self.store.root / 'old.vmu'
        source.write_bytes(raw)
        self.store.migrate(source)
        self.assertEqual(self.store.file(1).read_bytes(), self.data)
        self.store.file(1).write_bytes(b'current')
        self.store.migrate(source)
        self.assertEqual(self.store.file(1).read_bytes(), b'current')
        self.assertEqual(source.read_bytes(), raw)

    def test_restore_and_reject_bad_checksum(self):
        current = self.store.file(2)
        current.write_bytes(self.data)
        self.store.backup(2, automatic=True)
        backup = self.store.backups(2) / 'Before launch.sav'
        bad = bytearray(self.data)
        bad[809] ^= 1
        current.write_bytes(bad)
        with self.assertRaises(ValueError):
            self.store.backup(2, automatic=True)
        self.store.restore(2, backup)
        self.assertEqual(current.read_bytes(), self.data)
        self.assertFalse(self.store.file(1).exists())
        self.assertEqual(len(list(backup.parent.glob('*.sav'))), 2)
        with self.assertRaises(ValueError):
            validate(bad)
