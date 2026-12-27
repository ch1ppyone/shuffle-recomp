"""Run USA mini-games and story events against an extracted local retail disc."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ROUTES = json.loads((ROOT / "launcher/assets/routes.json").read_text())
SCENES = [key for key in ROUTES if re.fullmatch(r"(?:[CS]?MG|EVP)\d+", key)]


def check(args, key):
    _, _, variables, buttons = ROUTES[key]
    presses = [f"{button}@{1000 + 50 * i}" for i, button in enumerate(buttons)]
    presses.append("a@1350")
    presses.extend(f"a@{frame}" for frame in range(1670, args.frames, 107))
    with tempfile.TemporaryDirectory(prefix="shuffle-route-") as work:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("SS_", "DREAM_"))}
        env.update(variables, HOME=work, SS_DEBUG_MENU="1", SS_SKIP_BOOT="1", SS_QUICK_FRAMES="1375",
                   SS_ORIGINAL="1", SS_LAUNCHER="1", DREAM_TRACE_UNTRANSLATED="1",
                   DREAMCOMP_SETTINGS=str(Path(work) / "settings.ini"))
        result = subprocess.run(
            [args.binary, "--config", args.binary.with_name("sonicshuffle.toml"),
             "--disc", args.disc, "--save-file", Path(work) / "test.sav",
             "--unthrottled", "--no-audio", "--rtc-seed", "123456789",
             "--press", ",".join(presses), "--max-frames", str(args.frames),
             "--dump", "0x8c500000:256"],
            cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, errors="replace", timeout=240)
    log = result.stdout
    for line in log.splitlines():
        if line.startswith("fault:"):
            return line
    checks = ("stop: frame limit", f" {args.frames} frames,", "traps: 0", "untranslated call targets: 0")
    if result.returncode or not all(item in log for item in checks):
        return f"exit {result.returncode}, incomplete run or runtime error\n{log[-1000:]}"
    # A title screen can keep running after an incorrect shortcut. Verify the loaded module.
    words = re.findall(r"^8c5000[0-9a-f]0:((?: [0-9a-f]{8}){4})$", log, re.M)
    actual = b"".join(int(w, 16).to_bytes(4, "little") for row in words for w in row.split())
    with (ROOT / "extracted/disc/fs/SUBPROG" / (key + ".BIN")).open("rb") as module:
        if len(actual) != 256 or actual != module.read(256):
            return "unexpected overlay at the frame limit"
    return None


def run_checked(args, key):
    try:
        return check(args, key)
    except (OSError, subprocess.TimeoutExpired) as error:
        return str(error)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("disc", type=Path)
    parser.add_argument("scenes", nargs="*")
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--frames", type=int, default=5650)
    args = parser.parse_args()
    args.binary = args.binary.resolve(strict=True)
    args.disc = args.disc.resolve(strict=True)
    scenes = args.scenes or SCENES
    if args.jobs < 1 or args.frames < 1700 or not scenes or set(scenes) - set(SCENES):
        parser.error("Use a known USA route, at least one worker and at least 1700 frames.")
    failed = 0
    with ThreadPoolExecutor(args.jobs) as workers:
        for key, issue in zip(scenes, workers.map(lambda key: run_checked(args, key), scenes)):
            print(key, issue or "PASS", flush=True)
            failed += issue is not None
    print(f"{len(scenes) - failed}/{len(scenes)} passed at {args.frames} frames")
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
