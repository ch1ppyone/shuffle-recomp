"""Simulate the desktop SDK writing its JSON settings before starting the launcher."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PyQt6.QtWidgets import QApplication
from . import launcher

ROOT = Path(__file__).resolve().parents[1]


class ManagedProfile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_external_profile(self):
        manifest = json.loads((ROOT / "recomplauncher.json").read_text())
        config, = manifest["config"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "Portable profile"
            root.mkdir()
            with patch.dict(os.environ, RECOMPLAUNCHER_DATA=str(root)):
                def expand(path):
                    return Path(path.replace("{data}", str(root)))

                self.assertEqual(expand(config["file"][0]["path"]), launcher.settings_file())
                self.assertEqual(config["game_path"], "disc")
                self.assertIsNone(launcher.workspace())
                self.assertFalse(list(launcher.legacy_files()))
                self.assertEqual(launcher.LauncherModel.image_cache(), root / "cache/images")
                # RecompLauncher parses each setting as a JSON literal before saving it.
                options = {}
                for setting in manifest["settings"]:
                    if "slider" in setting:
                        options[setting["slider"]["key"]] = 37
                    else:
                        for choice in setting["choices"]:
                            options.update({k: json.loads(v) for k, v in choice["set"].items()})
                launcher.settings_file().write_text(json.dumps(options))
                window = launcher.LauncherWindow()
                try:
                    settings = window._settings()
                    self.assertEqual({key: settings[key] for key in options}, options)
                    self.assertEqual(Path(window.online.settings.fileName()), root / "Online.ini")
                    command, env = [], {}
                    launcher.configure_game(settings, command, env)
                    self.assertEqual(Path(env["DREAMCOMP_SETTINGS"]), root / "Settings.ini")
                    save = Path(command[command.index("--save-file") + 1])
                    self.assertEqual(save, root / "Saves/Slot-3.sav")
                    backed_up = set(map(expand, manifest["saves"]))
                    self.assertEqual(backed_up, {save.parent, root / "StationSquare", window.online.save_root})
                    self.assertIn(root / "StationSquare", launcher.slots(True, "MR").file(2).parents)
                finally:
                    window.close()
