"""Offscreen launcher checks with a disposable module, disc and profiles."""
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PyQt6.QtWidgets import QApplication
from . import launcher, station
from .station import Station, REQUIRED, CITY_RACE, SPACE_ART, import_rules


def fixture(root):
    station = Station(root / 'game/Station-Square')
    for path in (station.binary, station.config, *(station.root / name for name in REQUIRED),
                 station.root / 'Textures/tile_000000000000000a.png'):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'local')
    station.binary.write_bytes(b'SS_RU_DATA\0')
    station.binary.chmod(0o755)
    station.lan_binary.write_bytes(b'SS_STATION_LAN_V1\0SSPAD USA-5.0 %u %llu %llu')
    station.lan_binary.chmod(0o755)
    return station


class StationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.station = fixture(self.root)
        self.image = self.root / 'test.chd'
        self.image.touch()
        self.enterContext(patch.object(launcher, 'workspace', return_value=None))
        self.enterContext(patch.object(launcher, 'data_dir', return_value=self.root / 'data'))
        self.enterContext(patch.object(launcher, 'station_install', side_effect=lambda: Station.locate(self.root, None)))
        self.enterContext(patch.object(launcher.LauncherModel, 'prepared_for', return_value={'prepared_path':str(self.image)}))
        self.base = self.root/'game'/'original'
        self.enterContext(patch.object(launcher.LauncherModel, 'executable', return_value=self.base))
        self.enterContext(patch.object(launcher.LauncherModel, 'config', return_value=self.station.config))
        self.window = launcher.LauncherWindow()
        self.addCleanup(self.window.close)
        self.window.station.setChecked(True)
        self.window.station_language.setCurrentIndex(1)

    def launch(self, *, players=0, lan_key='', resume=False, **settings):
        with patch.object(launcher.subprocess, 'Popen') as spawn:
            _, temporary = self.window.model.launch(
                self.image, {**self.window._settings(), **settings}, self.window.log,
                players, 0, resume=resume, lan_key=lan_key)
        if temporary:
            self.addCleanup(shutil.rmtree, temporary, ignore_errors=True)
        return spawn.call_args.args[0], spawn.call_args.kwargs['env'], temporary

    def test_save_controls_wait_for_a_known_region(self):
        window = self.window
        tab = window.tabs.indexOf(window.save_tab)
        window.disc_edit.setText(str(self.image))
        with patch.object(launcher.QThread, 'start'):
            window._prepare_image(notify=False)
        self.assertFalse(window.tabs.isTabEnabled(tab))
        self.assertFalse(window.slot_badge.isEnabled())
        window._prepare_finished(False, 'Unreadable', {})
        self.assertFalse(window.tabs.isTabEnabled(tab))
        window._prepare_finished_thread()
        window._prepare_finished(True, '', {'region': 'Japan', 'prepared_path': str(self.image)})
        self.assertTrue(window.tabs.isTabEnabled(tab))
        self.assertTrue(window.slot_badge.isEnabled())
        self.assertEqual(window._slot_store().root, self.root / 'data/Saves/Japan')

    def test_restore_keeps_the_confirmed_slot_and_backup(self):
        window = self.window
        store = Mock()
        backup = self.root / 'first.sav'
        window.copies.addItem('First', backup)
        window.copies.setCurrentIndex(window.copies.count() - 1)

        def confirm(*_):
            window.copies.clear()
            window.slot = 2
            return launcher.QMessageBox.StandardButton.Yes

        with patch.object(window, '_slot_store', side_effect=[store, launcher.slots()]), \
                patch.object(launcher.QMessageBox, 'question', side_effect=confirm):
            window._save_action(True)
        store.restore.assert_called_once_with(1, backup)

    def test_unavailable_runtime_preserves_local_regional_play(self):
        manifest = {'prepared_path': str(self.image), 'region': 'Europe'}
        self.enterContext(patch.object(launcher.LauncherModel, 'prepared_for', return_value=manifest))
        self.enterContext(patch.object(launcher, 'app_dir', return_value=self.root))
        with self.assertRaisesRegex(ValueError, 'Prepare the disc'):
            self.launch()
        self.window.station.setChecked(False)
        europe = self.root / 'game/Europe'
        europe.mkdir()
        with self.assertRaisesRegex(ValueError, 'European game client'):
            self.launch()
        name = 'sonic-shuffle-recomp' + ('.exe' if os.name == 'nt' else '')
        for file in (name, 'sonicshuffle.toml'):
            (europe / file).touch()
        self.window.prepared_manifest = manifest
        self.window._refresh_region()
        self.assertFalse(self.window.station.isChecked())
        self.assertFalse(self.window.station.isEnabled())
        self.assertTrue(self.window.russian.isEnabled())
        self.assertFalse(self.window.route.isEnabled())
        with patch.dict(os.environ, {'SS_EU_MESSAGES': 'old', 'SS_RU_DATA': 'old', 'SS_DEBUG_MENU': '1'}):
            cmd, env, tmp = self.launch(skip=True, route='menu0', hd=False)
        self.assertNotIn('SS_MOVIE_HD', env)
        self.assertEqual(Path(cmd[0]), europe / name)
        self.assertEqual(Path(cmd[cmd.index('--save-file') + 1]), launcher.slots(region='Europe').file(1))
        self.assertFalse({'SS_NATIVE_DATA','SS_RU_DATA','SS_SKIP_BOOT','SS_EU_MESSAGES','SS_DEBUG_MENU'} & env.keys())
        self.assertNotIn('--mod', cmd)
        self.assertIsNone(tmp)
        with self.assertRaisesRegex(ValueError, 'Prepare the disc'):
            self.launch(players=2)
        with self.assertRaisesRegex(ValueError, 'Prepare the disc'):
            self.launch(upscale_enabled=True)
        with self.assertRaisesRegex(ValueError, 'Russian translation'):
            self.launch(russian_enabled=True, russian_folder='')
        manifest['region'] = 'Japan'
        japan = europe.parent / 'Japan'
        japan.mkdir()
        for file in (name, 'sonicshuffle.toml'):
            (japan / file).touch()
        self.window._refresh_region()
        self.assertFalse(self.window.russian.isEnabled())
        cmd, env, tmp = self.launch(russian_enabled=True, russian_folder='', hd=False)
        self.assertNotIn('SS_MOVIE_HD', env)
        self.assertEqual(Path(cmd[0]), japan / name)
        self.assertEqual(Path(cmd[cmd.index('--save-file') + 1]), launcher.slots(region='Japan').file(1))
        self.assertFalse({'SS_NATIVE_DATA','SS_RU_DATA','SS_EU_MESSAGES','SS_SKIP_BOOT'} & env.keys())
        self.assertIsNone(tmp)
        language = self.root / 'game/Language'
        language.mkdir()
        (language / 'NTSC-Language.bin').touch()
        self.window._refresh_region()
        self.assertTrue(self.window.russian.isEnabled())
        russian = self.root / 'Russian'
        (russian / 'Textures').mkdir(parents=True)
        (russian / 'Textures/label_000000000000000a.png').touch()
        with patch.object(launcher, 'translation', return_value=russian), \
                patch.object(launcher.ntsc_language, 'mount_menu'):
            cmd, env, tmp = self.launch(russian_enabled=True, hd=False)
            self.assertEqual(cmd[cmd.index('--mod') + 1], str(tmp / 'Language'))
            self.assertNotIn('SS_JP_RU', env)
            self.assertNotIn('--texture-pack', cmd)
            marker = self.window.model.language_slot
            self.assertEqual(marker, launcher.slots(region='Japan').file(1).with_suffix('.language'))
            marker.write_bytes(b'1\n')
            (russian / 'Credits').mkdir()
            credits = russian / 'Credits/Japan.ru'
            credits.write_bytes(b'SSCR1 Japan\n' + b'x' * 64)
            cmd, env, _ = self.launch(russian_enabled=True, hd=False)
            self.assertEqual(env['SS_RU_CREDITS'], str(credits))
            self.assertEqual(env['SS_JP_RU'], str(language / 'Japan'))
            self.assertIn('--texture-pack', cmd)
            self.assertNotIn('SS_RU_DATA', env)
            with patch.dict(os.environ, SS_RU_CREDITS='stale'):
                cmd, env, _ = self.launch(russian_enabled=False, hd=False)
            self.assertNotIn('SS_RU_CREDITS', env)
            self.assertNotIn('--mod', cmd)
            self.assertNotIn('SS_NTSC_MENU', env)
        manifest['region'] = 'USA'
        self.window._refresh_region()
        self.assertTrue(self.window.russian.isEnabled())
        self.assertTrue(self.window.station.isEnabled())
        self.window.station.setChecked(True)
        self.assertEqual(self.launch()[0][0], str(self.station.binary))

    def test_regional_staff_texture_requires_matching_credits(self):
        ru = self.root / 'Russian'
        art = ru / 'Textures'
        art.mkdir(parents=True)
        name = 'staff_73fe43cb5f8c8fe8.png'
        (art / name).touch()
        (art / 'label_000000000000000a.png').touch()
        (ru / 'Credits').mkdir()
        table = ru / 'Credits/Japan.ru'
        for header in ('Europe', 'Japan'):
            with self.subTest(header=header):
                table.write_bytes(f'SSCR1 {header}\n'.encode() + b'x' * 64)
                folder, _ = station.compose_textures(None, ru, temporary=self.root / header, region='Japan')
                self.assertEqual((folder / name).is_file(), header == 'Japan')
                self.assertTrue((folder / 'label_000000000000000a.png').is_file())
        self.assertEqual(station.compose_textures(None, ru, region='USA'), (art, None))

    def test_shared_runtime_keeps_separate_profiles(self):
        manifest = {'prepared_path':str(self.image), 'region':'Europe', 'compatibility':'checked'}
        self.enterContext(patch.object(launcher.LauncherModel, 'prepared_for', return_value=manifest))
        runtime = self.root/'runtime.gdi'
        self.enterContext(patch.object(launcher.disc_compat, 'runtime_image', return_value=runtime))
        self.window.prepared_manifest = manifest
        paths = {launcher.slots(True).file(1)}
        for region in ('Europe','Japan'):
            manifest['region'] = region
            self.window._refresh_region()
            self.assertTrue(self.window.tabs.isTabEnabled(self.window.tabs.indexOf(self.window.online.page)))
            self.assertTrue(self.window.station.isEnabled())
            command, env, _ = self.launch()
            self.assertEqual(command[0], str(self.station.binary))
            self.assertEqual(command[command.index('--disc')+1], str(runtime))
            profile = self.window._slot_store().file(1)
            self.assertIn(str(profile), command)
            paths.add(profile)
            with patch.object(launcher, 'upscale_folder', return_value=self.root / 'movies'):
                command, env, _ = self.launch(station_enabled=False, upscale_enabled=True)
            self.assertEqual(command[0], str(self.station.binary))
            self.assertEqual(command[command.index('--disc')+1], str(runtime))
            self.assertIn(str(launcher.slots(region=region, shared=True).file(1)), command)
            self.assertEqual(env['SS_GAMEPLAY'], '1')
            self.assertNotIn('SS_NATIVE_DATA', env)
            command, env, _ = self.launch(players=2)
            self.assertEqual(command[0], str(self.base))
            self.assertEqual(command[command.index('--disc')+1], str(runtime))
            self.assertEqual(env['SS_ONLINE_PLAYERS'], '2')
            self.assertNotIn(str(profile), command)
        self.assertEqual(len(paths), 3)

    def test_isolated_native_profile_and_ordinary_launch(self):
        self.window._select_slot(2)
        self.assertFalse(self.window.route.isEnabled())
        self.enterContext(patch.dict(os.environ, {'SS_DEBUG_MENU':'1', 'SS_ROSTER':'1,2,3,4',
                            'SS_INSPECT':'1', 'SS_REPLACE_VS':'1', 'SS_ONLINE_PLAYERS':'2'}))
        cmd, env, tmp = self.launch(route='menu0')
        self.assertIsNone(tmp)
        self.assertEqual(cmd[0], str(self.station.binary))
        self.assertNotIn('--press',cmd)
        self.assertNotIn('--smooth60',cmd)
        self.assertEqual(env['SS_NATIVE_LANG'],'ru')
        self.assertEqual(env['SS_PLAY_MODES'],'1')
        self.assertEqual(env['SS_NATIVE_DATA'],str(self.station.root))
        self.assertEqual(Path(env['SS_VS_OPTIONS_DIR']), self.root/'data/StationSquare/Profile-2')
        self.assertEqual(cmd[cmd.index('--save-file')+1], str(launcher.slots(True).file(2)))
        self.assertEqual(cmd[cmd.index('--texture-pack')+1],str(self.station.root/'Textures'))
        self.assertTrue(env['SS_MOD_SIGNATURE'].startswith('Station-Square:3.0:'))
        self.assertNotIn('SS_TEXTURE_LAYERS', env)
        self.assertFalse(any(k in env for k in ('SS_INSPECT','SS_REPLACE_VS','SS_DEBUG_MENU','SS_ROSTER','SS_ONLINE_PLAYERS')))
        self.assertTrue(launcher.LauncherModel().data['station_enabled'])
        self.window.station.setChecked(False)
        self.assertTrue(self.window.route.isEnabled())
        cmd, env, _ = self.launch()
        self.assertEqual(cmd[0],str(self.base))
        self.assertEqual(cmd[cmd.index('--save-file')+1],str(launcher.slots().file(2)))
        self.assertNotIn('SS_PLAY_MODES',env)
        self.assertFalse(launcher.LauncherModel().data['station_enabled'])

    def test_movies_are_independent_and_intro_plays_by_default(self):
        movies = self.root / 'AI-Upscale'
        movies.mkdir()
        for i in range(6):
            (movies / f'MV{i:03}.mp4').write_bytes(b'video')
        with patch.dict(os.environ, {'SS_MOVIE_HD': 'old', 'SS_SKIP_BOOT': '1'}):
            for enabled in (False, True):
                settings = dict(station_enabled=enabled, upscale_folder=str(movies))
                base, original, _ = self.launch(**settings)
                cmd, upscaled, _ = self.launch(**settings, upscale_enabled=True)
                self.assertEqual(cmd[0], str(self.station.binary))
                self.assertEqual(cmd[cmd.index('--config') + 1], str(self.station.config))
                self.assertEqual(cmd[cmd.index('--save-file') + 1], base[base.index('--save-file') + 1])
                self.assertEqual('SS_GAMEPLAY' in upscaled, not enabled)
                self.assertEqual('SS_NATIVE_DATA' in upscaled, enabled)
                self.assertNotIn('SS_MOVIE_HD', original)
                self.assertEqual(upscaled['SS_MOVIE_HD'], str(movies.resolve()))
                self.assertNotIn('SS_SKIP_BOOT', upscaled)
                self.assertEqual(original.get('SS_MOD_SIGNATURE'), upscaled.get('SS_MOD_SIGNATURE'))
                self.assertEqual(self.launch(**settings, skip=True)[1]['SS_SKIP_BOOT'], '1')
        with self.assertRaisesRegex(ValueError, 'AI-Upscale'):
            self.launch(upscale_enabled=True, upscale_folder='')

    def test_upgrade_prefers_current_runtime_over_legacy_station(self):
        runtime = Station(self.root / 'game/NativeVS')
        (runtime.root / 'Core').mkdir(parents=True)
        for path in (self.station.binary, self.station.config):
            shutil.copy2(path, runtime.root / path.name)
        self.assertEqual(launcher.station_install().root, runtime.root)
        window = launcher.LauncherWindow()
        self.addCleanup(window.close)
        self.assertTrue(window.split_content)
        self.assertTrue(window.upscale.isEnabled())
        runtime.binary.unlink()
        self.assertEqual(launcher.station_install().root, self.station.root)

    def test_resume_is_explicit_and_slot_specific(self):
        store = launcher.slots(True)
        with self.assertRaises(FileNotFoundError):
            self.launch(resume=True)
        store.checkpoint(1).write_bytes(b'resume')
        self.window._refresh_slots()
        self.assertTrue(self.window.station_resume.isEnabled())
        self.window.station_resume.setChecked(True)
        resumed = self.launch(resume=True)[1]
        self.assertEqual(resumed['SS_RESUME_VS'],'1')
        self.assertEqual(resumed['SS_SKIP_BOOT'],'1')
        self.assertNotIn('SS_RESUME_VS',self.launch()[1])
        self.window._select_slot(3)
        self.assertFalse(self.window.station_resume.isChecked())
        self.assertFalse(self.window.station_resume.isEnabled())
        self.assertNotEqual(store.backups(1),store.backups(3))

    def test_resume_replays_the_original_intro_setting(self):
        save = launcher.slots(True).file(1)
        marker = save.with_suffix('.sav.intro')
        checkpoint = save.with_suffix('.sav.resume')
        with patch.object(launcher.subprocess, 'Popen', side_effect=OSError('not started')):
            with self.assertRaisesRegex(OSError, 'not started'):
                self.window.model.launch(self.image, dict(self.window._settings(), skip=False), self.window.log)
        self.assertFalse(marker.exists())
        self.assertNotIn('SS_SKIP_BOOT', self.launch(skip=False)[1])
        checkpoint.write_bytes(b'with intro')
        self.assertNotIn('SS_SKIP_BOOT', self.launch(skip=True, resume=True)[1])
        self.launch(skip=True)
        self.assertNotIn('SS_SKIP_BOOT', self.launch(skip=True, resume=True)[1])
        self.assertEqual(checkpoint.read_bytes(), b'with intro')
        checkpoint.unlink()
        self.assertEqual(self.launch(skip=True)[1]['SS_SKIP_BOOT'], '1')
        self.assertFalse(marker.exists())
        checkpoint.write_bytes(b'old checkpoint')
        self.assertEqual(self.launch(skip=False, resume=True)[1]['SS_SKIP_BOOT'], '1')
        self.assertEqual(checkpoint.read_bytes(), b'old checkpoint')

    def split_runtime(self):
        root = self.station.root
        start = root / 'Core/Players/SUBPROG/START.BIN'
        start.parent.mkdir(parents=True)
        shutil.copyfile(root / 'Players/SUBPROG/START.BIN', start)
        return root

    def test_resume_follows_the_station_profile_with_or_without_modes(self):
        root = self.split_runtime()
        self.window = launcher.LauncherWindow()
        self.addCleanup(self.window.close)
        self.window.station_folder.setText(str(root))
        self.window.modes_folder.setText(str(root))
        self.window.station.setChecked(True)
        resume = self.window.station_resume
        for codes in ('S', 'MS'):
            self.window.modes.setChecked('M' in codes)
            store = launcher.slots(True, codes)
            _, env, _ = self.launch(skip=False)
            self.assertEqual(env['SS_CONTENT'], codes)
            self.assertEqual('SS_PLAY_MODES' in env, 'M' in codes)
            self.assertEqual(Path(env['SS_VS_OPTIONS_DIR']), store.file(1).parent)
            self.assertTrue(store.file(1).with_suffix('.sav.intro').is_file())
            store.checkpoint(1).write_bytes(codes.encode())
            self.window._refresh_slots()
            self.assertTrue(resume.isEnabled())
            resume.setChecked(True)
            self.window._refresh_slots()
            self.assertTrue(resume.isChecked())
            _, replay, _ = self.launch(skip=True, resume=True)
            self.assertEqual(replay['SS_RESUME_VS'], '1')
            self.assertNotIn('SS_SKIP_BOOT', replay)
            self.assertEqual(replay['SS_MOD_SIGNATURE'], env['SS_MOD_SIGNATURE'])
        self.window.modes.setChecked(False)
        self.assertTrue(resume.isEnabled())
        self.assertFalse(resume.isChecked())
        self.window.modes.setChecked(True)
        resume.setChecked(True)
        self.window.station.setChecked(False)
        self.assertFalse(resume.isEnabled())
        self.assertFalse(resume.isChecked())
        self.launch(skip=False)
        store = launcher.slots(True, 'M')
        self.assertFalse(store.file(1).with_suffix('.sav.intro').exists())
        store.checkpoint(1).write_bytes(b'wrong profile')
        self.window._refresh_slots()
        self.assertFalse(resume.isEnabled())
        with self.assertRaisesRegex(ValueError, 'Enable Station Square'):
            self.launch(resume=True)

    def test_remix_art_is_optional_as_a_set_and_mounted_only_with_modes(self):
        root = self.split_runtime()
        modes = dict(station_enabled=False, modes_enabled=True, modes_folder=str(root))
        _, legacy, old = self.launch(**modes)
        self.assertNotIn('SS_SPACE_ART', legacy)
        self.assertFalse((old / 'Spaces').exists())

        art = root / 'Spaces'
        art.mkdir()
        names = {stem + '.png' for stem in SPACE_ART}
        self.assertEqual(len(names), 13)
        for name in names - {'weight.png'}:
            (art / name).write_bytes(name.encode())
        with self.assertRaisesRegex(ValueError, 'weight.png'):
            self.launch(**modes)
        (art / 'weight.png').write_bytes(b'weight.png')
        (art / 'unrelated.png').write_bytes(b'ignored')
        _, env, work = self.launch(**modes)
        self.assertEqual(env['SS_SPACE_ART'], str((work / 'Spaces').resolve()))
        self.assertNotIn('SS_EDITOR', env)
        self.assertNotEqual(env['SS_MOD_SIGNATURE'], legacy['SS_MOD_SIGNATURE'])
        self.assertEqual({p.name for p in (work / 'Spaces').iterdir()}, names)
        for name in names:
            self.assertEqual((work / 'Spaces' / name).read_bytes(), name.encode())
        with patch.dict(os.environ, {'SS_SPACE_ART': str(art), 'SS_EDITOR': '1'}):
            _, env, work = self.launch(station_folder=str(root))
        self.assertNotIn('SS_SPACE_ART', env)
        self.assertNotIn('SS_EDITOR', env)
        self.assertFalse((work / 'Spaces').exists())

    def test_hd_precedence_and_rollback(self):
        hd = self.root / 'HD'
        hd.mkdir()
        (hd/'override_000000000000000a.png').write_bytes(b'old')
        other = hd/'other_000000000000000B.png'
        other.write_bytes(b'HD')
        args = {'hd':True, 'pack':str(hd)}
        cmd, env, work = self.launch(**args)
        self.assertEqual(cmd.count('--texture-pack'),1)
        self.assertEqual(len(list(work.iterdir())),2)
        self.assertEqual((work/'tile_000000000000000a.png').read_bytes(),b'local')
        self.assertEqual((work/other.name).read_bytes(),b'HD')
        self.assertIn(';HD:',env['SS_MOD_SIGNATURE'])
        self.assertEqual(env['SS_TEXTURE_LAYERS'], '1')
        _, repeat, second = self.launch(**args)
        self.assertNotEqual(work, second)
        self.assertEqual(env['SS_MOD_SIGNATURE'], repeat['SS_MOD_SIGNATURE'])
        original_time = other.stat().st_mtime_ns
        os.utime(other, ns=(original_time, original_time + 10_000_000_000))
        self.assertNotEqual(self.launch(**args)[1]['SS_MOD_SIGNATURE'], env['SS_MOD_SIGNATURE'])
        failed = self.root/'failed'
        failed.mkdir()
        with patch.object(tempfile,'mkdtemp',return_value=str(failed)), \
                patch.object(launcher.subprocess,'Popen',side_effect=OSError('failed')), self.assertRaises(OSError):
            self.window.model.launch(self.image, {**self.window._settings(),**args}, self.window.log)
        self.assertFalse(failed.exists())
        self.assertEqual(other.read_bytes(),b'HD')

    def test_bundled_hd_without_external_pack_and_same_hash_priority(self):
        root = self.station.root
        overrides = root / 'HD/Textures'
        overrides.mkdir(parents=True)
        name = 'tile_000000000000000a.png'
        (overrides / name).write_bytes(b'station HD')
        (root / 'HD/City.z').write_bytes(b'city')
        outside = self.root / 'HD'
        outside.mkdir()
        (outside / name).write_bytes(b'base HD')
        (outside / 'extra_000000000000000b.png').write_bytes(b'base')
        for path, expected in (('', 1), (str(self.root / 'absent'), 1), (str(outside), 2)):
            _, env, work = self.launch(hd=True, pack=path)
            self.assertEqual(env['SS_MOD_HD'], '1')
            self.assertEqual(env['SS_TEXTURE_LAYERS'], '1')
            self.assertEqual((work/name).read_bytes(), b'station HD')
            self.assertEqual(len(list(work.iterdir())), expected)
        with patch.dict(os.environ, {'SS_MOD_HD': '1'}):
            cmd, env, work = self.launch(hd=False, pack=str(outside))
            self.assertNotIn('SS_MOD_HD', env)
            self.assertIsNone(work)
            self.assertIn(str(root / 'Textures'), cmd)
        self.window.station.setChecked(False)
        with self.assertRaisesRegex(ValueError, 'HD texture'):
            self.launch(hd=True, pack='')

    def test_external_data_does_not_replace_native_executables_or_config(self):
        source = fixture(self.root / 'downloads')
        self.window.station_folder.setText(str(source.root))
        cmd, env, _ = self.launch()
        self.assertEqual(cmd[0], str(self.station.binary))
        self.assertEqual(cmd[cmd.index('--config')+1], str(self.station.config))
        self.assertEqual(env['SS_NATIVE_DATA'], str(source.root.resolve()))
        self.assertNotIn(str(source.binary), cmd)
        source.binary.unlink()
        source.config.unlink()
        cmd, _, _ = self.launch()
        self.assertEqual(cmd[0], str(self.station.binary))
        runtime = self.root / 'app/game/NativeVS'
        runtime.mkdir(parents=True)
        for path in (self.station.binary, self.station.config):
            shutil.copy2(path, runtime / path.name)
        installed = Station.locate(self.root / 'app', None)
        with self.assertRaisesRegex(ValueError, 'Choose'):
            installed.validate()
        for name in CITY_RACE:
            with self.assertRaises(FileNotFoundError) as missing:
                installed.with_data(source.root).validate()
            self.assertIn(name, str(missing.exception).replace('\\', '/'))
            (source.root / name).write_bytes(b'race')
        installed.with_data(source.root).validate()

    def test_ntsc_language_is_per_profile_and_requires_translation(self):
        root = self.root / 'Russian'
        (root / 'Textures').mkdir(parents=True)
        (root / 'Textures/label_000000000000000b.png').write_bytes(b'ru')
        self.enterContext(patch.object(launcher, 'ntsc_resources', return_value=self.root / 'Language'))
        self.enterContext(patch.object(Station, 'translation', return_value=root))
        mount = self.enterContext(patch.object(launcher.ntsc_language, 'mount_menu'))
        window = self.window
        window.station.setChecked(False)
        window.russian.setChecked(True)
        _, env, tmp = self.launch(hd=False)
        marker = window.model.language_slot
        self.assertEqual(marker, launcher.slots().file(1).with_suffix('.language'))
        self.assertEqual(env['SS_RU_DATA'], str(root))
        self.assertEqual(env['SS_NTSC_MENU'], str(tmp / 'Language'))
        window.process = Mock()
        window.process.poll.return_value = 78
        with patch.object(window, 'launch_game') as again:
            window._poll_process()
            again.assert_called_once_with(language_reload=True)
        self.assertEqual(marker.read_bytes(), b'0\n')
        cmd, env, _ = self.launch(hd=False)
        self.assertNotIn('SS_RU_DATA', env)
        self.assertNotIn('--texture-pack', cmd)
        self.assertIn('SS_NTSC_MENU', env)
        self.assertIsNone(mount.call_args.args[4])
        window._select_slot(2)
        self.assertIn('SS_RU_DATA', self.launch(hd=False)[1])
        window.russian.setChecked(False)
        window._select_slot(1)
        self.assertNotIn('SS_NTSC_MENU', self.launch(hd=False)[1])
        self.assertIsNone(window.model.language_slot)
        self.assertEqual(marker.read_bytes(), b'0\n')

    def test_russian_sd_hd_station_online_and_disable(self):
        root = self.root / 'Russian'
        for name, size in (('boot.ru', 11399), ('Files/MISCDATA/KANJ.BIN', 259880),
                           ('Files/SUBPROG/START.BIN', 19468), ('Station/SUBPROG/START.BIN', 38912)):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(bytes(size))
        hd = self.root / 'HD'
        hd.mkdir()
        (hd/'base_000000000000000b.png').write_bytes(b'old')
        (hd/'other_000000000000000c.png').write_bytes(b'HD')
        for layer in ('Textures','Textures-HD'):
            folder = root / layer
            folder.mkdir()
            (folder/'translated_000000000000000a.png').write_bytes(b'ru')
            (folder/'text_000000000000000b.png').write_bytes(layer.encode())
        self.window.russian_folder.setText(str(root))
        self.window.station_language.setCurrentIndex(0)
        self.window.russian.setChecked(True)
        self.assertEqual(self.window.station_language.currentData(), 'ru')
        self.window.station.setChecked(False)
        loading = root / 'Files/MISCDATA/BMTEX.BIN'
        loading.write_bytes(bytes(34149))
        with patch.object(station, 'BROKEN_BMTEX_SHA256', hashlib.sha256(loading.read_bytes()).hexdigest()):
            with self.assertRaisesRegex(ValueError, 'updated Russian-3.0.zip'):
                self.launch(hd=False)
            loading.write_bytes(b'1' * 34149)
            self.assertEqual(station.translation(root), root.resolve())
        cmd, env, tmp = self.launch(hd=False)
        self.assertIsNone(tmp)
        self.assertNotIn('SS_NATIVE_DATA', env)
        self.assertNotIn('SS_PLAY_MODES', env)
        self.assertNotIn('SS_EN_FONT', env)
        self.assertEqual(env['SS_RU_DATA'], str(root.resolve()))
        self.assertEqual(env['SS_GAMEPLAY'], '1')
        self.assertEqual(cmd[0], str(self.station.binary))
        self.assertEqual(cmd[cmd.index('--texture-pack')+1], str(root.resolve() / 'Textures'))
        self.window.station.setChecked(True)
        cmd, env, tmp = self.launch(hd=True, pack=str(hd), station_language='en')
        self.assertEqual(cmd.count('--texture-pack'), 1)
        self.assertEqual(len(list(tmp.iterdir())), 3)
        self.assertEqual((tmp/'tile_000000000000000a.png').read_bytes(), b'local')
        self.assertEqual((tmp/'text_000000000000000b.png').read_bytes(), b'Textures-HD')
        self.assertEqual(env['SS_NATIVE_LANG'], 'ru')
        self.assertIn(';RU:', env['SS_MOD_SIGNATURE'])
        self.assertNotIn('SS_GAMEPLAY', env)
        self.assertEqual(env['SS_TEXTURE_LAYERS'], '1')
        (self.station.root / 'HD').mkdir()
        (self.station.root / 'HD/City.z').write_bytes(b'city')
        _, local, mixed = self.launch(hd=True, pack='')
        self.assertEqual(local['SS_MOD_HD'], '1')
        self.assertEqual((mixed/'text_000000000000000b.png').read_bytes(), b'Textures-HD')
        (root/'Textures-HD/text_000000000000000b.png').write_bytes(b'changed')
        updated = self.launch(hd=True, pack=str(hd), station_language='en')[1]
        self.assertNotEqual(updated['SS_MOD_SIGNATURE'], env['SS_MOD_SIGNATURE'])
        cmd, env, _ = self.launch(players=2)
        self.assertNotIn('SS_RU_DATA', env)
        self.assertNotIn('--texture-pack', cmd)
        self.assertEqual(cmd[0], str(self.base))
        (root/'boot.ru').unlink()
        with self.assertRaisesRegex(ValueError, 'boot.ru'):
            self.launch()
        self.window.russian.setChecked(False)
        self.assertEqual(self.window.station_language.currentData(), 'en')
        self.window.station.setChecked(False)
        cmd, env, _ = self.launch(hd=True, pack=str(hd))
        self.assertEqual(cmd[0], str(self.base))
        self.assertNotIn('SS_RU_DATA', env)
        self.assertEqual(cmd[cmd.index('--texture-pack')+1],str(hd))

    def test_missing_data_does_not_fall_back(self):
        (self.station.root / 'Light/City.z').unlink()
        with self.assertRaisesRegex(FileNotFoundError, 'City.z'):
            self.launch()

    def test_online_is_opt_in_and_checked_again_before_start(self):
        self.enterContext(patch.dict(os.environ, {'SS_STATION_LAN_V1':'1','SS_PLAY_MODES':'1','SS_NATIVE_DATA':'old'}))
        cmd, env, work = self.launch(players=2)
        self.assertEqual(cmd[0], str(self.base))
        self.assertEqual(env['SS_ONLINE_PLAYERS'],'2')
        self.assertNotIn('SS_NATIVE_DATA',env)
        self.assertNotIn('SS_STATION_LAN_V1',env)
        self.assertIn(str(work/'Quick.sav'),cmd)
        station = self.window.model.station_client()
        key = station.lan_key()
        self.assertLessEqual(len('USA-5.0-'+key),96)
        cmd, env, work = self.launch(players=2,lan_key=key)
        self.assertEqual(cmd[0],str(station.lan_binary))
        self.assertIn(str(work/'Quick.sav'),cmd)
        self.assertEqual(env['SS_STATION_LAN_V1'],'1')
        self.assertEqual(env['SS_VS_OPTIONS_DIR'],str(work))
        self.assertNotIn('SS_PLAY_MODES',env)
        self.assertNotIn('SS_RESUME_VS',env)
        (station.root/'MAPDATA/ST0.MDL').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'changed'):
            self.launch(players=2,lan_key=key)
        station.binary.write_bytes(b'old executable')
        with self.assertRaisesRegex(ValueError,'does not support LAN'):
            station.lan_key()

    def test_reconnect_checks_the_installed_mod_before_opening_a_socket(self):
        online = self.window.online
        self.enterContext(patch.object(online, 'show_overlay'))
        board = self.station.root / 'MAPDATA/ST0.MDL'
        for path, replacement, error in ((board, b'other', 'changed'), (board, None, 'ST0.MDL'),
                                         (self.station.lan_binary, None, 'changed')):
            with self.subTest(path=path.name, replacement=replacement):
                original = path.read_bytes()
                online.lan_key = self.window.model.station_client().lan_key()
                online.match = Mock(running=True, received=17)
                online.ticket = 'ticket'
                online.lost('Connection closed.')
                self.assertTrue(online.retry.isActive())
                if replacement is None:
                    path.unlink()
                else:
                    path.write_bytes(replacement)
                with patch.object(online, 'open_socket') as connect:
                    online.reconnect()
                    connect.assert_not_called()
                self.assertIn(error, online.status.text())
                self.assertIsNone(online.match)
                self.assertFalse(online.retry.isActive())
                self.assertFalse(online.ticket)
                path.write_bytes(original)

    def test_mounted_disc_files_must_match_their_paths(self):
        start = self.station.root / 'Players/SUBPROG/START.BIN'
        original = self.root / 'START.BIN'
        start.rename(original)
        try:
            start.symlink_to(original)
        except OSError as error:
            self.skipTest(f'Symbolic links unavailable: {error}')
        issues = launcher.LauncherModel.preflight(self.image, self.station)
        self.assertIn('START.BIN',issues[0])
        with self.assertRaisesRegex(ValueError,'linked file'):
            self.window.model.station_client().lan_key()

    def test_preflight_validates_the_selected_runtime(self):
        with patch.object(launcher.LauncherModel, 'executable', return_value=None):
            self.assertTrue(launcher.LauncherModel.preflight(self.image))
            self.assertFalse(launcher.LauncherModel.preflight(self.image, self.station))
            (self.station.root / 'Players/SUBPROG/START.BIN').unlink()
            self.assertFalse(launcher.LauncherModel.preflight(self.image, upscale=True))
            issues = launcher.LauncherModel.preflight(self.image, self.station)
            self.assertIn('START.BIN',issues[0])

    def test_lan_reveals_local_server_and_restores_the_original_choice(self):
        online = self.window.online
        self.window.tabs.setCurrentWidget(online.page)
        online.shared='wss://example.invalid'
        online.advanced.setChecked(False)
        online.server.setText(online.shared)
        online.station_lan.setChecked(True)
        self.assertTrue(online.advanced.isChecked())
        self.assertFalse(online.advanced.isEnabled())
        self.assertEqual(online.server.text(), 'ws://127.0.0.1:27888')
        self.assertIn('Station Square Classic',self.window.footer_status.text())
        online.station_lan.setChecked(False)
        self.assertFalse(online.advanced.isChecked())
        self.assertEqual(online.server.text(),online.shared)

    def test_import_only_valid_rules(self):
        env = {}
        import_rules({'cpu_level':3, 'rule_presets':{'broken':{'cpu_speed':-4}},
                      'spaces':{'0/1':[1, 2, 10, 100, 1, 0, 3, 0], '6/1':[]}}, env)
        self.assertTrue(env['SS_VS_IMPORT'].startswith('1 4 10 100 '))
        self.assertNotIn('broken',env['SS_VS_IMPORT'])
        self.assertEqual(env['SS_SPACES_0'],'1,1,2,10,100,1,0,3,0;')
        self.assertNotIn('SS_SPACES_6',env)
