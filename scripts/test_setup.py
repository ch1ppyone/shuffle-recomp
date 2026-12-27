"""Run dc.py setup on the synthetic disc, without copyrighted game data."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

DREAMCOMP = Path(__file__).resolve().parents[1] / "dreamcomp"
DISC = DREAMCOMP / "engine/tools/dcdisc/tests/fixtures/synthetic.chd"
SHA1 = "f85710917664fdeb09f6ec56c784d73c1ea615f2"


class SetupTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.port = Path(tmp.name) / "port"
        (self.port / "game").mkdir(parents=True)
        self.boot = self.port / "game/extracted/fs/1ST_READ.BIN"
        self.overlay = self.port / "extracted/disc/fs/README.TXT"
        self.local = self.port / ".dreamcomp/local.json"

    def setup_disc(self, name="README.TXT", digest=SHA1):
        (self.port / "game/test.toml").write_text(
            f'[disc]\nsha1_1st_read = "{digest}"\n'
            f'[[relocations]]\nfile = "../extracted/disc/fs/{name}"\n')
        return subprocess.run(
            [sys.executable, "-B", DREAMCOMP / "tools/dc.py", "setup", self.port, "--disc", DISC],
            capture_output=True, text=True)

    def test_extract_and_repeat(self):
        for _ in range(2):
            result = self.setup_disc()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(self.boot.is_file())
            self.assertEqual(self.overlay.read_bytes(), b"synthetic test disc for dcdisc\n")
            self.assertEqual(json.loads(self.local.read_text())["disc"], str(DISC))

    def test_android_includes_untranslated_modules(self):
        manifest = self.port / "android/app/src/main/assets/data-manifest.txt"
        manifest.parent.mkdir(parents=True)
        manifest.write_text("game/test.toml\nextracted/disc/fs/README.TXT\n")
        result = self.setup_disc("1ST_READ.BIN")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.overlay.read_bytes(), b"synthetic test disc for dcdisc\n")

    def test_failed_setup_preserves_files(self):
        self.boot.parent.mkdir(parents=True)
        self.boot.write_bytes(b"previous")
        for result, reason in [(self.setup_disc(digest="0" * 40), "wrong release"),
                               (self.setup_disc("MISSING.BIN"), "MISSING.BIN"),
                               (self.setup_disc("../README.TXT"), "invalid disc overlay")]:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(reason, result.stderr)
            self.assertEqual(self.boot.read_bytes(), b"previous")
            self.assertFalse(self.local.exists())
            self.assertFalse(self.overlay.exists())

    def test_external_target_rejected_before_writing(self):
        outside = self.port.parent / "other"
        outside.mkdir()
        (self.port / "game/extracted").symlink_to(outside, target_is_directory=True)
        result = self.setup_disc()
        self.assertIn("external extraction", result.stderr)
        self.assertFalse(self.overlay.exists())
        self.assertEqual(list(outside.iterdir()), [])


class RegionTest(unittest.TestCase):
    def test_subprogram_inventory(self):
        import tomllib

        root = DREAMCOMP.parent

        def modules(folder):
            profile = tomllib.loads((root / folder / "sonicshuffle.toml").read_text())
            files = [Path(r["file"]).name for r in profile["relocations"] if "file" in r]
            self.assertEqual(len(files), len(set(files)))
            return profile["game"]["region"], set(files)

        # The PAL language selector is the only module absent from the NTSC discs.
        _, common = modules("regions/Japan")
        self.assertEqual(len(common), 87)
        self.assertEqual(modules("regions/Europe")[1], common | {"PALSEL.BIN"})
        region, active = modules("game")
        self.assertEqual(active, common | {"PALSEL.BIN"} if region == "Europe" else common)

    def test_usa_route_inventory(self):
        import re
        import tomllib

        root = DREAMCOMP.parent
        routes = json.loads((root / "launcher/assets/routes.json").read_text())
        profile = tomllib.loads((root / "game/sonicshuffle.toml").read_text())
        modules = {Path(r["file"]).stem for r in profile["relocations"] if "file" in r}
        scenes = {key for key in modules if re.fullmatch(r"(?:[CS]?MG|EVP)\d+", key)}
        shortcuts = {key for key, route in routes.items()
                     if any(name.startswith(("SS_MG_", "SS_EVENT_INDEX")) for name in route[2])}
        self.assertEqual(len(scenes), 66)
        self.assertEqual(shortcuts, scenes)

    def test_select_regional_profile(self):
        import shutil
        import tomllib

        root = DREAMCOMP.parent
        for region, product, count in (("Europe", "MK-5106050", 88), ("Japan", "HDR-0125", 87)):
            with self.subTest(region=region), tempfile.TemporaryDirectory() as temp:
                work = Path(temp)
                (work / "game").mkdir()
                (work / "scripts").mkdir()
                shutil.copytree(root / "regions", work / "regions")
                script = work / "scripts/prepare-region.py"
                shutil.copyfile(root / "scripts" / script.name, script)
                profile = work / "game/sonicshuffle.toml"
                shutil.copyfile(root / "game/sonicshuffle.toml", profile)
                command = [sys.executable, "-B", str(script), region]
                original = profile.read_bytes()
                if tomllib.loads(original.decode())["game"]["region"] != "USA":
                    self.skipTest("Region selection requires an unprepared USA source tree")
                profile.write_bytes(original + b"\n# local edits\n")
                self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
                self.assertTrue(profile.read_bytes().endswith(b"# local edits\n"))
                profile.write_bytes(original)
                subprocess.run(command, check=True)
                config = tomllib.loads(profile.read_text())
                self.assertEqual(config["game"]["product"], product)
                self.assertEqual(sum("file" in item for item in config["relocations"]), count)
                subprocess.run(command, check=True)
