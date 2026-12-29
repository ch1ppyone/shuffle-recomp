"""The native 3.0 runtime is optional and has a separate save format and rules."""
from __future__ import annotations

import hashlib
import json
import mmap
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile

if __package__:
    from .profiles import Slots
else:
    from profiles import Slots


class StationSlots(Slots):
    def file(self, slot):
        if slot not in (1, 2, 3):
            raise ValueError('Unknown Station Square profile')
        return self.root / f'Profile-{slot}' / 'Versus.sav'

    def backups(self, slot):
        return self.file(slot).parent / 'Backups'

    def checkpoint(self, slot):
        return self.file(slot).with_suffix('.sav.resume')

    @staticmethod
    def remember_intro(save, skipped):
        # A fresh launch may leave an older checkpoint untouched. Its replay
        # still needs the exact boot path used to record the original inputs.
        if save.with_suffix('.sav.resume').exists():
            return
        marker = save.with_suffix('.sav.intro')
        if skipped:
            marker.unlink(missing_ok=True)
        else:
            marker.touch()


# Only these release builds share a simulation. Recheck mixed rooms before
# adding new binaries. Other builds keep their exact executable identity.
ONLINE_NATIVE = frozenset({
    '82fe4db19f9a6106beb9ef9eff35fcd615731c88e40f585c001298d779e44dd7',  # mac
    '1ba25712f48985f7891306e337cc120a315562ac471a644f34c049d469b10dad',  # Windows x64, renderer fix
    '5a3a7cf7c212c679288fd6b960eed9ddf7ab6c916e9b6633e5cd9fcf4fc19df5',  # Windows x64, Fast
    '4634d6f231a835ba6952282fdbaa320bb4b0436cd193b9b4001f721844d981c4',  # linux
})
ONLINE_3_0 = frozenset({
    'eefdd68766a838d0ccbe112e3edf9d9a5f7f2b49f7e7291bfe1500396913c52f',  # Windows x64, clean NativeVS build
    '646f10d5622cfc8a22d833d0ee7a7ef0b6e05187057c1ba7dc632faf22763613',  # Linux x86-64, clean NativeVS build
    '42d2baf55b5dc1729d3fdd6ae2c5e41b4dffcb18f3e38f723f2d9b3904ab5729',  # macOS arm64, clean NativeVS build
    'e031b9d6d543d21f9a0cebfdba53cc6190cb1ea590821b53d1368ede6a824b24',  # macOS arm64
    'dc696b7ebb183f173199b273895c2459adf6addbde60b78dc4b5f56280129b21',  # Linux x86-64
    'd94869dee72c0698d920cee0e951b9332f4dd296bdc0de6ebb65b799386953e3',  # Windows x64
    'b62464775d3d57eecce36920e67df6de20e1cd9badde947c5b329b3311176212',  # Same code, previous PE version resource
})
ONLINE_LEGACY = frozenset({
    'ccf19dfeb4f6c0320dabf64c69e97c1876b5f9772a96f136643caf11b8eb695f',  # macOS arm64
    '5e415f6df4210e9dca066ee9c64a251a4a755e24f37deef5be8cf8bfc7d617ce',  # Linux x86-64
    '4ef1e40e480d77ffd79fb1eb0a10aaeaba37e654cafc6ff7e134ce049be258aa',  # Windows x64
})

RUNTIME_DIRS = ('MAPDATA', 'Light', 'Bestiary', 'Players', 'Sound', 'Textures', 'HD', 'Spaces')
SPACE_ART = ('chaos', 'checkpoint', 'duel', 'jackpot', 'lottery', 'mystery', 'shop',
             'steal', 'swap', 'tax', 'teleport', 'trap', 'weight')
CITY_RACE = ('Light/CityTrack.z', 'Light/CityRoute.z', 'Light/CityPreview.bin',
             'Sound/CityEscape.pcm')
