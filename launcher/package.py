#!/usr/bin/env python3
"""Build a redistributable launcher around an already-built native port.

The native game is deliberately copied beside the launcher; the original disc
image is never copied or embedded. Run this on the target OS so PyInstaller
bundles that platform's Qt and Python runtime.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--game", type=Path, required=True, help="built native game executable")
    parser.add_argument("--europe", type=Path, help="European executable beside its sonicshuffle.toml")
    parser.add_argument("--japan", type=Path, help="Japanese executable beside its sonicshuffle.toml")
    parser.add_argument("--libchdr", type=Path, help="shared libchdr for reading CHD images")
    parser.add_argument("--output", type=Path, default=ROOT / "release")
    parser.add_argument("--cdirip", type=Path, help="optional cdirip executable for CDI images")
    args = parser.parse_args()
    game = args.game.resolve()
    output = args.output.resolve()
    files = {}
    for region, executable in (("USA", game), ("Europe", args.europe), ("Japan", args.japan)):
        if executable is None:
            continue
        directory = Path("game") if region == "USA" else Path("game") / region
        config = (ROOT / "game" if region == "USA" else executable.parent) / "sonicshuffle.toml"
        if not config.is_file() or tomllib.loads(config.read_text(encoding="utf-8"))["game"]["region"] != region:
            parser.error(f"expected a {region} game profile at {config}")
        files[directory / game.name] = executable
        files[directory / config.name] = config
        if sys.platform == "win32":
            files[directory / "SDL3.dll"] = game.with_name("SDL3.dll")
    if args.libchdr:
        files[Path("tools") / args.libchdr.name] = args.libchdr
    if args.cdirip:
        files[Path("tools") / ("cdirip.exe" if sys.platform == "win32" else "cdirip")] = args.cdirip
    for source in files.values():
        if not source.is_file():
            parser.error(f"missing release input: {source}")

    output.mkdir(parents=True, exist_ok=True)
    work = output / ".pyinstaller"
    icon: Path | None = None
    if sys.platform == "darwin" and (ROOT / "launcher/icons/SonicShuffleLauncher.icns").is_file():
        icon = ROOT / "launcher/icons/SonicShuffleLauncher.icns"
    elif sys.platform == "win32" and (ROOT / "launcher/icons/SonicShuffleLauncher.ico").is_file():
        icon = ROOT / "launcher/icons/SonicShuffleLauncher.ico"
    launcher_name = "Sonic Shuffle Recompiled" if sys.platform == "darwin" else "SonicShuffleLauncher"
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--onefile",
        "--hidden-import",
        "pkgutil",
        "--paths", str(ROOT / "dreamcomp/engine/tools/dcdisc"),
        "--hidden-import", "dcdisc.chd",
        "--hidden-import", "dcdisc.gdi",
        "--hidden-import", "dcdisc.cue",
        "--hidden-import", "dcdisc.iso9660",
        "--collect-all",
        "PyQt6",
        "--name",
        launcher_name,
        "--distpath",
        str(output),
        "--workpath",
        str(work),
        "--specpath",
        str(work),
        str(ROOT / "launcher" / "launcher.py"),
    ]
    if icon is not None:
        command[command.index(str(ROOT / "launcher" / "launcher.py")):command.index(str(ROOT / "launcher" / "launcher.py"))] = ["--icon", str(icon)]
    subprocess.run(command, check=True, cwd=ROOT)

    shutil.copy2(ROOT / "recomplauncher.json", output)
    if sys.platform == "darwin":
        bundle = output / f"{launcher_name}.app"
        game_dir = bundle / "Contents" / "Resources" / "game"
    else:
        game_dir = output / "game"
        bundle = output / (f"{launcher_name}.exe" if sys.platform == "win32" else launcher_name)
    shutil.copytree(ROOT / 'launcher/assets', game_dir.parent / 'launcher/assets', dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('*.pid', '*.tmp', 'temporary-server.*', '.DS_Store'))
    (game_dir.parent / 'docs/images').mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / 'docs/images/logo.png', game_dir.parent / 'docs/images/logo.png')
    icon_source = ROOT / "launcher" / "icon.svg"
    if icon_source.is_file():
        shutil.copy2(icon_source, game_dir.parent / "icon.svg")
    icon_files = ROOT / "launcher" / "icons"
    if icon_files.is_dir():
        shutil.copytree(icon_files, game_dir.parent / "icons", dirs_exist_ok=True)
    for relative, source in files.items():
        dest = game_dir.parent / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)
        if sys.platform != "win32" and dest.name in (game.name, "cdirip"):
            dest.chmod(dest.stat().st_mode | 0o111)
    if sys.platform.startswith("linux"):
        shutil.copy2(ROOT / "launcher/LINUX.md", output / "LINUX.md")
    if sys.platform == "win32" or sys.platform.startswith("linux"):
        for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
            shutil.copy2(ROOT / name, output / name)
        if args.cdirip:
            shutil.copytree(ROOT / "third_party/cdirip", output / "source/cdirip",
                            dirs_exist_ok=True, ignore=shutil.ignore_patterns("*.o", "*.exe", "cdirip"))
    shutil.rmtree(work, ignore_errors=True)
    print(f"Release bundle: {bundle}")
    print("No disc image or extracted game data was copied.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
