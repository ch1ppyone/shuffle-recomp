"""Offline checks for the launcher's import, download and update flows."""
import hashlib
import io
import json
import os
import stat
import tempfile
import threading
import unittest
import zipfile
from concurrent.futures import CancelledError
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PyQt6.QtCore import QEventLoop, QTimer
from PyQt6.QtWidgets import (QApplication, QCheckBox, QDialog, QFileDialog, QLineEdit,
                             QMessageBox, QPushButton, QVBoxLayout, QWidget)
from . import packs


class PackTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.assets = self.root / 'assets'
        self.assets.mkdir()
        self.target = self.root / 'store' / 'Characters'
        self.remote = self.enterContext(patch.object(packs, 'urlopen', side_effect=AssertionError('unexpected network')))

    def archive(self, name, files):
        path = self.root / name
        with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED) as z:
            for file, data in files.items():
                z.writestr(file, data)
        return dict(name=name, bytes=path.stat().st_size, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                    count=sum(not s.endswith('/') if isinstance(s, str) else 1 for s in files))

    def single(self, files=None, key='Characters'):
        parts = {key: self.archive(f'{key}-3.0.zip', files or {key + '/Players/9.mesh': b'hero'})}
        (self.assets / 'packs.json').write_text(json.dumps(parts))
        return self.root / parts[key]['name']

    def hd(self):
        parts = [self.archive(f'HD-{i}.zip', {f'tex_{i}.png': b'pixels'}) for i in (1, 2)]
        (self.assets / 'hd.json').write_text(json.dumps(parts))
        return [self.root / p['name'] for p in parts]

    def test_import_verified_root_for_each_key(self):
        for key in packs.KEYS:
            if key in ('HD', 'AI-Upscale'):
                continue
            with self.subTest(key=key):
                src = self.single({key + '/': b'', key + '/sub/test.BIN': b'data'}, key)
                dest = self.root / 'packs' / key
                seq = []
                self.assertEqual(packs.install(self.assets, dest, key, [src], seq.append), dest)
                self.assertEqual((dest / 'sub/test.BIN').read_bytes(), b'data')
                self.assertEqual(seq, sorted(seq))
                self.assertEqual(seq[-1], 100)
                self.assertEqual(packs.install(self.assets, dest, key), dest)
        self.remote.assert_not_called()

    def test_russian_credits_and_loading_screens(self):
        names = ['ENDCTRL.CSV', *(f'LP{i}.LPC' for i in range(8))]
        src = self.single({'Russian/Files/MISCDATA/' + name: b'data' for name in names}, 'Russian')
        dest = packs.install(self.assets, self.root / 'Russian', 'Russian', [src])
        self.assertEqual(sorted(p.name for p in (dest / 'Files/MISCDATA').iterdir()), names)
        for key, path in [('Russian', 'Files/MISCDATA/LP8.LPC'), ('Russian', 'ENDCTRL.CSV'),
                          ('Characters', 'Files/MISCDATA/LP0.LPC'), ('Russian', 'Files/MISCDATA/ALT.CSV')]:
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, 'Unexpected data file'):
                packs._member(zipfile.ZipInfo(key + '/' + path), key)

    def test_upscale_only_accepts_six_movies(self):
        files = {f'AI-Upscale/MV{i:03}.mp4': b'video' for i in range(6)}
        for invalid in (dict(list(files.items())[:-1]), {**files, 'AI-Upscale/MV005.mp4': b''},
                        {**files, 'AI-Upscale/MV006.mp4': b'extra'},
                        {**files, 'AI-Upscale/other.txt': b'text'},
                        {**files, 'AI-Upscale/sub/MV000.mp4': b'nested'}):
            src = self.single(invalid, 'AI-Upscale')
            with self.assertRaisesRegex(ValueError, 'AI-Upscale'):
                packs.install(self.assets, self.target, 'AI-Upscale', [src])
            self.assertFalse(self.target.exists())
        src = self.single(files, 'AI-Upscale')
        self.remote.side_effect = [io.BytesIO(src.read_bytes())]
        dest = packs.install(self.assets, self.target, 'AI-Upscale')
        self.remote.assert_called_once_with(packs.RELEASES + 'v3.0.0/AI-Upscale-3.0.zip', timeout=15)
        self.assertEqual(packs.upscale_folder(dest), self.target.resolve())
        (dest / 'MV000.mp4').unlink()
        with self.assertRaisesRegex(ValueError, 'MV000.mp4'):
            packs.upscale_folder(dest)

    def test_version_change_preserves_files_and_reuses_version(self):
        src = self.single()
        dest = packs.install(self.assets, self.target, 'Characters', [src])
        old = src.read_bytes()
        src = self.single({'Characters/Players/9.mesh': b'new'})
        new = packs.install(self.assets, self.target, 'Characters', [src])
        self.assertNotEqual(new, dest)
        self.assertEqual(new.name, dest.name)
        self.assertEqual((new / 'Players/9.mesh').read_bytes(), b'new')
        self.assertEqual(packs.install(self.assets, self.target, 'Characters'), new)
        self.assertEqual((dest / 'Players/9.mesh').read_bytes(), b'hero')
        src.write_bytes(old)
        with self.assertRaisesRegex(ValueError, 'size|Verification'):
            packs.install(self.assets, self.target, 'Characters', [src])

    def test_reimport_repairs_changed_content_without_overwriting_custom_files(self):
        src = self.single()
        original = packs.install(self.assets, self.target, 'Characters', [src])
        (original / 'Players/9.mesh').write_bytes(b'edit')
        repaired = packs.install(self.assets, self.target, 'Characters', [src])
        self.assertEqual((repaired / 'Players/9.mesh').read_bytes(), b'hero')
        self.assertEqual((original / 'Players/9.mesh').read_bytes(), b'edit')
        self.assertEqual(packs.install(self.assets, self.target, 'Characters'), repaired)
        self.assertEqual(packs.install(self.assets, self.target, 'Characters', [src]), repaired)

    def test_existing_unmanaged_folder_is_never_replaced(self):
        self.target.mkdir(parents=True)
        (self.target / 'custom').write_bytes(b'old')
        dest = packs.install(self.assets, self.target, 'Characters', [self.single()])
        self.assertNotEqual(dest, self.target)
        self.assertEqual((self.target / 'custom').read_bytes(), b'old')
        (dest / 'Players/9.mesh').unlink()
        repaired = packs.install(self.assets, self.target, 'Characters', [self.single()])
        self.assertNotEqual(dest, repaired)
        self.assertTrue((repaired / 'Players/9.mesh').is_file())

    def test_verify_all_hd_parts_before_opening_any_zip(self):
        one, two = self.hd()
        good = two.read_bytes()
        for bad in (good + b'x', good[:-1], b'x' + good[1:]):
            two.write_bytes(bad)
            with patch.object(packs.zipfile, 'ZipFile') as opened, self.assertRaises(ValueError):
                packs.install(self.assets, self.target, 'HD', [one])
            opened.assert_not_called()
            self.assertFalse(self.target.exists())
        two.write_bytes(good)
        self.assertEqual(packs.install(self.assets, self.target, 'HD', [two, one]), self.target)
        self.assertEqual(len(list(self.target.glob('*.png'))), 2)

    def test_wrong_count_unknown_pack_and_missing_manifest(self):
        with self.assertRaisesRegex(ValueError, 'Unknown pack'):
            packs.install(self.assets, self.target, 'Other')
        with self.assertRaisesRegex(ValueError, 'release details'):
            packs.install(self.assets, self.target, 'Characters')
        path = self.single()
        index = self.assets / 'packs.json'
        data = json.loads(index.read_text())
        data['Characters']['count'] = 2
        index.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, 'count'):
            packs.install(self.assets, self.target, 'Characters', [path])
        self.assertFalse(self.target.exists())

    def test_reject_unsafe_paths_links_and_programs(self):
        link = zipfile.ZipInfo('Characters/link.txt')
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for bad in ('Other/hero.mesh', '../hero.mesh', 'Characters/../hero.mesh', 'Characters//file.txt',
                    '/Characters/file.txt', 'Characters/con.txt', 'Characters/C:/file.bin',
                    'Characters/..\\hero.mesh', 'Characters/autorun.exe', link):
            with self.subTest(bad=bad):
                src = self.single({bad: b'payload'})
                with self.assertRaises(ValueError):
                    packs.install(self.assets, self.target, 'Characters', [src])
                self.assertEqual(list(self.target.parent.iterdir()), [])

    def test_github_release_urls_and_unpublished_release(self):
        local = self.single()
        self.remote.side_effect = HTTPError('', 404, 'not found', {}, io.BytesIO())
        with self.assertRaisesRegex(ValueError, 'not available on GitHub yet'):
            packs.install(self.assets, self.target, 'Characters')
        self.remote.assert_called_once_with(packs.RELEASES + 'v3.0.0/Characters-3.0.zip', timeout=15)
        self.assertFalse(self.target.exists())
        self.remote.side_effect = [io.BytesIO(local.read_bytes())]
        self.assertEqual(packs.install(self.assets, self.target, 'Characters'), self.target)
        hd = self.hd()
        self.remote.side_effect = [io.BytesIO(p.read_bytes()) for p in hd]
        folder = packs.install(self.assets, self.root / 'textures', 'HD')
        self.assertEqual(len(list(folder.glob('*.png'))), 2)
        self.assertEqual([c.args[0] for c in self.remote.call_args_list[-2:]],
                         [packs.RELEASES + 'hd-4x-v1/' + p.name for p in hd])

    def test_cancel_during_copy_and_extraction_discards_staging(self):
        first, second = self.hd()
        for threshold in (1, 75, 99):
            canceled = threading.Event()
            def progress(percent):
                if percent >= threshold:
                    canceled.set()
            with self.assertRaises(CancelledError):
                packs.install(self.assets, self.target, 'HD', [first, second], progress, canceled.is_set)
            self.assertEqual(list(self.target.parent.iterdir()), [])

    def test_offscreen_buttons_persist_path_and_cancel_in_worker(self):
        app = QApplication.instance() or QApplication([])
        parent = QWidget()
        parent._save_settings = Mock()
        layout = QVBoxLayout(parent)
        field = QLineEdit('previous', parent)
        enabled = QCheckBox(parent)
        packs.controls(parent, layout, self.assets, self.target, field, enabled, 'Characters')
        local, github = parent.findChildren(QPushButton)
        self.assertEqual([local.text(), github.text()], ['Import ZIP', 'Download from GitHub'])

        def wait_until_closed():
            dialog = parent.findChild(QDialog)
            loop = QEventLoop()
            dialog.finished.connect(loop.quit)
            QTimer.singleShot(5000, loop.quit)
            loop.exec()
            self.assertFalse(dialog.isVisible())
            app.processEvents()

        with patch.object(QMessageBox, 'warning') as warning:
            with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(self.single()), 'ZIP')):
                local.click()
                wait_until_closed()
            self.assertEqual(field.text(), str(self.target))
            self.assertTrue(enabled.isChecked())
            parent._save_settings.assert_called_once()
            self.single({'Characters/test.txt': b'new'})

            def wait_for_cancel(*args, **kwargs):
                started.set()
                if not canceled.wait(timeout=3):
                    raise AssertionError('The UI thread stopped responding')
                return io.BytesIO(b'')

            def cancel_when_started():
                if started.is_set():
                    parent.findChild(QDialog).reject()
                    canceled.set()
                else:
                    QTimer.singleShot(5, cancel_when_started)

            started = threading.Event()
            canceled = threading.Event()
            self.remote.side_effect = wait_for_cancel
            github.click()
            QTimer.singleShot(5, cancel_when_started)
            wait_until_closed()
            self.assertTrue(canceled.is_set())
            parent._save_settings.assert_called_once()
            warning.assert_not_called()
        parent.close()
