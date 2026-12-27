"""Select a retail disc profile in a fresh source copy, before dc.py setup."""
import argparse
import hashlib
from pathlib import Path
import tomllib

ROOT = Path(__file__).resolve().parents[1]


def select(root, region):
    path = root / "game/sonicshuffle.toml"
    profile = (root / "regions" / region / path.name).read_bytes()
    if tomllib.loads(profile.decode())["game"]["region"] != region:
        raise ValueError(f"Incorrect profile for {region}")
    old = path.read_bytes()
    if old == profile:
        return
    if (root / "game/extracted").exists() or tomllib.loads(old.decode())["game"]["region"] != "USA":
        raise SystemExit("Use a fresh source copy for each region before setup.")
    if hashlib.sha256(old.replace(b"\r\n", b"\n")).hexdigest() != "695b601d75a638a92c86109dab8f3a1c10eb50524a004440423381a92597c517":
        raise SystemExit("Refusing to overwrite an edited game profile.")
    path.write_bytes(profile)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("region", choices=("Europe", "Japan"))
    select(ROOT, parser.parse_args().region)
