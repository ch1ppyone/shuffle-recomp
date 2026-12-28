"""Offscreen controller/preset checks for the Qt launcher."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication
from . import launcher
from .pad_navigation import navigate, RB, LB, SOUTH, EAST, DOWN, START


class Handheld(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for key, value in (("data_dir", Path(tmp.name)), ("workspace", None)):
            change = patch.object(launcher, key, return_value=value)
            change.start()
            self.addCleanup(change.stop)
        self.w = launcher.LauncherWindow()
        self.w.show()
        self.app.processEvents()
        self.addCleanup(self.w.close)

    def test_preset(self):
        w = self.w
        w.tabs.setCurrentWidget(w.video_tab)
        w.deck_button.setFocus()
        self.app.processEvents()
        navigate(w, SOUTH)
        s = w._settings()
        self.assertEqual((s['aspect'],s['height'],s['af'],s['msaa']), ('16:10',800,4,1))
        self.assertTrue(s['fullscreen'] and s['edges'])
        self.assertEqual(s['interpolation'], 'smooth60')
        self.assertIn('1280 × 800',w.scale_box.currentText())
        cmd, env = [], {}
        launcher.configure_game(s,cmd,env)
        self.assertIn('--wide-view', cmd)
        self.assertEqual(cmd[cmd.index('--render-aspect')+1], '1.6')
        self.assertEqual(cmd[cmd.index('--height')+1], '800')
        self.assertEqual(env['SS_AF'],'4')
        self.assertEqual(env['SS_LOW_POWER'], '0')
        self.assertLessEqual(w.width(),1280)
        self.assertLessEqual(w.height(),800)
        w._save_settings()
        self.assertEqual(launcher.LauncherModel().data['aspect'], '16:10')

    def test_fast_preset_after_handheld(self):
        self.w._apply_deck_preset()
        self.w._apply_fast_preset()
        settings = self.w._settings()
        self.assertEqual((settings['scale'], settings['height'], settings['msaa']), (1, 0, 1))
        self.assertEqual(settings['interpolation'], 'off')
        env = {}
        launcher.configure_game(settings, [], env)
        self.assertEqual((env['SS_AF'], env['SS_EDGE_AA']), ('1', '0'))
        self.assertEqual(env['SS_LOW_POWER'], '1')
        for key, value in (('scale', 2), ('height', 800), ('msaa', 4), ('af', 4),
                           ('edges', True), ('interpolation', 'smooth60')):
            with self.subTest(key=key):
                launcher.configure_game({**settings, key: value}, [], env)
                self.assertEqual(env['SS_LOW_POWER'], '0')

    def test_crash_after_successful_vulkan_probe(self):
        self.w.log.write("window: SDL_CreateWindow: Installed Vulkan doesn't implement the VK_KHR_surface extension")
        self.w.log.write("vulkan: OK — Vulkan OK: 1 device(s), VK_KHR_surface present.")
        self.w.log.write("--- game output ---")
        self.w.log.write("window: presenting through Vulkan swapchain")
        self.w.log.write("crash: exception 0xC0000005 at ucrtbase.dll")
        with patch.object(launcher.QMessageBox, 'warning') as warning:
            self.w._show_failure_dialog(3221225477, 5.1)
        message = warning.call_args.args[2]
        self.assertIn('ucrtbase.dll', message)
        self.assertIn('access violation (0xC0000005)', message)
        self.assertNotIn('VK_KHR_surface', message)
        self.assertNotIn('VM guest tools', message)

    def test_missing_vulkan_surface(self):
        self.w.log.write("--- game output ---")
        self.w.log.write("window: SDL_CreateWindow: Installed Vulkan doesn't implement the VK_KHR_surface extension")
        with patch.object(launcher.QMessageBox, 'warning') as warning:
            self.w._show_failure_dialog(2, 1.0)
        self.assertIn('VM guest tools', warning.call_args.args[2])

    def test_navigation(self):
        w=self.w
        w.tabs.setCurrentIndex(0)
        navigate(w,RB)
        self.assertEqual(w.tabs.currentIndex(),1)
        navigate(w,LB)
        self.assertEqual(w.tabs.currentIndex(),0)
        navigate(w,DOWN)
        navigate(w,EAST)
        self.assertIs(w.tabs.currentWidget(),w.game_tab)
        self.assertFalse(w.launch_button.isEnabled())
        navigate(w,START)
        self.assertIsNone(w.process)
