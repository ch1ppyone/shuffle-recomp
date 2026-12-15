"""Copy only the files needed to operate the standalone relay."""
from pathlib import Path
import shutil
import sys

root = Path(__file__).resolve().parents[1]
dst = Path(sys.argv[1]) / 'OnlineServer'
for file in ('launcher/relay.py', 'launcher/ONLINE.md', 'server/Dockerfile',
             'server/Dockerfile.dockerignore', 'server/compose.yaml', 'server/requirements.txt',
             'LICENSE', 'THIRD_PARTY_NOTICES.md'):
    (dst / file).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(root / file, dst / file)
