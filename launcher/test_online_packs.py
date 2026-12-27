"""Client handshake and launch checks with disposable packs and profiles."""
import hashlib
import itertools
import os
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PyQt6.QtCore import QSettings
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
from . import launcher, online, station
from .station import GAME_PACKS, PACK_FILES, SPACE_ART


class OnlinePacksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.runtime = self.root / 'game/NativeVS'
        self.image = self.root / 'test.chd'
        self.image.touch()
        self.write(self.runtime / 'Core/Players/SUBPROG/START.BIN')
        self.write(self.runtime / 'sonicshuffle.toml')
        self.binary = self.runtime / ('StationSquareOnline.exe' if os.name == 'nt' else 'StationSquareOnline')
        self.write(self.binary, b'client\0SS_RU_DATA\0SS_ONLINE_MODS\0SSPAD USA-5.0 %u %llu %llu')
        self.binary.chmod(0o755)
        self.write(self.runtime / ('StationSquare.exe' if os.name == 'nt' else 'StationSquare'))
        for code, _, folder, _ in GAME_PACKS:
            for name in PACK_FILES[code]:
                self.write(self.root / folder / name)
        for stem in SPACE_ART:
            self.write(self.root / 'VS-Modes/Spaces' / (stem + '.png'))
        self.write(self.root / 'Station-Square/Textures/base_0000000000000001.png')
        self.write(self.root / 'HD/hd_0000000000000002.png')
        for file, size in (('boot.ru', 11399), ('Files/MISCDATA/KANJ.BIN', 259880),
                           ('Files/SUBPROG/START.BIN', 19468), ('Station/SUBPROG/START.BIN', 38912),
                           ('Textures/ru_0000000000000003.png', 1), ('Textures-HD/ru_0000000000000003.png', 2)):
            self.write(self.root / 'Russian' / file, bytes(size))
        self.enterContext(patch.object(launcher, 'assets', return_value=launcher.assets()))
        self.enterContext(patch.object(launcher, 'app_dir', return_value=self.root))
        self.enterContext(patch.object(launcher, 'data_dir', return_value=self.root / 'data'))
        self.enterContext(patch.object(launcher, 'workspace', return_value=None))
        self.enterContext(patch.object(launcher.LauncherModel, 'prepared_for', return_value={'prepared_path': str(self.image)}))
        self.enterContext(patch.object(online, 'QSettings', return_value=QSettings(
            str(self.root / 'prefs.ini'), QSettings.Format.IniFormat)))
        self.window = launcher.LauncherWindow()
        self.addCleanup(self.window.close)
        self.model = self.window.model

    @staticmethod
    def write(path, data=b'file'):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def settings(self, codes, hd=False):
        settings = self.window._settings()
        for code, key, folder, _ in GAME_PACKS:
            settings[key + '_enabled'] = code in codes
            settings[key + '_folder'] = str(self.root / folder)
        return dict(settings, hd=hd, pack=str(self.root / 'HD'), russian_enabled='U' in codes,
                    russian_folder=str(self.root / 'Russian'), station_language='ru')

    def key(self, settings):
        station, russian = self.model.online_packs(settings)
        return station.online_key(russian)

    def launch(self, settings, key):
        with patch.object(launcher.subprocess, 'Popen') as spawn:
            _, temp = self.model.launch(self.image, settings, self.window.log, 2, 0, resume=True, lan_key=key)
        self.addCleanup(shutil.rmtree, temp, ignore_errors=True)
        return spawn.call_args.args[0], spawn.call_args.kwargs['env'], temp

    def test_every_combination_and_hd(self):
        signatures = set()
        for n in range(1, 6):
            for codes in map(''.join, itertools.combinations('MRSCU', n)):
                with self.subTest(packs=codes):
                    settings = self.settings(codes)
                    key = self.key(settings)
                    self.assertRegex(key, '^SS31-' + codes + '-[0-9a-f]{64}$')
                    self.assertLessEqual(len(online.GAME_VERSION + '-' + key), 96)
                    signatures.add(key)
                    for hd in (False, True):
                        command, env, work = self.launch(dict(settings, hd=hd), key)
                        self.assertEqual(command[0], str(self.binary))
                        self.assertIn(str(work / 'Quick.sav'), command)
                        self.assertEqual(env['SS_VS_OPTIONS_DIR'], str(work))
                        self.assertEqual(env['SS_MOD_SIGNATURE'], key)
                        self.assertEqual(env['SS_NATIVE_DATA'], str(work.resolve()))
                        self.assertEqual(env['SS_NATIVE_LANG'], 'ru' if 'U' in codes else 'en')
                        self.assertEqual(env['SS_CONTENT'], codes.replace('U', ''))
                        self.assertEqual(env['SS_ONLINE_MODS'], '1')
                        self.assertEqual(env['SS_ONLINE_PLAYERS'], '2')
                        self.assertTrue((work / 'Players/SUBPROG/START.BIN').is_file())
                        self.assertEqual('SS_PLAY_MODES' in env, 'M' in codes)
                        self.assertEqual('SS_SPACE_ART' in env, 'M' in codes)
                        self.assertEqual('SS_RU_DATA' in env, 'U' in codes)
                        self.assertEqual('SS_MOD_HD' in env, hd)
                        self.assertFalse({'SS_STATION_LAN_V1', 'SS_RESUME_VS', 'SS_GAMEPLAY'} & env.keys())
                        if hd:
                            pack = Path(command[command.index('--texture-pack')+1])
                            self.assertTrue((pack/'hd_0000000000000002.png').exists())
        self.assertEqual(len(signatures), 31)

    def test_cross_platform_requires_verified_clients_and_matching_content(self):
        settings = self.settings('MRSCU')
        mac, ru = self.model.online_packs(settings)
        windows, _ = self.model.online_packs(settings)
        windows.binary = self.root / 'Windows/StationSquareOnline.exe'
        self.write(windows.binary, b'PE' + mac.binary.read_bytes())
        approved = {hashlib.sha256(c.binary.read_bytes()).hexdigest() for c in (mac, windows)}
        with patch.object(station, 'ONLINE_LEGACY', approved):
            previous = mac.online_key(ru)
        with patch.object(station, 'ONLINE_3_0', approved):
            key = mac.online_key(ru)
            self.assertNotEqual(key, previous)
            self.assertEqual(windows.online_key(ru), key)
            self.assertNotEqual(mac.content_hash().digest(), windows.content_hash().digest())
            self.assertEqual(self.launch(settings, key)[1]['SS_MOD_SIGNATURE'], key)
            self.assertNotEqual(windows.online_key(None), key)
            with patch.object(station, 'ONLINE_NATIVE', approved):
                native = mac.online_key(ru)
                self.assertNotEqual(native, key)
                self.assertEqual(native, windows.online_key(ru))
                self.assertEqual(self.launch(settings, native)[1]['SS_MOD_SIGNATURE'], native)
            windows.binary.write_bytes(windows.binary.read_bytes() + b'changed')
            self.assertNotEqual(windows.online_key(ru), key)
            self.write(self.root / 'City-Escape/Light/CityRoute.z', b'other route')
            with self.assertRaisesRegex(ValueError, 'changed'):
                self.launch(settings, key)

    def test_selection_and_files_rechecked(self):
        settings = self.settings('MRSCU')
        key = self.key(settings)
        self.write(self.root / 'HD/hd_0000000000000002.png', b'other')
        self.write(self.root / 'Characters/StationSquareOnline', b'ignored')
        self.assertEqual(key, self.key(settings))
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.launch(self.settings('MRSC'), key)
        for path in (self.binary, self.runtime / 'sonicshuffle.toml', self.runtime / 'Core/Players/SUBPROG/START.BIN',
                     self.root / 'VS-Modes/Spaces/shop.png', self.root / 'Characters/Players/CHRDATA/C80.MDL',
                     self.root / 'Station-Square/MAPDATA/ST0.MDL', self.root / 'City-Escape/Light/CityRoute.z',
                     self.root / 'Russian/boot.ru', self.root / 'Russian/Textures/ru_0000000000000003.png'):
            with self.subTest(path=path):
                data = path.read_bytes()
                path.write_bytes(bytes([data[0] ^ 1]) + data[1:])
                with self.assertRaisesRegex(ValueError, 'changed'):
                    self.launch(settings, key)
                self.assertNotEqual(self.key(settings), key)
                path.write_bytes(data)
        (self.root / 'City-Escape/Light/CityRoute.z').unlink()
        with self.assertRaisesRegex(ValueError, 'CityRoute.z'):
            self.key(settings)
        self.assertTrue(self.key(self.settings('M')))
        self.binary.write_bytes(b'SSPAD USA-5.0 %u %llu %llu')
        with self.assertRaisesRegex(ValueError, 'does not support online mods'):
            self.key(self.settings('M'))
        self.binary.unlink()
        self.assertIsNone(self.model.mods_client())
        with self.assertRaisesRegex(ValueError, 'client is missing'):
            self.key(self.settings('M'))

    def wait_check(self):
        for _ in range(500):
            if self.window.online.pending is None:
                return
            QTest.qWait(20)
        self.fail('Background verification timed out')

    def test_late_check_is_discarded(self):
        tab = self.window.online
        tab.mods_online.setChecked(True)
        tab.nick.setText('Host')
        tab.advanced.setChecked(True)
        tab.server.setText('wss://example.invalid')
        settings = self.settings('R')
        self.enterContext(patch.object(self.window, '_settings', side_effect=lambda: dict(settings)))
        sock = self.enterContext(patch.object(tab, 'open_socket'))
        main = threading.get_ident()
        release = threading.Event()
        def verify(model, snapshot):
            self.assertNotEqual(main, threading.get_ident())
            self.assertTrue(release.wait(5))
            return 'SS31-R-' + 'a' * 64
        with patch.object(online, 'verify_mods', side_effect=verify):
            tab.connect_room(True)
            self.assertFalse(tab.entry.isEnabled())
            settings['characters_enabled'] = False
            release.set()
            self.wait_check()
            self.assertIn('changed', tab.status.text())
            self.assertTrue(tab.entry.isEnabled())
            tab.connect_room(True)
            tab.disconnect_room('Cancelled')
            QTest.qWait(80)
            self.assertEqual(tab.status.text(), 'Cancelled')
        sock.assert_not_called()

    def test_room_and_reconnect(self):
        tab = self.window.online
        self.assertFalse(tab.mods_online.isChecked())
        tab.mods_online.setChecked(True)
        tab.nick.setText('Host')
        tab.advanced.setChecked(True)
        tab.server.setText('wss://example.invalid')
        settings = self.settings('')
        self.enterContext(patch.object(self.window, '_settings', side_effect=lambda: dict(settings)))
        sock = self.enterContext(patch.object(tab, 'open_socket'))
        tab.connect_room(True)
        self.wait_check()
        sock.assert_not_called()
        self.assertIn('Enable at least one', tab.status.text())
        settings['modes_enabled'] = True
        tab.connect_room(True)
        self.wait_check()
        key = self.key(settings)
        build = online.GAME_VERSION + '-' + key
        self.assertEqual(sock.call_args.args[1], ('create', online.PROTOCOL, 'Host', '', build))
        self.assertEqual(tab.lan_key, key)
        self.enterContext(patch.object(tab, 'show_overlay'))
        tab.match = Mock(running=True, received=17)
        tab.ticket = 'ticket'
        tab.code = 'ABCDEF'
        tab.lost('Lost')
        tab.reconnect()
        self.wait_check()
        self.assertEqual(sock.call_args.args[1], ('resume', online.PROTOCOL, 'ABCDEF', 'ticket', 17, build))
        sock.reset_mock()
        (self.root / 'VS-Modes/SpaceCatalog.txt').unlink()
        tab.reconnect()
        self.wait_check()
        sock.assert_not_called()
        self.assertIn('SpaceCatalog.txt', tab.status.text())
        self.assertIsNone(tab.match)
