#!/usr/bin/env python3
"""Archive a packaged launcher, rejecting game data, saves and signing keys."""
from __future__ import annotations

import argparse
import os
import tarfile
import zipfile
from pathlib import Path


FORBIDDEN = (
    ".chd", ".raw", ".img", ".gdi", ".cdi", ".cue", ".iso", ".bin", ".pvr", ".mdl", ".pvm", ".sfd",
    ".sav", ".vmu", ".resume", ".sqlite", ".sqlite3", ".key", ".pem", ".p12",
    ".pfx", ".jks", ".keystore", ".env", ".db", ".mdt",
)


def package_files(directory: Path) -> list[Path]:
    paths = sorted(directory.rglob("*"))
    for path in paths:
        name = path.name.lower()
        if (name.endswith(FORBIDDEN) or ".sav." in name
                or any(marker in name for marker in (".sqlite-", ".sqlite3-", ".db-"))
                or name in {"local.properties", ".dreamcomp", "extracted"}):
            raise SystemExit(f"refusing to archive game or private data: {path}")
        if path.is_symlink():
            link = Path(os.readlink(path))
            if link.anchor:
                raise SystemExit(f"absolute link in package: {path}")
            target = path.parent
            try:
                # Even a link back into the package via its old name breaks on rename.
                for part in link.parts:
                    target = (target / part).resolve(strict=True)
                    if target != directory and directory not in target.parents:
                        raise SystemExit(f"link outside package: {path}")
            except (OSError, RuntimeError) as error:
                raise SystemExit(f"invalid link: {path}: {error}") from error
            if target == path.parent or target in path.parent.parents:
                raise SystemExit(f"recursive link in package: {path}")
        elif not path.is_dir() and not path.is_file():
            raise SystemExit(f"unsupported file type: {path}")
    return paths


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    directory = args.directory.resolve()
    output = args.output.resolve()
    if not directory.is_dir():
        parser.error(f"not a directory: {directory}")
    if output == directory or directory in output.parents or args.output.is_symlink():
        parser.error("output must be a regular file outside the package")
    if output.exists() and (not output.is_file() or output.stat().st_nlink > 1):
        parser.error("output must be a regular file without hard links")
    paths = package_files(directory)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.suffix.lower() == ".zip":
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in paths:
                name = path.relative_to(directory.parent).as_posix()
                if path.is_symlink():
                    # Preserve framework aliases in macOS bundles, including directories.
                    info = zipfile.ZipInfo(name)
                    info.create_system = 3
                    info.external_attr = path.lstat().st_mode << 16
                    archive.writestr(info, os.fsencode(os.readlink(path)))
                else:
                    archive.write(path, name)
    else:
        with tarfile.open(output, "w:gz", dereference=False) as archive:
            archive.add(directory, arcname=directory.name, recursive=False)
            for path in paths:
                archive.add(path, arcname=path.relative_to(directory.parent).as_posix(), recursive=False)
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
