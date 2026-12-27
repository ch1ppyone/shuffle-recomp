"""Portable save slots for each disc region. Keep the original media read-only."""
import binascii
import datetime
import os
from pathlib import Path
import tempfile


# The Japanese VMU title uses half-width katakana, including the small ッ.
_JP_TITLE = bytes.fromhex("bfc6afb820202020bcacafccd9202020")


def validate(data, region='USA'):
    title = _JP_TITLE if region == 'Japan' else b'SONIC   SHUFFLE '
    if (len(data) != 2080 or data[0] != 0x33 or data[4:16] != b'SSHUFFLE.DAT'
            or data[24:28] != bytes([4, 0, 0, 0]) or data[32:48] != title
            or data[96:98] != b'\1\0' or data[100:102] != bytes(2)
            or data[104:108] != bytes([208, 3, 0, 0])
            or binascii.crc_hqx(data[32:102] + bytes(2) + data[104:1648], 0)
            != int.from_bytes(data[102:104], 'little')):
        raise ValueError('Damaged save file. Choose a different slot or restore a backup.')


def publish(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    name = Path(tmp.name)
    try:
        with tmp:
            tmp.write(data)
        name.replace(path)
    finally:
        name.unlink(missing_ok=True)


class Slots:
    def __init__(self, root, *, region="USA"):
        self.region = region
        self.root = Path(root)

    def file(self, slot):
        if slot not in (1, 2, 3):
            raise ValueError('Unknown save slot')
        return self.root / f'Slot-{slot}.sav'

    def backups(self, slot):
        return self.root / 'Backups' / self.file(slot).stem

    def migrate(self, source):
        target = self.file(1)
        if target.exists() or not source.is_file():
            return
        raw = source.read_bytes()
        if len(raw) != 131072:
            raise ValueError(f'Cannot import {source}')
        for i in range(241*512, 254*512, 32):
            if raw[i] != 0x33 or raw[i+4:i+16] != b'SSHUFFLE.DAT':
                continue
            data = raw[i:i+32]
            block = int.from_bytes(data[2:4], 'little')
            for _ in range(4):
                if block >= 200:
                    raise ValueError('Invalid legacy save chain')
                data += raw[block*512:(block+1)*512]
                pos = 254*512 + block*2
                block = int.from_bytes(raw[pos:pos+2], 'little')
            if block != 0xfffa:
                raise ValueError('Incomplete legacy save chain')
            validate(data, self.region)
            target.parent.mkdir(parents=True, exist_ok=True)
            # Only remove a partial file we created, never an existing slot.
            dest = target.open('xb')
            try:
                with dest:
                    dest.write(data)
            except OSError:
                target.unlink(missing_ok=True)
                raise
            return

    def backup(self, slot, automatic=False):
        data = self.file(slot).read_bytes()
        if automatic:
            validate(data, self.region)
        name = 'Before launch' if automatic else datetime.datetime.now().strftime('%Y-%m-%d %H.%M.%S.%f')
        publish(self.backups(slot) / (name + '.sav'), data)

    def restore(self, slot, source):
        data = source.read_bytes()
        validate(data, self.region)
        if self.file(slot).exists():
            self.backup(slot)
        publish(self.file(slot), data)
