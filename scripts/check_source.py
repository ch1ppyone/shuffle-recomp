"""Audit the Git source set, including files eligible for the next commit."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PRIVATE_DIRS = {
    ".dreamcomp", ".deps", ".venv", "extracted", "gen", "generated", "graphify-out",
    "__pycache__", ".pytest_cache",
}
EXCLUDED = {
    ".bin", ".cdi", ".xdelta", ".chd", ".cue", ".gdi", ".iso", ".pvr", ".pvm", ".mdl", ".mdt", ".sfd", ".dat",
    ".sav", ".vmu", ".resume", ".sqlite", ".sqlite3", ".db", ".pem", ".key", ".jks", ".keystore", ".p12", ".env",
    ".sscompat", ".sslang", ".mesh", ".pcm", ".adx", ".mp4", ".wav", ".ogg", ".mp3",
    ".raw", ".cso", ".gcz", ".img", ".pkg", ".dmg", ".o", ".a", ".obj",
    ".apk", ".exe", ".dll", ".so", ".dylib", ".zip", ".7z", ".log", ".pyc",
}


def audit(root):
    # The engine tests need tiny SH-4 programs and one synthetic disc.
    fixtures = {}
    for line in (root / "scripts/fixtures.sha256").read_text().splitlines():
        digest, name = line.split("  ", 1)
        fixtures[name] = digest
    paths = subprocess.check_output(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=root)
    for name in os.fsdecode(paths).split("\0")[:-1]:
        path = root / name
        if path.is_symlink():
            yield f"source symlink: {name}"
        elif not path.is_file():
            continue  # locally deleted
        elif name in fixtures:
            if hashlib.sha256(path.read_bytes()).hexdigest() != fixtures.pop(name):
                yield f"modified test fixture: {name}"
        elif (PRIVATE_DIRS.intersection(Path(name.lower()).parts)
              or path.suffix.lower() in EXCLUDED or ".sav." in path.name.lower()
              or path.name in {".env", ".DS_Store", "local.properties", "jp_boot.inc", "eu_labels.h"}
              or name.startswith("launcher/assets/temporary-server.")):
            yield f"local or binary file: {name}"
    for name in fixtures:
        yield f"missing test fixture: {name}"


if __name__ == "__main__":
    errors = list(audit(ROOT))
    if errors:
        sys.exit("\n".join(errors))
    print("Source audit passed.")