DISC_OVERRIDES = ('SUBPROG/START.BIN', 'MISCDATA/STC.PVM')
REQUIRED = ('SpaceCatalog.txt', 'MAPDATA/ST0.MDL', 'MAPDATA/STG.MD', 'MAPDATA/BTLMAP00.MDL',
            'Light/City.z', 'Light/Actors.z', 'Light/Escape.z', 'Light/Events.z',
            *(f'Players/{name}' for name in DISC_OVERRIDES),
            'Sound/Summon.pcm', 'Sound/Welcome to Station Square.wav', *(f'Bestiary/C{n}.MDL' for n in (31, 48, 49, 50)),
            *(f'Players/Meshes/{n}.mesh' for n in range(9, 28)))


GAME_PACKS = (
    ('M', 'modes', 'VS-Modes', 'New VS modes'),
    ('R', 'characters', 'Characters', '19 extra characters'),
    ('S', 'station', 'Station-Square', 'Station Square'),
    ('C', 'city', 'City-Escape', 'City Escape'),
)
PACK_FILES = {
    'M': ('SpaceCatalog.txt',),
    'R': ('Players/' + DISC_OVERRIDES[1], *(f'Players/CHRDATA/C{i}.MDL' for i in range(80, 99)),
          *(f'Players/Meshes/{n}.mesh' for n in range(9, 28))),
    'S': tuple(n for n in REQUIRED if n.startswith(('MAPDATA/', 'Light/', 'Sound/', 'Bestiary/'))),
    'C': (*CITY_RACE, 'Light/Escape.z'),
}


def selection(settings):
    return ''.join(code for code, key, _, _ in GAME_PACKS if settings.get(key + '_enabled') is True)


