import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest

from scripts.check_source import audit


class SourceAuditTest(unittest.TestCase):
    def test_only_exact_fixtures_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            (root / "scripts").mkdir()
            (root / "scripts/fixtures.sha256").write_text(hashlib.sha256(b"test").hexdigest() + "  test.bin\n")
            disc = root / "test.bin"
            disc.write_bytes(b"test")
            (root / "README.md").write_text("Russian localization and --mod")
            self.assertEqual(list(audit(root)), [])
            disc.write_bytes(b"changed")
            (root / "link").symlink_to(disc)
            (root / "save.sav.bak").touch()
            (root / "game.CHD").touch()
            (root / "Europe.sscompat").touch()
            (root / "gen").mkdir()
            (root / "gen/game.cpp").touch()
            subprocess.run(["git", "add", "-f", "game.CHD"], cwd=root, check=True)
            self.assertCountEqual(audit(root), [
                "local or binary file: Europe.sscompat", "local or binary file: gen/game.cpp",
                "modified test fixture: test.bin", "source symlink: link",
                "local or binary file: save.sav.bak", "local or binary file: game.CHD"])
            disc.unlink()
            self.assertIn("missing test fixture: test.bin", audit(root))
