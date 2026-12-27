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
        self.assertLessEqual(w.width(),1280)
        self.assertLessEqual(w.height(),800)
        w._save_settings()
        self.assertEqual(launcher.LauncherModel().data['aspect'], '16:10')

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