class Station:
    def __init__(self, root, config=None, gameplay=None):
        self.root = Path(root)
        self.binary = self.root / ('StationSquare.exe' if os.name == 'nt' else 'StationSquare')
        self.lan_binary = self.root / ('StationSquareLAN.exe' if os.name == 'nt' else 'StationSquareLAN')
        self.config = config or self.root / 'sonicshuffle.toml'
        self.gameplay = gameplay
        self.packs = {}
        self.from_core = False

    @classmethod
    def locate(cls, app, workspace):
        # Only trust the bundled module or the developer workspace. Never take
        # an executable or a config path from the player's preferences.
        # An in-place update can leave the old combined pack beside NativeVS.
        runtime = cls(app / 'game' / 'NativeVS')
        if runtime.binary.is_file() and runtime.config.is_file():
            return runtime
        bundled = app / 'game' / 'Station-Square'
        if bundled.is_dir():
            return cls(bundled)
        if workspace is not None:
            remix = workspace / 'mods' / 'Board-Remix'
            source = remix / 'Station-Square'
            if source.is_dir():
                config = workspace.parents[1] / '90_Archive/Public-v020/game/sonicshuffle.toml'
                return cls(source.resolve(), config, remix / 'Gameplay/launcher.json')
        return None

    def with_data(self, folder):
        # A selected data directory cannot supply a host executable, config or LAN client.
        if not folder:
            return self
        selected = Station(Path(folder).expanduser().resolve(), self.config)
        selected.binary = self.binary
        selected.lan_binary = self.lan_binary
        return selected

    def selected(self, settings):
        if not (self.root / 'Core').is_dir():
            if selection(settings) != 'S':
                raise ValueError('Update the launcher and native runtime to use separate mods.')
            return self.with_data(settings.get('station_folder'))
        selected = self.with_data(self.root / 'Core')
        selected.from_core = True
        for code, key, _, _ in GAME_PACKS:
            if settings.get(key + '_enabled') is True:
                folder = settings.get(key + '_folder')
                selected.packs[code] = Path(folder).expanduser().resolve() if folder else None
        return selected

    def _assets(self):
        # A combined legacy directory can supply one pack. Never mount unrelated files from it.
        yield self.root, Path('Players') / DISC_OVERRIDES[0]
        for code, _, title, _ in GAME_PACKS:
            if code not in self.packs:
                continue
            root = self.packs[code]
            if not root:
                raise ValueError(f'Choose a folder or install {title} in Mods.')
            for name in PACK_FILES[code]:
                yield root, Path(name)
            # Earlier VS folders only shipped SpaceCatalog.txt.
            if code == 'M' and os.path.lexists(root / 'Spaces'):
                for stem in SPACE_ART:
                    yield root, Path('Spaces') / (stem + '.png')
            if code == 'S':
                for bank in ('Textures', 'HD/Textures'):
                    pages = texture_index(root / bank)
                    if not pages and bank == 'Textures':
                        raise ValueError('Station Square textures are missing.')
                    for page in pages.values():
                        yield root, page.relative_to(root)
            if code in ('S','C'):
                name = Path('HD/Escape.z' if code == 'S' else 'HD/City.z')
                if (root / name).is_file():
                    yield root, name

    def _mount_files(self):
        files = {}
        parents = set()
        for root, name in self._assets():
            src = root / name
            # Resolve each parent directory once. Do not follow a link at the
            # final component either, even when mounting from a legacy pack.
            if src.parent not in parents:
                if src.parent.resolve() != src.parent:
                    raise ValueError(f'Linked mod directory: {src.parent}')
                parents.add(src.parent)
            try:
                info = src.lstat()
            except FileNotFoundError:
                info = None
            if not info or not stat.S_ISREG(info.st_mode) or not info.st_size:
                raise ValueError(f'Incomplete mod in {root}. Check {name}.')
            if name in files:
                if src.read_bytes() != files[name].read_bytes():
                    raise ValueError(f'Mods contain different versions of {name}. Update both packages.')
                continue
            files[name] = src
        return files

    def _mount(self, dest):
        for name, src in self._mount_files().items():
            target = dest / name
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.link(src, target)
            except OSError:
                shutil.copyfile(src, target)

    def files(self, *, online=False):
        yield self.binary
        yield self.config
        if (self.root / 'SpaceCatalog.txt').is_file():
            yield self.root / 'SpaceCatalog.txt'
        for name in RUNTIME_DIRS:
            for path in sorted((self.root / name).rglob('*'), key=(lambda p: p.parts) if online else None):
                if path.is_file() and not path.name.startswith('.'):
                    yield path

    def validate(self, *, runtime_only=False):
        if self.from_core:
            if not self.config.is_file() or not self.binary.is_file() or not os.access(self.binary, os.X_OK):
                raise ValueError('The native game module is missing or incomplete.')
            if not runtime_only:
                self._mount_files()
            return
        if self.root.name == 'NativeVS' and not (self.root / 'MAPDATA').is_dir():
            raise ValueError('Choose the extracted Station-Square folder in Mods.')
        files = REQUIRED + CITY_RACE if self.binary.parent.name == 'NativeVS' else REQUIRED
        for path in (self.binary, self.config, *(self.root / name for name in files)):
            if not path.is_file() or not path.stat().st_size:
                raise FileNotFoundError(f'Station Square installation is incomplete. Missing {path}')
        # The engine uses canonical paths relative to Players to match disc entries.
        # Linked files outside that tree hash correctly but the game ignores them.
        players = (self.root / 'Players').resolve()
        for name in DISC_OVERRIDES:
            if (players / name).resolve() != players / name:
                raise ValueError(f'Copy {name} into Players. The game cannot load this linked file.')
        if not os.access(self.binary, os.X_OK):
            raise PermissionError(f'The Station Square runtime is not executable: {self.binary}')
        if not any(texture_index(self.root / 'Textures')):
            raise ValueError('Station Square textures are missing.')

    def translation(self, folder):
        if not self.binary.stat().st_size:
            raise ValueError('The Mod Loader runtime is empty.')
        with self.binary.open('rb') as binary, mmap.mmap(binary.fileno(), 0, access=mmap.ACCESS_READ) as data:
            if data.find(b'SS_RU_DATA\0') < 0:
                raise ValueError('This runtime predates the Russian language pack. Update Mod Loader 3.0.')
        return translation(folder)

    def content_hash(self, *, online=False):
        digest = hashlib.sha256()
        if self.from_core:
            # Follow files() order without creating a second copy of the mount
            # for the room handshake. Launch hashes the final directory itself.
            files = self._mount_files()
            order = ('SpaceCatalog.txt', *RUNTIME_DIRS)
            entries = [(p.name, p) for p in (self.binary, self.config)]
            for name in sorted(files, key=lambda n: (order.index(n.parts[0]), n.parts if online else n)):
                entries.append((name.as_posix(), files[name]))
        else:
            entries = ((p.name if p in (self.config, self.binary) else p.relative_to(self.root).as_posix(), p)
                       for p in self.files(online=online))
        for label, path in entries:
            if online and path == self.binary:
                with path.open('rb') as binary, mmap.mmap(binary.fileno(), 0, access=mmap.ACCESS_READ) as data:
                    binary_id = hashlib.sha256(data).hexdigest()
                    # These bytes identify the simulation in existing online saves.
                    if binary_id in ONLINE_NATIVE:
                        digest.update(b'StationSquareOnline\0USA-5.0-native\0')
                        continue
                    if binary_id in ONLINE_3_0:
                        digest.update(b'StationSquareOnline\0USA-5.0-RC11\0')
                        continue
                    if binary_id in ONLINE_LEGACY:
                        digest.update(b'StationSquareOnline\0USA-5.0-RC10.1\0')
                        continue
            digest.update(label.encode() + b'\0')
            with path.open('rb') as source:
                for block in iter(lambda: source.read(1024 * 1024), b''):
                    digest.update(block)
        return digest

    def lan_key(self):
        self.validate()
        with self.binary.open('rb') as binary, mmap.mmap(binary.fileno(), 0, access=mmap.ACCESS_READ) as data:
            if data.find(b'SS_STATION_LAN_V1\0') < 0:
                raise ValueError('This Station Square build does not support LAN play.')
        return 'SS30-v1-' + self.content_hash().hexdigest()

    def online_key(self, russian):
        # Sign the same mounted files the game will see, including shared assets
        # once. Extra files beside an installed pack are not part of the match.
        with self.binary.open('rb') as binary, mmap.mmap(binary.fileno(), 0, access=mmap.ACCESS_READ) as data:
            if data.find(b'SS_ONLINE_MODS\0') < 0:
                raise ValueError('This client does not support online mods. Update the launcher.')
        return self._signature({'SS_ONLINE_MODS': '1', 'SS_CONTENT': ''.join(self.packs)}, russian)

    def has_hd(self):
        if self.packs:
            return any(folder and (folder / 'HD' / bank).is_file() for folder, bank in
                       ((self.packs.get('S'), 'Escape.z'), (self.packs.get('C'), 'City.z')))
        root = self.root / 'HD'
        return any((root / name).is_file() for name in ('City.z', 'Escape.z')) or bool(texture_index(root / 'Textures'))

    def configure(self, env, save, language, resume, hd, russian=None, *, mod_hd=False, temporary=None):
        if self.from_core:
            temporary = temporary or Path(tempfile.mkdtemp(prefix='shuffle-mods-'))
            try:
                self._mount(temporary)
                env['SS_CONTENT'] = ''.join(self.packs)
                if 'S' in self.packs:
                    env['SS_TEXTURE_LAYERS'] = '1'
                run = self.with_data(temporary)
                pack, _ = run._configure(env, save, language, resume, hd, russian, mod_hd, temporary)
                return pack, temporary
            except Exception:
                shutil.rmtree(temporary, ignore_errors=True)
                raise
        return self._configure(env, save, language, resume, hd, russian, mod_hd, None)

    def _configure(self, env, save, language, resume, hd, russian, mod_hd, temporary):
        profile = save.parent
        env.pop('SS_SPACE_ART', None)
        if 'M' in env.get('SS_CONTENT', '') and (self.root / 'Spaces').is_dir():
            env['SS_SPACE_ART'] = str(self.root / 'Spaces')
        if 'M' in env.get('SS_CONTENT', 'M'):
            env['SS_PLAY_MODES'] = '1'
        env.update(SS_NATIVE_DATA=str(self.root),
                   SS_VS_OPTIONS_DIR=str(profile), DREAMCOMP_SETTINGS=str(profile / 'Settings.ini'),
                   SS_NATIVE_LANG='ru' if language == 'ru' else 'en')
        if resume:
            if 'S' not in env.get('SS_CONTENT', 'S'):
                raise ValueError('Enable Station Square to continue a VS game.')
            if not save.with_suffix('.sav.resume').is_file():
                raise FileNotFoundError('This profile has no unfinished VS game.')
            env['SS_RESUME_VS'] = '1'
            if save.with_suffix('.sav.intro').exists():
                env.pop('SS_SKIP_BOOT', None)
            else:
                # All earlier launcher versions skipped the intro.
                env['SS_SKIP_BOOT'] = '1'
        if self.gameplay and self.gameplay.is_file():
            try:
                legacy = json.loads(self.gameplay.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                legacy = {}
            if isinstance(legacy, dict):
                import_rules(legacy, env)

        env['SS_MOD_SIGNATURE'] = self._signature(env, russian)
        overrides = None
        if hd or mod_hd:
            env['SS_MOD_HD'] = '1'
            if 'SS_ONLINE_MODS' not in env:
                env['SS_MOD_SIGNATURE'] += ';MOD-HD'
            folder = self.root / 'HD/Textures'
            if folder.is_dir() and texture_index(folder):
                overrides = folder
        else:
            env.pop('SS_MOD_HD', None)
        bank = self.root / 'Textures'
        layers = temporary / 'Layers' if temporary else None
        return compose_textures(hd, russian, bank if bank.is_dir() else None, env, layers, station_hd=overrides)

    def _signature(self, env, russian):
        # Offline checkpoints and legacy LAN retain the original byte order and executable.
        online = 'SS_ONLINE_MODS' in env
        digest = self.content_hash(online=online)
        if 'SS_CONTENT' in env:
            digest.update(env['SS_CONTENT'].encode())
        for key in sorted(env):
            if key.startswith(('SS_VS_IMPORT', 'SS_SPACES_')):
                digest.update((key + '=' + env[key]).encode() + b'\0')
        signature = 'Station-Square:3.0:' + digest.hexdigest()
        if russian:
            # The translated overlays must match when replaying a saved turn.
            digest = hashlib.sha256()
            for path in sorted(russian.rglob('*'), key=(lambda p: p.parts) if online else None):
                if path.is_file() and path.suffix.lower() in ('.bin', '.ru', '.png'):
                    digest.update(path.relative_to(russian).as_posix().encode() + b'\0')
                    digest.update(path.read_bytes())
            signature += ';RU:' + digest.hexdigest()
        if online:
            codes = env['SS_CONTENT'] + ('U' if russian else '')
            return f'SS31-{codes}-' + hashlib.sha256(signature.encode()).hexdigest()
        return signature


# The first 3.0 Russian loading screens can overrun the game's decompression buffer.
BROKEN_BMTEX_SHA256 = '7b78f476a1a0f12eff2335789709031581e950b78602340944c4679765319369'


def translation(folder):
    if not folder:
        raise ValueError('Choose the Russian translation folder in Mods.')
    root = Path(folder).expanduser().resolve()
    for name, size in (('boot.ru', 11399), ('Files/MISCDATA/KANJ.BIN', 259880),
                       ('Files/SUBPROG/START.BIN', 19468), ('Station/SUBPROG/START.BIN', 38912)):
        path = root / name
        if not path.is_file() or path.stat().st_size != size or path.resolve() != path:
            raise ValueError(f'Russian translation is incomplete. Check {path}')
    loading = root / 'Files/MISCDATA/BMTEX.BIN'
    if (loading.is_file() and loading.stat().st_size == 34149
            and hashlib.sha256(loading.read_bytes()).hexdigest() == BROKEN_BMTEX_SHA256):
        raise ValueError('This Russian pack can crash City Escape. In Mods, select Russian text and textures '
                         'and choose Download from GitHub or import the updated Russian-3.0.zip.')
    for name in ('Textures', 'Textures-HD'):
        if not texture_index(root / name):
            raise ValueError(f'Russian textures are missing from {root / name}')
    return root


def regional_credits(russian, region):
    if not russian or region not in ('Japan', 'Europe'):
        return None
    path = russian / 'Credits' / (region + '.ru')
    if not path.is_file() or path.is_symlink() or not 60 < path.stat().st_size <= 8192:
        return None
    with path.open('rb') as stream:
        return path if stream.readline(32) == f'SSCR1 {region}\n'.encode('ascii') else None


def compose_textures(hd, russian=None, station=None, env=None, temporary=None, *, station_hd=None, region='USA'):
    # The renderer has one texture index, keyed by the 16-digit hash, not the filename.
    high_res = bool(hd or (env and env.get('SS_MOD_HD') == '1'))
    localized = russian and russian / ('Textures-HD' if high_res else 'Textures')
    layers = [p for p in (hd, localized, station, station_hd) if p]
    if not layers:
        return None, temporary
    if len(layers) == 1 and (not localized or region == 'USA'):
        return layers[0], temporary
    index = {}
    for folder in layers:
        entries = texture_index(folder)
        if not entries:
            raise ValueError(f'No textures with a native hash suffix were found in {folder}.')
        if folder == hd and env is not None and 'SS_ONLINE_MODS' not in env:
            # The HD pack is several GiB. Identify revisions without reading
            # every pixel on the launcher's UI thread.
            digest = hashlib.sha256()
            for key, path in sorted(entries.items()):
                info = path.stat()
                digest.update(f'{key}:{info.st_size}:{info.st_mtime_ns}\n'.encode())
            env['SS_MOD_SIGNATURE'] += ';HD:' + digest.hexdigest()
        # Older packs use Q for Д and do not supply regional role tables.
        if folder == localized and region != 'USA' and not regional_credits(russian, region):
            entries.pop('73fe43cb5f8c8fe8', None)
        index.update(entries)
    if env is not None:
        env['SS_TEXTURE_LAYERS'] = '1'
    temporary = temporary or Path(tempfile.mkdtemp(prefix='shuffle-textures-'))
    temporary.mkdir(exist_ok=True)
    try:
        for path in index.values():
            target = temporary / path.name
            try:
                target.symlink_to(path)
            except OSError:
                # Windows can disallow symlinks. Avoid copying large HD packs when possible.
                try:
                    os.link(path, target)
                except OSError:
                    shutil.copyfile(path, target)
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    return temporary, temporary


def texture_index(folder):
    index = {}
    for path in sorted(folder.resolve().rglob('*')):
        match = re.search(r'_([0-9a-f]{16})\.png$', path.name, re.IGNORECASE)
        if match and path.is_file():
            index.setdefault(match[1].lower(), path)
    return index


def import_rules(profile, env):
    """Read the older Gameplay presets without importing or modifying its launcher."""
    lines = []
    presets = profile.get('rule_presets')
    rows = [('Gameplay', profile)]
    if isinstance(presets, dict):
        rows.extend(sorted(presets.items()))
    for name, row in rows[:64]:
        if not isinstance(row, dict):
            continue
        try:
            level = {'0': 1, '1': 2, '2': 3, '3': 4}.get(str(row.get('cpu_level')), 0)
            shop = int(row.get('shop_interval', -1))
            numbers = list(map(int, [
                row.get('cpu_speed', 1), level, row.get('starting_rings', 10), row.get('reward', 100),
                row.get('interval', 1), row.get('board_pool', 0xffffffff), row.get('duel_stake', 0),
                row.get('duel_timer', 20), row.get('fair_cpu', 0), row.get('rotation', 0),
                row.get('party', 0), row.get('chaos', 0), row.get('rounds', 0),
                6 if shop == -1 else shop, row.get('duel_mode', 1), row.get('duel_rate', 0),
                row.get('event_rate', 0)]))
        except (TypeError, ValueError, OverflowError):
            continue
        if all(0 <= v <= 0xffffffff for v in numbers):
            label = ''.join(c if ' ' <= c <= '~' else '?' for c in name[:24])
            lines.append(' '.join(map(str, numbers)) + ' ' + label)
    env['SS_VS_IMPORT'] = '\n'.join(lines)
    spaces = profile.get('spaces')
    if not isinstance(spaces, dict):
        return
    for key, row in spaces.items():
        match = re.fullmatch(r'([0-4])/([1-9][0-9]{0,2})', key)
        if not match or int(match[2]) > 900 or not isinstance(row, list) or len(row) != 8:
            continue
        if not all(type(v) is int and 0 <= v <= 999 for v in row):
            continue
        orig, event, amount, chance, cond, _, skin, closed = row
        if (1 <= orig <= 4 and 1 <= event <= 17 and 1 <= skin <= 4 and cond <= 5 and chance <= 101
                and closed <= 255 and (event != 6 or amount <= 100) and (event != 17 or amount == 50)):
            var = 'SS_SPACES_' + match[1]
            env[var] = env.get(var, '') + match[2] + ',' + ','.join(map(str, row)) + ';'
