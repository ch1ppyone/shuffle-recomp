#!/usr/bin/env python3
"""PyQt6 desktop launcher for Sonic Shuffle Recompiled.

The launcher selects the player's original disc image, configures the display and
controller bindings, starts the native game and keeps a complete log of the run.
Save slots and file overrides are shared with the native runtime.
"""
from __future__ import annotations

import ctypes
import datetime
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import struct
import tempfile
import threading
import time
import zipfile
from copy import deepcopy
from math import ceil
from pathlib import Path

if __package__:
    from . import disc_compat, ntsc_language
    from .disc_region import identify
    from .disc_zip import unpack_gdi
    from .eu_language import prepare_language
    from .online import Online
    from .hand import ATLAS
    from .profiles import Slots, publish
    from .station import Station, StationSlots, compose_textures, regional_credits, GAME_PACKS, selection, translation
    from .packs import controls as install_controls, upscale_folder, run_progress
    from .dreamcast import PATCHES, export_cdi
else:
    import disc_compat, ntsc_language
    from disc_region import identify
    from disc_zip import unpack_gdi
    from eu_language import prepare_language
    from online import Online
    from hand import ATLAS
    from profiles import Slots, publish
    from station import Station, StationSlots, compose_textures, regional_credits, GAME_PACKS, selection, translation
    from packs import controls as install_controls, upscale_folder, run_progress
    from dreamcast import PATCHES, export_cdi

from PyQt6.QtCore import QObject, QThread, QTimer, Qt, QUrl, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QIcon, QPixmap, QDesktopServices, QFont, QKeyEvent, QTextCursor, QTextOption
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit, QListWidget, QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedLayout,
    QSlider,
    QStackedWidget,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

APP_NAME = "Sonic Shuffle Recompiled"
APP_VERSION = "3.0"
DISC_HINT = "USA, Europe or Japan  ·  CHD, GDI, CUE, CDI or GDI ZIP"
MODS_AVAILABLE = False


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------


def app_dir() -> Path:
    """Directory that holds the launcher, game/ and tools/ folders."""
    if getattr(sys, "frozen", False):
        executable = Path(sys.executable).resolve()
        # macOS .app: SonicShuffle.app/Contents/MacOS/launcher
        if executable.parent.name == "MacOS" and executable.parent.parent.name == "Contents":
            return executable.parent.parent / "Resources"
        return executable.parent
    return Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    if managed := os.environ.get("RECOMPLAUNCHER_DATA"):
        base = Path(managed).resolve()
    elif os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "SonicShuffle"
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support/SonicShuffle"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "sonicshuffle"
    base.mkdir(parents=True, exist_ok=True)
    return base


def workspace():
    if os.environ.get("RECOMPLAUNCHER_DATA"):
        return None
    if not getattr(sys, 'frozen', False) and (app_dir().parent / 'workspace/builds/ru-test').is_dir():
        return app_dir().parent
    return None


def station_install():
    return Station.locate(app_dir(), workspace())


def require_runtime():
    runtime = station_install()
    if not runtime or not runtime.binary.is_file() or not runtime.config.is_file():
        raise FileNotFoundError('Install a compatible Mod Loader 3.0 runtime first.')
    return runtime


def slots(station=False, content='', *, region='USA', shared=False):
    if station:
        root = data_dir() / 'StationSquare'
        if region in ('Europe', 'Japan'):
            root = root / region
        if content and content != ''.join(code for code, *_ in GAME_PACKS):
            root = root / 'Packs' / content
        return StationSlots(root)
    if region in ('Europe', 'Japan'):
        root = (workspace() or data_dir()) / 'Saves' / region
        # A common-runtime slot has a different VMU header from a Japanese save.
        return Slots(root / 'Common') if shared else Slots(root, region=region)
    return Slots((workspace() or data_dir()) / 'Saves')


def legacy_files():
    if os.environ.get("RECOMPLAUNCHER_DATA"):
        return
    if workspace():
        yield workspace() / 'workspace/builds/ru-test/play/test.vmu'
    base = Path(os.environ.get('APPDATA', data_dir().parent)) if os.name == 'nt' else data_dir().parent
    yield base / 'dreamcomp/sonicshuffle/vmu_a1.bin'


def assets():
    return app_dir() / 'launcher/assets'


def routes():
    return json.loads((assets() / 'routes.json').read_text(encoding='utf-8'))


def ntsc_resources():
    folder = app_dir() / 'game/Language'
    return folder if (folder / 'NTSC-Language.bin').is_file() else None


def configure_game(settings, command, env, station=None, resume=False, russian=None, *, region='USA', source_region=None):
    if os.environ.get("RECOMPLAUNCHER_DATA"):
        env["DREAMCOMP_SETTINGS"] = str(data_dir() / "Settings.ini")
        (data_dir() / "cache").mkdir(exist_ok=True)
    slot = settings['slot']
    source_region = source_region or region
    store = slots(station is not None, ''.join(station.packs) if station else '',
                  region=source_region, shared=source_region != region)
    route = settings.get('route', 'play')
    fast = (settings.get('scale') == 1 and not settings['height'] and settings.get('msaa') == 1
            and settings['af'] == 1 and not settings['edges'] and settings.get('interpolation') == 'off')
    env['SS_LOW_POWER'] = '1' if fast else '0'
    if (station or source_region != region) and 'SS_ONLINE_PLAYERS' not in env:
        route = 'play'
    menu = (ntsc_resources() if russian and region in ('USA', 'Japan')
            and 'SS_ONLINE_PLAYERS' not in env else None)
    if menu and not ntsc_language.selected(store.file(slot).with_suffix('.language'), region):
        russian = None
    temporary = None
    env.update(SS_ORIGINAL='1', SS_LAUNCHER='1', SS_SAVE_SLOT=str(slot), SS_AF=str(settings['af']),
               SS_EDGE_AA=str(int(settings['edges'])), SS_RUMBLE_MODE=settings['rumble_mode'],
               SS_PROMPTS=settings['prompts'], SS_PROMPT_ATLAS=str(assets() / 'Prompts.png'),
               SS_SAVE_FONT=str(assets() / 'english-font.png'))
    for channel in ('music', 'effects', 'voices'):
        env['SS_' + channel.upper()] = str(settings[channel])
    for key in ('SS_SKIP_BOOT', 'SS_MOVIE_HD', 'SS_QUICK_FRAMES', 'SS_ORIGINAL_SHADOWS', 'SS_EN_FONT', 'SS_DEBUG_MENU',
                'SS_MG_GENERAL', 'SS_MG_CLEAR', 'SS_MG_SPECIAL', 'SS_EVENT_INDEX'):
        env.pop(key, None)
    env.pop('SS_RU_CREDITS', None)
    if staff := regional_credits(russian, region):
        env['SS_RU_CREDITS'] = str(staff)
    if region != 'USA':
        # Quick routes and the replacement VMU dialog use USA memory addresses.
        route = 'play'
        env.pop('SS_SAVE_FONT')
    elif settings['skip'] or route != 'play':
        env['SS_SKIP_BOOT'] = '1'
    if region == 'USA' and settings.get('upscale_enabled') is True:
        env['SS_MOVIE_HD'] = str(upscale_folder(settings.get('upscale_folder')))
    env['SS_TITLE_LOGO'] = str(app_dir() / 'docs/images/logo.png') if settings.get('recompiled_logo', True) else ''
    if region == 'USA':
        if not station and 'SS_ONLINE_PLAYERS' not in env and (russian or menu or 'SS_MOVIE_HD' in env):
            env['SS_GAMEPLAY'] = '1'
        if russian:
            env['SS_RU_DATA'] = str(russian)
        elif settings['font']:
            env['SS_EN_FONT'] = env['SS_SAVE_FONT']
    if not settings['shadows']:
        env['SS_ORIGINAL_SHADOWS'] = '1'
    if settings['aspect'] == '16:10':
        command.extend(['--wide-view', '--render-aspect', '1.6'])
    elif settings['aspect'] == '21:9':
        command.append('--ultrawide')
    if settings['height']:
        command.extend(['--height', str(settings['height'])])
    command.extend(['--rumble', str(settings['rumble'])])
    folder = None
    env.pop('SS_MOD_HD', None)
    if settings['hd'] and (region == 'USA' or settings['pack']):
        path = Path(settings['pack']).expanduser()
        if settings['pack'] and path.is_dir() and (any(path.glob('*.png')) or (station and any(path.rglob('*.png')))):
            folder = path
        elif not station or not station.has_hd():
            raise ValueError('Choose the HD texture folder containing PNG files in Extras.')
        if folder and station is None and (not russian or region == 'Europe'):
            command.extend(['--texture-pack', str(folder)])
    env.pop('SS_MODS', None)
    for path, enabled in (settings['mods'] if MODS_AVAILABLE else ()):
        if enabled:
            if not Path(path).is_dir():
                raise ValueError(f'Missing mod folder: {path}')
            command.extend(['--mod', path])
    if route == 'play':
        save = store.file(slot)
        save.parent.mkdir(parents=True, exist_ok=True)
        if slot == 1 and station is None and source_region == 'USA':
            for old in legacy_files():
                store.migrate(old)
        if save.exists():
            store.backup(slot, automatic=True)
    else:
        _, _, variables, buttons = routes()[route]
        env.update(variables, SS_DEBUG_MENU='1')
        presses = [f'{button}@{1000+50*i}' for i, button in enumerate(buttons)]
        confirm = max(1350,1100+len(buttons)*50)
        env['SS_QUICK_FRAMES'] = str(confirm + 25)
        presses.append(f'a@{confirm}')
        command.extend(['--press', ','.join(presses), '--hide-until-frame', '1550'])
        temporary = Path(tempfile.mkdtemp(prefix='shuffle-quick-'))
        save = temporary / 'Quick.sav'
    command.extend(['--save-file', str(save)])
    pack = None
    if station:
        language = 'ru' if russian else 'en' if menu else settings.get('station_language')
        pack, temporary = station.configure(env, save, language, resume, folder, russian,
                                            mod_hd=settings['hd'], temporary=temporary)
        command.extend(['--set', 'fps=60'])
        if pack:
            command.extend(['--texture-pack', str(pack)])
    elif russian and region == 'Europe':
        resources = app_dir() / 'game/Europe/Language'
        extras = resources / ('Textures-HD' if folder else 'Textures')
        temporary = Path(tempfile.mkdtemp(prefix='shuffle-europe-'))
        try:
            mount = temporary / 'disc'
            messages = prepare_language(Path(command[command.index('--disc') + 1]), app_dir() / 'tools',
                                        resources, russian, mount)
            pack, _ = compose_textures(folder, russian, extras, temporary=temporary / 'localized', region=region)
            env.update(SS_EU_MESSAGES=str(messages), SS_EU_LANGUAGE=str(save.with_suffix('.language')),
                       SS_EU_TEXTURES=str(pack))
            command.extend(['--mod', str(mount)])
        except Exception:
            shutil.rmtree(temporary, ignore_errors=True)
            raise
    elif russian:
        pack, temporary = compose_textures(folder, russian, temporary=temporary, region=region)
        command.extend(['--texture-pack', str(pack)])
    if menu and route == 'play':
        temporary = temporary or Path(tempfile.mkdtemp(prefix='shuffle-language-'))
        try:
            mount = temporary / 'Language'
            ntsc_language.mount_menu(Path(command[command.index('--disc') + 1]),
                                     app_dir() / 'tools', menu, region, russian, mount)
            env['SS_NTSC_MENU'] = str(mount)
            if region == 'Japan':
                command.extend(['--mod', str(mount)])
                if russian:
                    env['SS_JP_RU'] = str(menu / 'Japan')
            if russian and settings['hd'] and pack and pack.is_relative_to(temporary):
                for texture in (menu / 'Textures-HD').glob('*.png'):
                    if not (pack / texture.name).exists():
                        shutil.copyfile(texture, pack / texture.name)
        except Exception:
            shutil.rmtree(temporary, ignore_errors=True)
            raise
    return temporary


def settings_file() -> Path:
    return data_dir() / "launcher.json"


def bindings_file() -> Path:
    return data_dir() / "bindings.cfg"


def logs_dir() -> Path:
    path = data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


# ---------------------------------------------------------------------------
# Controls and bindings
# ---------------------------------------------------------------------------

# (label shown in the launcher, key written to the bindings file)
CONTROLS: list[tuple[str, str]] = [
    ("A", "a"),
    ("B", "b"),
    ("X", "x"),
    ("Y", "y"),
    ("Start", "start"),
    ("D-Pad Up", "dpad_up"),
    ("D-Pad Down", "dpad_down"),
    ("D-Pad Left", "dpad_left"),
    ("D-Pad Right", "dpad_right"),
    ("Left Trigger (L)", "ltrigger"),
    ("Right Trigger (R)", "rtrigger"),
    ("Stick Up", "stick_up"),
    ("Stick Down", "stick_down"),
    ("Stick Left", "stick_left"),
    ("Stick Right", "stick_right"),
]

DEFAULT_BINDINGS: dict[str, dict[str, str]] = {
    "keyboard": {
        "a": "key:Z",
        "b": "key:X",
        "x": "key:A",
        "y": "key:S",
        "start": "key:Return",
        "dpad_up": "key:Up",
        "dpad_down": "key:Down",
        "dpad_left": "key:Left",
        "dpad_right": "key:Right",
        "ltrigger": "key:Q",
        "rtrigger": "key:W",
        "stick_up": "key:Up",
        "stick_down": "key:Down",
        "stick_left": "key:Left",
        "stick_right": "key:Right",
    },
    "gamepad": {
        "a": "button:a",
        "b": "button:b",
        "x": "button:x",
        "y": "button:y",
        "start": "button:start",
        "dpad_up": "button:dpup",
        "dpad_down": "button:dpdown",
        "dpad_left": "button:dpleft",
        "dpad_right": "button:dpright",
        "ltrigger": "axis:lefttrigger+",
        "rtrigger": "axis:righttrigger+",
        "stick_up": "axis:lefty-",
        "stick_down": "axis:lefty+",
        "stick_left": "axis:leftx-",
        "stick_right": "axis:leftx+",
    },
}

GAMEPAD_OPTIONS: list[tuple[str, str]] = [
    ("Button A", "button:a"),
    ("Button B", "button:b"),
    ("Button X", "button:x"),
    ("Button Y", "button:y"),
    ("Back", "button:back"),
    ("Guide", "button:guide"),
    ("Start", "button:start"),
    ("Left Stick Click", "button:leftstick"),
    ("Right Stick Click", "button:rightstick"),
    ("Left Shoulder", "button:leftshoulder"),
    ("Right Shoulder", "button:rightshoulder"),
    ("D-Pad Up", "button:dpup"),
    ("D-Pad Down", "button:dpdown"),
    ("D-Pad Left", "button:dpleft"),
    ("D-Pad Right", "button:dpright"),
    ("Left Stick Left", "axis:leftx-"),
    ("Left Stick Right", "axis:leftx+"),
    ("Left Stick Up", "axis:lefty-"),
    ("Left Stick Down", "axis:lefty+"),
    ("Right Stick Left", "axis:rightx-"),
    ("Right Stick Right", "axis:rightx+"),
    ("Right Stick Up", "axis:righty-"),
    ("Right Stick Down", "axis:righty+"),
    ("Left Trigger", "axis:lefttrigger+"),
    ("Right Trigger", "axis:righttrigger+"),
]

GAMEPAD_LABELS = dict((value, label) for label, value in GAMEPAD_OPTIONS)

KEY_SPECIAL: dict[int, str] = {
    int(Qt.Key.Key_Escape): "Escape",
    int(Qt.Key.Key_Tab): "Tab",
    int(Qt.Key.Key_Backtab): "Tab",
    int(Qt.Key.Key_Backspace): "Backspace",
    int(Qt.Key.Key_Return): "Return",
    int(Qt.Key.Key_Enter): "Keypad Enter",
    int(Qt.Key.Key_Insert): "Insert",
    int(Qt.Key.Key_Delete): "Delete",
    int(Qt.Key.Key_Pause): "Pause",
    int(Qt.Key.Key_Print): "PrintScreen",
    int(Qt.Key.Key_SysReq): "PrintScreen",
    int(Qt.Key.Key_Clear): "Clear",
    int(Qt.Key.Key_Home): "Home",
    int(Qt.Key.Key_End): "End",
    int(Qt.Key.Key_Left): "Left",
    int(Qt.Key.Key_Up): "Up",
    int(Qt.Key.Key_Right): "Right",
    int(Qt.Key.Key_Down): "Down",
    int(Qt.Key.Key_PageUp): "PageUp",
    int(Qt.Key.Key_PageDown): "PageDown",
    int(Qt.Key.Key_Shift): "Left Shift",
    int(Qt.Key.Key_Control): "Left Ctrl",
    int(Qt.Key.Key_Meta): "Left GUI",
    int(Qt.Key.Key_Alt): "Left Alt",
    int(Qt.Key.Key_AltGr): "Right Alt",
    int(Qt.Key.Key_CapsLock): "CapsLock",
    int(Qt.Key.Key_NumLock): "NumLock",
    int(Qt.Key.Key_ScrollLock): "ScrollLock",
    int(Qt.Key.Key_Menu): "Menu",
}

KEY_PUNCTUATION: dict[int, str] = {
    int(Qt.Key.Key_Minus): "-",
    int(Qt.Key.Key_Equal): "=",
    int(Qt.Key.Key_BracketLeft): "[",
    int(Qt.Key.Key_BracketRight): "]",
    int(Qt.Key.Key_Backslash): "\\",
    int(Qt.Key.Key_Semicolon): ";",
    int(Qt.Key.Key_Apostrophe): "'",
    int(Qt.Key.Key_QuoteLeft): "`",
    int(Qt.Key.Key_Comma): ",",
    int(Qt.Key.Key_Period): ".",
    int(Qt.Key.Key_Slash): "/",
    int(Qt.Key.Key_Space): "Space",
}


def sdl_key_name(event: QKeyEvent) -> str | None:
    """Translate a Qt key press to the SDL scancode name the game expects."""
    key = int(event.key())
    keypad = bool(event.modifiers() & Qt.KeyboardModifier.KeypadModifier)
    if key in KEY_SPECIAL:
        return KEY_SPECIAL[key]
    first_letter = int(Qt.Key.Key_A)
    last_letter = int(Qt.Key.Key_Z)
    if first_letter <= key <= last_letter:
        return chr(ord("A") + key - first_letter)
    first_digit = int(Qt.Key.Key_0)
    last_digit = int(Qt.Key.Key_9)
    if first_digit <= key <= last_digit:
        digit = key - first_digit
        return f"Keypad {digit}" if keypad else str(digit)
    first_f = int(Qt.Key.Key_F1)
    last_f = int(Qt.Key.Key_F24)
    if first_f <= key <= last_f:
        return f"F{key - first_f + 1}"
    if key in KEY_PUNCTUATION:
        name = KEY_PUNCTUATION[key]
        if keypad:
            return {
                "-": "Keypad -",
                "=": "Keypad =",
                ".": "Keypad .",
                "/": "Keypad /",
                "*": "Keypad *",
                "+": "Keypad +",
            }.get(name, name)
        return name
    # Keypad operators arrive as Qt.Key_Plus / Key_Asterisk etc.
    keypad_names = {
        int(Qt.Key.Key_Plus): "Keypad +",
        int(Qt.Key.Key_Asterisk): "Keypad *",
        int(Qt.Key.Key_Percent): "Keypad /",
    }
    if key in keypad_names and keypad:
        return keypad_names[key]
    return None


def binding_label(value: str) -> str:
    if not value:
        return "Not bound"
    if value.startswith("key:"):
        name = value[4:]
        return "Enter" if name == "Return" else name
    if value.startswith("button:"):
        return GAMEPAD_LABELS.get(value, value[7:].replace("_", " ").title())
    if value.startswith("axis:"):
        return GAMEPAD_LABELS.get(value, value[5:].replace("_", " ").title())
    return value


# ---------------------------------------------------------------------------
# Session log
# ---------------------------------------------------------------------------


class SessionLog:
    """One log per launcher run. The game writes its stdout/stderr here too."""

    def __init__(self) -> None:
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        self.path = logs_dir() / f"session-{stamp}.log"
        self._lock = threading.Lock()
        self.path.touch()

    def write(self, message: str) -> None:
        stamp = datetime.datetime.now().strftime("%H:%M:%S")
        with self._lock:
            with self.path.open("a", encoding="utf-8", errors="replace") as stream:
                stream.write(f"[launcher {stamp}] {message}\n")

    def write_block(self, title: str, lines: list[str]) -> None:
        self.write(title)
        for line in lines:
            self.write("  " + line)


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------


def read_object(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


class LauncherModel:
    def __init__(self) -> None:
        self.language_slot = None
        self.data = read_object(settings_file())
        if os.environ.get("RECOMPLAUNCHER_DATA"):
            self.data.pop("bindings", None)
        for key, value in list(self.data.items()):
            if key in ("bindings", "disc", "pack") or key.endswith("_folder"):
                if isinstance(value, str) and "\0" not in value:
                    continue
                del self.data[key]
        for key in ("height", "scale", "msaa", "volume", "music", "effects", "voices", "rumble", "slot"):
            if key not in self.data:
                continue
            try:
                number = int(self.data[key])
            except (TypeError, ValueError, OverflowError):
                del self.data[key]
                continue
            if not 0 <= number < 2**31 or (key == "slot" and number not in (1, 2, 3)):
                del self.data[key]
            else:
                self.data[key] = number
        self.bindings_path = Path(self.data.get("bindings") or bindings_file())
        self.binding_values, self.deadzone, self.trigger_ramp = self.load_bindings()

    def save_settings(self, disc: str, settings: dict) -> None:
        payload = {"disc": disc, **settings}
        publish(settings_file(), json.dumps(payload, indent=2).encode())

    def load_bindings(self) -> tuple[dict[str, dict[str, str]], int, bool]:
        values = deepcopy(DEFAULT_BINDINGS)
        deadzone = 20
        trigger_ramp = True
        path = self.bindings_path
        if path.is_file():
            current: str | None = None
            try:
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                lines = []
            for raw in lines:
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("[") and line.endswith("]"):
                    current = line[1:-1].strip()
                    continue
                if "=" not in line:
                    continue
                key, value = (part.strip() for part in line.split("=", 1))
                if current in values:
                    if key in values[current]:
                        values[current][key] = value
                elif current is None:
                    if key == "deadzone":
                        try:
                            deadzone = max(0, min(90, int(value)))
                        except ValueError:
                            pass
                    elif key == "trigger_ramp":
                        trigger_ramp = value != "0"
        self.data["bindings"] = str(path)
        self.data["deadzone"] = deadzone
        self.data["trigger_ramp"] = trigger_ramp
        return values, deadzone, trigger_ramp

    def save_bindings(
        self,
        values: dict[str, dict[str, str]],
        deadzone: int,
        trigger_ramp: bool,
    ) -> Path:
        lines = [
            "# Sonic Shuffle Recompiled controller bindings.",
            "# Physical inputs use SDL's own names, so the file survives an SDL upgrade.",
            "version = 1",
            f"deadzone = {deadzone}",
            f"trigger_ramp = {1 if trigger_ramp else 0}",
        ]
        path = bindings_file()
        # Keep the game's optional second slots (a.2, start.2, ...) when the player
        # edited them with F1 in-game. The launcher only edits the first slot.
        extras: dict[str, list[str]] = {"keyboard": [], "gamepad": []}
        known = {key for _, key in CONTROLS}
        if path.is_file():
            current: str | None = None
            for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("[") and line.endswith("]"):
                    current = line[1:-1].strip()
                elif current in extras and "=" in line:
                    key = line.split("=", 1)[0].strip()
                    # Only the game's second slots are kept. Anything else is an
                    # old or unknown key and would make the game warn.
                    if key.endswith(".2") and key[:-2] in known:
                        extras[current].append(line)
        for device in ("keyboard", "gamepad"):
            lines += ["", f"[{device}]"]
            for _, key in CONTROLS:
                lines.append(f"{key} = {values[device].get(key, '')}".rstrip())
            lines.extend(extras[device])
        publish(path, ("\n".join(lines) + "\n").encode())
        self.bindings_path = path
        self.data["bindings"] = str(path)
        self.data["deadzone"] = deadzone
        self.data["trigger_ramp"] = trigger_ramp
        return path

    @staticmethod
    def _track_files(path: Path, text: str) -> list[Path]:
        tracks: list[Path] = []
        if path.suffix.lower() == ".cue":
            for line in text.splitlines():
                stripped = line.strip()
                if not stripped.upper().startswith("FILE "):
                    continue
                quoted = stripped.split('"')
                name = quoted[1] if len(quoted) >= 2 else stripped[5:].rsplit(" ", 1)[0].strip()
                if name:
                    tracks.append(path.parent / name)
        else:
            for line in text.splitlines():
                parts = shlex.split(line)
                if len(parts) >= 5 and parts[0].isdigit():
                    tracks.append(path.parent / parts[4])
        return tracks

    @staticmethod
    def validate_image(path: Path) -> tuple[bool, str]:
        """Format-aware checks that do not copy or extract any game data."""
        if not path.is_file():
            return False, "Invalid: file not found."
        suffix = path.suffix.lower()
        if suffix not in {".chd", ".gdi", ".cdi", ".cue", ".zip"}:
            return False, "Choose a Sonic Shuffle disc image in CHD, GDI, CDI, CUE or zipped GDI format."
        try:
            size = path.stat().st_size
            if size == 0:
                return False, "Invalid: the selected image is empty."
            size_text = _size_text(size)
            if suffix == ".zip":
                if not zipfile.is_zipfile(path):
                    return False, "Invalid disc archive."
                return True, f"ZIP archive: {path.name}  •  {size_text}"
            if suffix == ".chd":
                with path.open("rb") as stream:
                    header = stream.read(16)
                if len(header) < 16 or header[:8] != b"MComprHD":
                    return False, "Invalid: CHD header was not recognised."
                version = int.from_bytes(header[12:16], "big")
                if version != 5:
                    return False, f"Invalid: CHD version {version} is not supported (need v5)."
                return True, f"Valid CHD image: {path.name}  •  {size_text}"
            if suffix == ".cdi":
                # DiscJuggler stores the version and session offset in the trailer.
                # cdirip uses an absolute offset for v2/v3 and a distance from EOF for v3.5.
                if size < 10:
                    return False, "Invalid: CDI image is too short."
                with path.open("rb") as stream:
                    stream.seek(-8, os.SEEK_END)
                    version, offset = struct.unpack("<II", stream.read(8))
                    start = size - offset if version == 0x80000006 else offset
                    if version not in (0x80000004, 0x80000005, 0x80000006) or not 0 < start <= size - 10:
                        return False, "Invalid: CDI version or session offset."
                    stream.seek(start)
                    if stream.read(2) == bytes(2):
                        return False, "Invalid: CDI has no sessions."
                return True, f"Valid CDI image: {path.name}  •  {size_text}"
            text = path.read_text(encoding="utf-8", errors="replace")
            if not text.strip():
                return False, f"Invalid: the {suffix[1:].upper()} sheet is empty."
            missing = [track.name for track in LauncherModel._track_files(path, text) if not track.is_file()]
            if missing:
                return False, "Invalid: missing track file(s): " + ", ".join(missing[:3])
            kind = "CUE" if suffix == ".cue" else "GDI"
            return True, f"Valid {kind} image: {path.name}  •  {size_text}"
        except (OSError, ValueError) as exc:
            return False, f"Invalid: cannot inspect image ({exc})."

    @staticmethod
    def _source_key(path: Path) -> str:
        return os.path.normcase(str(path.resolve()))

    @classmethod
    def image_fingerprint(cls, path: Path) -> str:
        """Cheap content fingerprint: metadata plus a header for compressed images."""
        info = path.stat()
        digest = hashlib.sha1()
        digest.update(path.name.encode("utf-8", "replace"))
        digest.update(str(info.st_size).encode("ascii"))
        digest.update(str(info.st_mtime_ns).encode("ascii"))
        suffix = path.suffix.lower()
        if suffix in {".chd", ".cdi", ".zip"}:
            with path.open("rb") as stream:
                digest.update(stream.read(65536))
        elif suffix in {".cue", ".gdi"}:
            text = path.read_text(encoding="utf-8", errors="replace")
            digest.update(text.encode("utf-8", "replace"))
            for track in cls._track_files(path, text):
                track_info = track.stat()
                digest.update(track.name.encode("utf-8", "replace"))
                digest.update(str(track_info.st_size).encode("ascii"))
                digest.update(str(track_info.st_mtime_ns).encode("ascii"))
        return digest.hexdigest()[:16]

    @staticmethod
    def image_cache() -> Path:
        root = data_dir()
        if os.environ.get("RECOMPLAUNCHER_DATA"):
            root = root / "cache"
        return root / "images"

    @classmethod
    def manifest_path(cls, image=None) -> Path:
        if image and image.suffix.lower() == ".zip":
            # Remember the extracted tracks across region switches.
            key = hashlib.sha256(cls._source_key(image).encode()).hexdigest()
            return cls.image_cache() / (key + ".json")
        return data_dir() / "prepared.json"

    @classmethod
    def load_manifest(cls, image=None) -> dict:
        info = read_object(cls.manifest_path(image))
        if not all(isinstance(info.get(k), str) and info[k] for k in ("source_key", "fingerprint", "prepared_path")):
            return {}
        if info.get("cache_dir"):
            if not isinstance(info["cache_dir"], str):
                return {}
            cache = Path(info["cache_dir"])
            if (cache.parent != cls.image_cache()
                    or not cache.name.startswith(info["fingerprint"] + "-")
                    or Path(info["prepared_path"]) != cache / "disc.gdi"
                    or cache.is_symlink()):
                return {}
        return info

    @classmethod
    def save_manifest(cls, manifest: dict) -> None:
        image = Path(manifest["source_key"]) if manifest.get("kind") == "zip" else None
        publish(cls.manifest_path(image), json.dumps(manifest, indent=2).encode())

    @classmethod
    def prepared_for(cls, image: Path) -> dict | None:
        """Return the prepared manifest when it still matches this image."""
        manifest = cls.load_manifest(image)
        if manifest.get("region") not in ("USA", "Europe", "Japan"):
            return None
        if manifest.get("source_key") != cls._source_key(image):
            return None
        try:
            if cls.image_fingerprint(image) != manifest.get("fingerprint"):
                return None
        except (OSError, ValueError):
            return None
        prepared = Path(manifest.get("prepared_path", ""))
        if not prepared.is_file():
            return None
        if image.suffix.lower() in (".cdi", ".zip"):
            try:
                if not manifest.get("cache_dir") or cls.image_fingerprint(prepared) != manifest.get("converted_fingerprint"):
                    return None
            except (OSError, ValueError):
                return None
        elif prepared != image.resolve():
            return None
        return manifest

    @classmethod
    def _prepare_runtime(cls, manifest, emit, rebuild):
        region = manifest['region']
        if region == 'USA':
            return manifest
        manifest.pop('compatibility', None)
        manifest.pop('compatibility_error', None)
        try:
            manifest['compatibility'] = disc_compat.prepare(
                Path(manifest['prepared_path']), region, app_dir()/'tools', assets(),
                cls.image_cache(), emit, rebuild=rebuild, fingerprint=manifest['fingerprint'])
        except (OSError, EOFError, ValueError, RuntimeError) as error:
            # A full disk or missing data must not prevent ordinary regional play.
            manifest['compatibility_error'] = str(error)
            emit(f'Mods and online play unavailable: {error}')
        return manifest

    @classmethod
    def prepare_image(cls, image: Path, progress=None, *, rebuild=False) -> dict:
        """Validate and prepare disc tracks once per image."""
        emit = progress or (lambda _message: None)
        valid, message = cls.validate_image(image)
        if not valid:
            raise RuntimeError(message)
        emit(message)
        fingerprint = cls.image_fingerprint(image)
        emit(f"fingerprint {fingerprint}")
        resolved = image.resolve()
        manifest = {
            "source": str(resolved),
            "source_key": cls._source_key(image),
            "fingerprint": fingerprint,
            "kind": image.suffix.lower().lstrip("."),
            "prepared_path": str(resolved),
            "cache_dir": "",
            "prepared_at": datetime.datetime.now().isoformat(timespec="seconds"),
        }
        old = cls.load_manifest(image)
        if not rebuild and (cached := cls.prepared_for(image)):
            if cached['region'] != 'USA':
                cls.save_manifest(cls._prepare_runtime(cached, emit, rebuild))
            return cached
        if image.suffix.lower() in (".cdi", ".zip"):
            archived = image.suffix.lower() == ".zip"
            converter = None if archived else cls.cdirip()
            if not archived and converter is None:
                raise FileNotFoundError(
                    "CDI support is missing: tools/cdirip.exe was not bundled."
                )
            images = cls.image_cache()
            images.mkdir(parents=True, exist_ok=True)
            # Keep the working tracks until their replacement has been published.
            cache = Path(tempfile.mkdtemp(prefix=fingerprint + "-", dir=images))
            try:
                if archived:
                    emit("Extracting GDI tracks…")
                    cue = unpack_gdi(resolved, cache)
                else:
                    emit(f"converting CDI to {cache} …")
                    if __package__:
                        from .cdi import convert
                    else:
                        from cdi import convert
                    cue = convert(converter, resolved, cache)
                manifest.update(prepared_path=str(cue), cache_dir=str(cache),
                                converted_fingerprint=cls.image_fingerprint(cue))
                manifest["region"] = identify(cue, app_dir() / "tools")
                cls.save_manifest(cls._prepare_runtime(manifest, emit, rebuild))
            except Exception:
                shutil.rmtree(cache, ignore_errors=True)
                raise
            emit(f"Disc tracks ready: {cue.name}")
        else:
            manifest["region"] = identify(resolved, app_dir() / "tools")
            cls.save_manifest(cls._prepare_runtime(manifest, emit, rebuild))
        if old.get("source_key") == manifest["source_key"] and old.get("cache_dir"):
            previous = Path(old["cache_dir"])
            if previous.parent == cls.image_cache() and str(previous) != manifest["cache_dir"]:
                shutil.rmtree(previous, ignore_errors=True)
        emit("Detected Sonic Shuffle (" + manifest["region"] + ")")
        return manifest

    @staticmethod
    def executable() -> Path | None:
        name = "sonic-shuffle-recomp.exe" if os.name == "nt" else "sonic-shuffle-recomp"
        candidates = (
            app_dir() / "game" / name,
            app_dir() / "build" / "game" / name,
            app_dir() / "build-macos" / "game" / name,
            app_dir() / "build-linux" / "game" / name,
            app_dir() / "build-win" / "game" / name,
        )
        return next((candidate for candidate in candidates if candidate.is_file()), None)

    @staticmethod
    def station_client():
        station = station_install()
        if station is not None and station.lan_binary.is_file():
            station.binary = station.lan_binary
            return station
        return None

    def checked_station_client(self, lan_key):
        station = self.station_client()
        if station is None or station.lan_key() != lan_key:
            raise ValueError('The Station Square build changed. Rejoin the room.')
        return station

    @staticmethod
    def mods_client():
        # A ZIP or a user-selected data folder must never supply the network client.
        runtime = Station(app_dir() / 'game' / 'NativeVS')
        runtime.binary = runtime.root / ('StationSquareOnline.exe' if os.name == 'nt' else 'StationSquareOnline')
        if runtime.binary.is_file() and (runtime.root / 'Core').is_dir():
            return runtime
        return None

    def online_packs(self, settings):
        runtime = self.mods_client()
        if runtime is None:
            raise ValueError('The online mod client is missing. Reinstall the launcher.')
        translated = settings.get('russian_enabled') is True
        if not selection(settings) and not translated:
            raise ValueError('Enable at least one pack in Mods or uncheck Play online with active mods.')
        station = runtime.selected(settings)
        # The handshake and the final mount each validate every required file.
        station.validate(runtime_only=True)
        russian = runtime.translation(settings.get('russian_folder')) if translated else None
        return station, russian

    @staticmethod
    def cdirip() -> Path | None:
        name = "cdirip.exe" if os.name == "nt" else "cdirip"
        candidates = (app_dir() / "tools" / name, app_dir() / name)
        if not getattr(sys, "frozen", False):
            candidates += (app_dir() / ".deps" / "cdirip" / name,)
        return next((candidate for candidate in candidates if candidate.is_file()), None)

    @staticmethod
    def config() -> Path:
        return app_dir() / "game" / "sonicshuffle.toml"

    @classmethod
    def game_files(cls, region, station=None):
        if region in ('Europe', 'Japan'):
            folder = app_dir() / 'game' / region
            name = 'sonic-shuffle-recomp.exe' if os.name == 'nt' else 'sonic-shuffle-recomp'
            if not (folder / name).is_file() or not (folder / 'sonicshuffle.toml').is_file():
                client = 'European' if region == 'Europe' else 'Japanese'
                raise ValueError(f'This installation has no {client} game client.')
            return folder / name, folder / 'sonicshuffle.toml'
        if region != 'USA':
            raise ValueError('Unsupported disc revision.')
        return (station.binary, station.config) if station else (cls.executable(), cls.config())

    @classmethod
    def preflight(cls, image: Path, station=None, *, runtime_only=False, upscale=False) -> list[str]:
        problems: list[str] = []
        manifest = cls.prepared_for(image)
        region = (manifest or {}).get('region', 'USA')
        if region != 'USA' and (station or runtime_only or upscale):
            try:
                disc_compat.runtime_image(cls.image_cache(), manifest)
            except (OSError, ValueError) as error:
                return [str(error)]
            region = 'USA'
        if station:
            try:
                station.validate(runtime_only=runtime_only)
            except (OSError, ValueError) as exc:
                problems.append(str(exc))
        try:
            runtime = require_runtime() if upscale and not station and not runtime_only else station
            executable, config = cls.game_files(region, runtime)
        except (OSError, ValueError) as exc:
            return [str(exc)]
        if executable is None:
            problems.append("Game executable is missing: game/sonic-shuffle-recomp")
        elif os.name == "nt":
            if not (executable.parent / "SDL3.dll").is_file():
                problems.append("SDL3.dll is missing next to the game executable.")
        if not station and not config.is_file():
            problems.append(f"Game configuration is missing: {config.name}")
        if sys.platform == "darwin" and getattr(sys, "frozen", False):
            game_dir = app_dir() / "game"
            for name in (
                "libSDL3.0.dylib",
                "libvulkan.1.dylib",
                "libMoltenVK.dylib",
                "MoltenVK_icd.json",
            ):
                if not (game_dir / name).is_file():
                    problems.append(f"macOS runtime is missing {name} in the app bundle.")
        if not image.is_file():
            problems.append("Disc image is missing.")
        elif manifest is None:
            problems.append("The disc image has not been prepared yet. Press Prepare image.")
        if os.name == "nt":
            ok, message = vulkan_probe()
            if not ok:
                problems.append(
                    message
                    + " Enable 3D acceleration and install the VM guest tools, or run "
                    "the game on a Windows PC with a Vulkan-capable GPU."
                )
        return problems

    def launch(
        self,
        image: Path,
        settings: dict,
        log: SessionLog,
        players: int = 0,
        seat: int = -1,
        resume: bool = False,
        lan_key: str = "",
        language_reload: bool = False,
    ) -> tuple[subprocess.Popen, Path | None]:
        self.language_slot = None
        manifest = self.prepared_for(image)
        if manifest is None:
            raise RuntimeError("Prepare the disc image before launching the game.")
        source_region = region = manifest.get('region', 'USA')
        runtime_image = Path(manifest["prepared_path"])
        upscale = settings.get('upscale_enabled') is True
        if region != 'USA' and (players or selection(settings) or upscale):
            runtime_image = disc_compat.runtime_image(self.image_cache(), manifest)
            # Only the common client understands the VS hooks, movie renderer
            # and network protocol. Keep the original region for save isolation.
            region = 'USA'
            log.write(f'{source_region} · common gameplay runtime')
        modded = players and lan_key.startswith('SS31-')
        station = None
        russian = None
        if modded:
            station, russian = self.online_packs(settings)
        elif players and lan_key:
            station = self.checked_station_client(lan_key)
        runtime = station
        if region == 'USA' and not players and (selection(settings) or settings.get('russian_enabled') is True or upscale):
            # Only NativeVS decodes replacement movies. Keep vanilla saves and
            # rules when it is running without a gameplay pack.
            runtime = require_runtime()
            if selection(settings):
                station = runtime.selected(settings)
                station.validate()
            if settings.get('russian_enabled') is True:
                russian = runtime.translation(settings.get('russian_folder'))
        elif settings.get('russian_enabled') is True and (
            region == 'Europe' or (region == 'Japan' and ntsc_resources())
        ):
            russian = translation(settings.get('russian_folder'))
        executable, config = self.game_files(region, runtime)
        if executable is None:
            raise FileNotFoundError("Build the port before launching the game.")
        if not config.is_file():
            raise FileNotFoundError(f"Game configuration is missing: {config}")
        bindings = self.save_bindings(
            self.binding_values, self.deadzone, self.trigger_ramp
        )
        self.save_settings(str(image), settings)
        command = [
            str(executable),
            "--config",
            str(config),
            "--disc",
            str(runtime_image),
            "--window",
            "--scale",
            str(settings["scale"]),
            "--volume",
            str(settings["volume"]),
            "--bindings",
            str(bindings),
        ]
        if settings["fullscreen"]:
            command.append("--fullscreen")
        if settings["aspect"] == "16:9":
            command.append("--wide-view")
        command += ["--msaa", str(settings.get("msaa", 1))]
        interpolation = "off" if station else settings.get("interpolation", "off")
        # A previous shell session may contain debug routes, a local mod,
        # developer probes or an online seat. Start with a clean game context.
        env = {k: v for k, v in os.environ.items() if not k.startswith('SS_')}
        if interpolation in ("auto", "smooth60"):
            command.append("--smooth60" if interpolation == "smooth60" else "--interpolate-auto")
            env.pop("DREAM_NO_INTERPOLATE", None)
        else:
            env["DREAM_NO_INTERPOLATE"] = "1"
        if sys.platform == "darwin":
            icd = app_dir() / "game" / "MoltenVK_icd.json"
            if icd.is_file():
                env["VK_ICD_FILENAMES"] = str(icd)
                env["VK_DRIVER_FILES"] = str(icd)
                log.write(f"vulkan ICD: {icd}")
        if players:
            settings = dict(settings, route='menu0', hd=modded and settings['hd'], mods=[], station_language='en')
            if modded:
                env['SS_ONLINE_MODS'] = '1'
            env['SS_ONLINE_PLAYERS'] = str(players)
            if 0 <= seat < players:
                env['SS_LOCAL_PORT'] = str(seat)
                if settings.get('separate_hand'):
                    env['SS_SEPARATE_HAND'] = '1'
                elif settings.get('pack'):
                    env['SS_HAND_ATLAS'] = str(Path(settings['pack']).expanduser().resolve()/ATLAS)
            command.extend(['--rtc-seed','123456789','--unthrottled','--present-mode','immediate'])
        temporary = configure_game(settings, command, env, station if not players or modded else None,
                                   resume and not players, russian, region=region, source_region=source_region)
        if 'SS_NTSC_MENU' in env:
            self.language_slot = Path(command[command.index('--save-file') + 1]).with_suffix('.language')
            if language_reload:
                command.extend(['--press', 'start@868', '--unthrottled-until-frame', '1100'])
        if modded:
            # Compare the actual mount used by this launch, including a restart
            # for catch-up. Do not start a match on a stale room signature.
            if env['SS_MOD_SIGNATURE'] != lan_key:
                shutil.rmtree(temporary, ignore_errors=True)
                raise ValueError('Your online client or active mods changed. Rejoin the room.')
        elif players and station:
            # Synchronized Classic. No local presets, checkpoints, quick routes,
            # or OS-specific settings may affect the simulation.
            env.update(SS_STATION_LAN_V1='1', SS_NATIVE_DATA=str(station.root), SS_NATIVE_LANG='en',
                       SS_VS_OPTIONS_DIR=str(temporary), DREAMCOMP_SETTINGS=str(temporary / 'Settings.ini'))
            command.extend(['--set', 'fps=60', '--texture-pack', str(station.root / 'Textures')])
        if players and temporary:
            env['SS_ONLINE_HUD'] = str(temporary/'online-hud.png')
        creationflags = 0
        if os.name == "nt":
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        try:
            log.write("command: " + " ".join(command))
            log.write(f"working directory: {app_dir()}")
            log.write(f"disc image: {image} ({_size_text(image.stat().st_size)})")
            log.write(f"bindings: {bindings}")
            log.write(f"interpolation: {interpolation}")
            if 'SS_MOVIE_HD' in env:
                intro = 'skipped' if 'SS_SKIP_BOOT' in env else 'enabled'
                log.write(f"AI Upscale: {env['SS_MOVIE_HD']} (intro {intro})")
            log.write("--- game output ---")
            with log.path.open("ab", buffering=0) as stream:
                process = subprocess.Popen(
                    command,
                    cwd=str(data_dir() if os.environ.get("RECOMPLAUNCHER_DATA") else app_dir()),
                    stdin=subprocess.PIPE if players else subprocess.DEVNULL,
                    stdout=stream,
                    stderr=subprocess.PIPE if players else subprocess.STDOUT,
                    env=env,
                    creationflags=creationflags,
                )
        except Exception:
            if temporary:
                shutil.rmtree(temporary, ignore_errors=True)
            raise
        if not players and not resume and station and 'S' in selection(settings):
            save = Path(command[command.index('--save-file') + 1])
            try:
                StationSlots.remember_intro(save, 'SS_SKIP_BOOT' in env)
            except OSError as exc:
                log.write(f'Could not remember the intro setting for VS replay: {exc}')
        return process, temporary


def _size_text(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"


def running_under_wine() -> bool:
    if os.name != "nt":
        return False
    try:
        return hasattr(ctypes.WinDLL("ntdll.dll"), "wine_get_version")
    except OSError:
        return False


def vulkan_probe() -> tuple[bool, str]:
    """Check that the Windows Vulkan loader exposes a surface-capable device."""
    if os.name != "nt":
        return True, "Vulkan probe skipped (not Windows)."
    try:
        library = ctypes.WinDLL("vulkan-1.dll")
    except OSError as exc:
        return False, f"Vulkan loader is missing: {exc}"

    class VkExtensionProperties(ctypes.Structure):
        _fields_ = [
            ("extensionName", ctypes.c_char * 256),
            ("specVersion", ctypes.c_uint32),
        ]

    count = ctypes.c_uint32(0)
    if library.vkEnumerateInstanceExtensionProperties(
        None, ctypes.byref(count), None
    ) != 0:
        return False, "Vulkan loader could not list instance extensions."
    extensions = (VkExtensionProperties * count.value)()
    if count.value:
        if library.vkEnumerateInstanceExtensionProperties(
            None, ctypes.byref(count), extensions
        ) != 0:
            return False, "Vulkan loader could not read instance extensions."
    names = {
        extensions[i].extensionName.decode("ascii", "replace")
        for i in range(count.value)
    }
    if "VK_KHR_surface" not in names:
        return False, (
            "Vulkan does not expose VK_KHR_surface. This machine or VM cannot "
            "create a Vulkan window surface."
        )

    class VkApplicationInfo(ctypes.Structure):
        _fields_ = [
            ("sType", ctypes.c_uint32),
            ("pNext", ctypes.c_void_p),
            ("pApplicationName", ctypes.c_char_p),
            ("applicationVersion", ctypes.c_uint32),
            ("pEngineName", ctypes.c_char_p),
            ("engineVersion", ctypes.c_uint32),
            ("apiVersion", ctypes.c_uint32),
        ]

    class VkInstanceCreateInfo(ctypes.Structure):
        _fields_ = [
            ("sType", ctypes.c_uint32),
            ("pNext", ctypes.c_void_p),
            ("flags", ctypes.c_uint32),
            ("pApplicationInfo", ctypes.POINTER(VkApplicationInfo)),
            ("enabledLayerCount", ctypes.c_uint32),
            ("ppEnabledLayerNames", ctypes.c_void_p),
            ("enabledExtensionCount", ctypes.c_uint32),
            ("ppEnabledExtensionNames", ctypes.c_void_p),
        ]

    app_info = VkApplicationInfo()
    app_info.sType = 0  # VK_STRUCTURE_TYPE_APPLICATION_INFO
    app_info.pApplicationName = b"Sonic Shuffle Launcher"
    app_info.applicationVersion = 1
    app_info.pEngineName = b"dreamcomp"
    app_info.engineVersion = 1
    app_info.apiVersion = 1 << 22  # Vulkan 1.0
    create_info = VkInstanceCreateInfo()
    create_info.sType = 1  # VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO
    create_info.pApplicationInfo = ctypes.pointer(app_info)
    instance = ctypes.c_void_p()
    if library.vkCreateInstance(
        ctypes.byref(create_info), None, ctypes.byref(instance)
    ) != 0:
        return False, "Vulkan loader is present, but no usable Vulkan driver answered."
    try:
        devices = ctypes.c_uint32(0)
        if library.vkEnumeratePhysicalDevices(
            instance, ctypes.byref(devices), None
        ) != 0:
            return False, "Vulkan could not enumerate physical devices."
        if devices.value == 0:
            return False, (
                "Vulkan loader is installed, but no Vulkan device was found. "
                "The GPU driver does not provide Vulkan."
            )
        return True, f"Vulkan OK: {devices.value} device(s), VK_KHR_surface present."
    finally:
        library.vkDestroyInstance(instance, None)


class PrepareWorker(QObject):
    progress = pyqtSignal(str)
    finished = pyqtSignal(bool, str, dict)

    def __init__(self, path: Path, *, rebuild=False) -> None:
        super().__init__()
        self.path = path
        self.rebuild = rebuild

    @pyqtSlot()
    def run(self) -> None:
        try:
            manifest = LauncherModel.prepare_image(self.path, self.progress.emit, rebuild=self.rebuild)
            self.finished.emit(True, "Image prepared.", manifest)
        except Exception as exc:  # noqa: BLE001 - shown to the player
            self.finished.emit(False, str(exc), {})


# ---------------------------------------------------------------------------
# Binding capture dialog
# ---------------------------------------------------------------------------


class BindingDialog(QDialog):
    def __init__(
        self,
        device: str,
        control_label: str,
        current: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.device = device
        self.control_label = control_label
        self.value: str | None = None
        self.setWindowTitle(f"Bind {control_label}")
        self.setModal(True)
        self.setMinimumWidth(480)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)

        title = QLabel(f"Bind “{control_label}”")
        title.setObjectName("dialogTitle")
        layout.addWidget(title)

        if device == "keyboard":
            hint = QLabel("Press the key you want to use. Escape cancels.")
            hint.setObjectName("note")
            hint.setWordWrap(True)
            layout.addWidget(hint)
            self.capture = QLabel("Waiting for a key…")
            self.capture.setObjectName("capture")
            self.capture.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.capture.setMinimumHeight(64)
            layout.addWidget(self.capture)
            self.current = QLabel(f"Current binding: {binding_label(current)}")
            self.current.setObjectName("note")
            layout.addWidget(self.current)
        else:
            hint = QLabel(
                "Choose the gamepad input. The game reads SDL's controller names, "
                "so any controller SDL recognises uses the same profile."
            )
            hint.setObjectName("note")
            hint.setWordWrap(True)
            layout.addWidget(hint)
            self.combo = QComboBox()
            for label, value in GAMEPAD_OPTIONS:
                self.combo.addItem(label, value)
            if current in GAMEPAD_LABELS:
                index = self.combo.findData(current)
                if index >= 0:
                    self.combo.setCurrentIndex(index)
            self.combo.setMinimumHeight(36)
            layout.addWidget(self.combo)

        buttons = QHBoxLayout()
        clear = QPushButton("Clear binding")
        clear.setObjectName("secondary")
        clear.clicked.connect(self._clear)
        buttons.addWidget(clear)
        buttons.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.setObjectName("secondary")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        self.ok = QPushButton("Bind")
        self.ok.setObjectName("launch")
        self.ok.clicked.connect(self._accept)
        self.ok.setEnabled(device == "gamepad")
        buttons.addWidget(self.ok)
        layout.addLayout(buttons)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().showEvent(event)
        if self.device == "keyboard":
            self.setFocus(Qt.FocusReason.OtherFocusReason)
            self.grabKeyboard()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API
        if self.device == "keyboard":
            self.releaseKeyboard()
        super().closeEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt API
        if self.device != "keyboard":
            super().keyPressEvent(event)
            return
        if event.key() == Qt.Key.Key_Escape:
            self.reject()
            return
        name = sdl_key_name(event)
        if name is None:
            self.capture.setText("This key cannot be bound — try another.")
            return
        self.value = f"key:{name}"
        self.capture.setText(binding_label(self.value))
        self.ok.setEnabled(True)
        self.current.setText(f"New binding: {binding_label(self.value)}")

    def _accept(self) -> None:
        if self.device == "gamepad":
            self.value = self.combo.currentData()
        if self.value is not None:
            self.accept()

    def _clear(self) -> None:
        self.value = ""
        self.accept()


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------


class PathLabel(QTextEdit):
    """Wrap even an unbroken filename, keeping the clipboard text intact."""
    def __init__(self, value: str, *, muted=False):
        super().__init__()
        self.setReadOnly(True)
        self.setTabChangesFocus(True)
        self.setStyleSheet('background:transparent; border:none;' +
                           ('color:#b4c8e3; font-size:13px;' if muted else ''))
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(0)
        self.document().documentLayout().documentSizeChanged.connect(
            lambda size: self.setFixedHeight(ceil(size.height())))
        self.setPlainText(value)

    def contextMenuEvent(self, event):
        menu = self.createStandardContextMenu()
        path = self.toolTip()
        if path:
            menu.addAction('Copy full path', lambda: QApplication.clipboard().setText(path))
        menu.exec(event.globalPos())
        menu.deleteLater()


class LauncherWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.model = LauncherModel()
        self.log = SessionLog()
        self.process: subprocess.Popen | None = None
        self.temporary: Path | None = None
        self.started_at = 0.0
        self.stopping = False
        self.log_position = 0
        self.image_ready = False
        self.prepared_manifest: dict | None = None
        self.prepare_notify = True
        self.prepare_thread: QThread | None = None
        self.prepare_worker: PrepareWorker | None = None
        self.binding_buttons: dict[str, dict[str, QPushButton]] = {
            "keyboard": {},
            "gamepad": {},
        }

        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(640, 560)
        self.resize(694, min(806, self.screen().availableGeometry().height() - 48))
        self._build_ui()
        self._apply_style()
        self._load_state()
        if '--online' in sys.argv:
            self.tabs.setCurrentWidget(self.online.page)

        self.process_timer = QTimer(self)
        self.process_timer.setInterval(300)
        self.process_timer.timeout.connect(self._poll_process)
        self.process_timer.start()

        self.log_timer = QTimer(self)
        self.log_timer.setInterval(500)
        self.log_timer.timeout.connect(self._poll_log)
        self.log_timer.start()
        self._poll_log()

    # -- UI ----------------------------------------------------------------

    def _build_ui(self):
        central = QWidget()
        central.setObjectName('shell')
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(26, 12, 26, 22)
        outer.setSpacing(10)
        logo = QLabel()
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setFixedHeight(104)
        pix = QPixmap(str(app_dir() / 'docs/images/logo.png'))
        if pix.isNull():
            logo.setText('SONIC SHUFFLE   /   RECOMPILED')
        else:
            pix = pix.scaledToHeight(208, Qt.TransformationMode.SmoothTransformation)
            pix.setDevicePixelRatio(2)
            logo.setPixmap(pix)
        outer.addWidget(logo)
        self.options = {}
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().setExpanding(True)
        self.game_tab = self._build_game_tab()
        self.controls_tab = self._build_controls_tab()
        self.logs_tab = self._build_logs_tab()
        self.save_tab = self._saves()
        self.online = Online(self, data_dir() / "OnlineSaves")
        self.station = None
        self.mod_tab = self._mods() if MODS_AVAILABLE or station_install() else None
        for name, page in [('Game',self.game_tab), ('Online',self.online.page), ('Video',self.video_tab), ('Extras',self._extras()),
                           ('Mods',self.mod_tab), ('Saves',self.save_tab),
                           ('Controls',self.controls_tab), ('Logs',self.logs_tab)]:
            if page is not None:
                self.tabs.addTab(page, name)
        self.tabs.currentChanged.connect(lambda _: self._refresh_slots())
        outer.addWidget(self.tabs, 1)
        footer = QHBoxLayout()
        self.footer_status = QLabel('Ready')
        self.footer_status.setObjectName('note')
        footer.addWidget(self.footer_status, 1)
        self.slot_badge = QPushButton()
        self.slot_badge.setObjectName('link')
        self.slot_badge.clicked.connect(lambda: self.tabs.setCurrentWidget(self.save_tab))
        footer.addWidget(self.slot_badge)
        outer.addLayout(footer)
        buttons = QHBoxLayout()
        self.stop_button = QPushButton('Stop Game')
        self.stop_button.clicked.connect(self._stop_game)
        self.stop_button.setEnabled(False)
        self.stop_button.hide()
        buttons.addWidget(self.stop_button)
        self.launch_button = QPushButton('▶    Launch Game')
        self.launch_button.setObjectName('launch')
        self.launch_button.setFixedHeight(52)
        self.launch_button.setEnabled(False)
        self.launch_button.clicked.connect(self._launch)
        buttons.addWidget(self.launch_button, 1)
        outer.addLayout(buttons)
        self.game_status = self.footer_status
        self.tabs.currentChanged.connect(self.online_footer)
        self.route.currentIndexChanged.connect(self._refresh_slots)
        self._refresh_slots()

    def _check(self, layout, key, title, default=True):
        box = QCheckBox(title)
        box.setChecked(bool(self.model.data.get(key, default)))
        self.options[key] = box.isChecked
        layout.addWidget(box)
        return box

    def _choice(self, layout, key, label, values):
        row = QHBoxLayout()
        row.addWidget(QLabel(label), 1)
        combo = QComboBox()
        for title, value in values:
            combo.addItem(title, value)
        combo.setMinimumWidth(222)
        combo.setCurrentIndex(max(0, combo.findData(self.model.data.get(key))))
        self.options[key] = combo.currentData
        row.addWidget(combo)
        layout.addLayout(row)
        return combo

    def _slider(self, layout, key, title):
        row = QHBoxLayout()
        label = QLabel(title)
        label.setMinimumWidth(110)
        row.addWidget(label)
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(0,100)
        slider.setValue(int(self.model.data.get(key, 100)))
        value = QLabel(f'{slider.value()}%')
        value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        value.setFixedWidth(52)
        slider.valueChanged.connect(lambda n: value.setText(f'{n}%'))
        row.addWidget(slider, 1)
        row.addWidget(value)
        layout.addLayout(row)
        self.options[key] = slider.value
        return slider

    def _export_dreamcast(self):
        title = 'Dreamcast · Russian 1.0'
        source, _ = QFileDialog.getOpenFileName(
            self, 'Select Sonic Shuffle · USA, Europe or Japan', self.disc_edit.text(),
            'Original Dreamcast disc (*.chd *.gdi *.bin)')
        if not source:
            return
        tools = app_dir() / 'tools'
        patch = None
        if not any((tools / item.name).is_file() for item in PATCHES.values()):
            selected, _ = QFileDialog.getOpenFileName(self, 'Select the translation patch for your disc region', '', 'Translation (*.xdelta)')
            if not selected:
                return
            patch = Path(selected)
        name, _ = QFileDialog.getSaveFileName(
            self, 'Save a new Russian CDI', str(Path(source).with_name('Sonic-Shuffle-RU-1.0.cdi')),
            'DiscJuggler (*.cdi)', options=QFileDialog.Option.DontConfirmOverwrite)
        if not name:
            return
        output = Path(name)
        if not output.suffix:
            output = output.with_suffix('.cdi')

        def task(progress, cancelled):
            return export_cdi(Path(source), patch, output, tools, progress, cancelled)

        def finished(path):
            QMessageBox.information(self, title, f'Russian CDI verified and saved.\n{path}')

        run_progress(self, title, 'Checking the disc region and creating a Russian CDI…', task, finished)

    def _extras(self):
        page, _, body = self._scroll_page()
        card, layout = self._card('GAME ART')
        self._choice(layout, 'recompiled_logo', 'Title screen logo',
                     [('New · Recompiled', True), ('Original · Dreamcast', False)])
        self.font_option = self._check(layout, 'font', 'HD dialogue and subtitles')
        self._check(layout, 'shadows', 'Dynamic character shadows')
        default = workspace() / 'localization/textures/hd/pack' if workspace() else data_dir() / 'Textures'
        enable_hd = self._check(layout, 'hd', 'HD texture pack', False)
        row = QHBoxLayout()
        self.pack = QLineEdit(self.model.data.get('pack', str(default)))
        self.pack.setClearButtonEnabled(True)
        self.pack.setPlaceholderText('Leave empty for the built-in HD scenery')
        self.pack.setToolTip('Enable HD texture pack and clear this path to use only the selected mods’ HD assets.')
        row.addWidget(self.pack,1)
        browse = QPushButton('Choose folder')
        browse.clicked.connect(lambda: self.pack.setText(
            QFileDialog.getExistingDirectory(self,'HD texture pack',self.pack.text()) or self.pack.text()))
        row.addWidget(browse)
        layout.addLayout(row)
        install_controls(self, layout, assets(), data_dir() / 'Textures/HD-4x-v1', self.pack, enable_hd, 'HD')
        body.addWidget(card)
        card, layout = self._card('DREAMCAST')
        hint = QLabel('USA, Europe or Japan · Select an original CHD, GDI or track 3 BIN. The patch is selected automatically. The CDI keeps the disc region and uses the translated US game. Allow 2 GB free.')
        hint.setWordWrap(True)
        layout.addWidget(hint)
        export = QPushButton('Export Russian CDI · 1.0')
        export.clicked.connect(self._export_dreamcast)
        layout.addWidget(export)
        body.addWidget(card)
        card, layout = self._card('CONTROLLER')
        self._choice(layout,'prompts','Button icons', [('Automatic','auto'),('Keyboard','keyboard'),
            ('PlayStation','ps'),('Xbox','xbox'),('PlayStation 3','ps3'),('Xbox 360','xbox360'),('Dreamcast','dc')])
        self._choice(layout,'rumble_mode','Rumble profile',[(x.title(),x) for x in ('dynamic','soft','classic')])
        self._slider(layout, 'rumble', 'Strength')
        body.addWidget(card)
        body.addStretch()
        return page

    def _saves(self):
        page, _, body = self._scroll_page()
        card, layout = self._card('SAVE FILES')
        self.slot = self.model.data.get('slot', 1)
        self.slot_buttons = []
        for n in range(1,4):
            button = QPushButton()
            button.setObjectName('slot')
            button.setCheckable(True)
            button.clicked.connect(lambda _, i=n: self._select_slot(i))
            self.slot_buttons.append(button)
            layout.addWidget(button)
        row = QHBoxLayout()
        folder = QPushButton('Open folder')
        folder.clicked.connect(lambda: self._open_folder(self._slot_store().root))
        row.addWidget(folder)
        row.addStretch()
        self.backup = QPushButton('Back up now')
        self.backup.clicked.connect(lambda: self._save_action(False))
        row.addWidget(self.backup)
        layout.addLayout(row)
        body.addWidget(card)
        card, layout = self._card('BACKUPS')
        self.copies = QComboBox()
        layout.addWidget(self.copies)
        self.restore = QPushButton('Restore selected backup')
        self.restore.clicked.connect(lambda: self._save_action(True))
        layout.addWidget(self.restore)
        layout.addWidget(QLabel('Restoring keeps a copy of the current file.'))
        body.addWidget(card)
        body.addStretch()
        return page

    def _open_folder(self, path):
        path.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _select_slot(self, slot):
        self.slot = slot
        self._refresh_slots()

    def _region(self):
        return (self.prepared_manifest or {}).get('region', 'USA')

    def _slot_store(self):
        if not self.station or not self._common_ready():
            return slots(region=self._region())
        active = ''.join(code for code, box in self.game_packs.items() if box.isChecked())
        return slots(bool(active), active if self.split_content else '', region=self._region(),
                     shared=self.split_content and self.upscale.isChecked())

    def _common_ready(self):
        return self._region() == 'USA' or bool(self.prepared_manifest.get('compatibility'))

    def _refresh_slots(self):
        store = self._slot_store()
        mod = isinstance(store, StationSlots)
        if self.station is not None:
            shared = self._common_ready() and (mod or (self.split_content and self.upscale.isChecked()))
            if self.split_content:
                self.compatibility_hint.setVisible(shared and self._region() != 'USA')
                self.upscale.setEnabled(self._common_ready() or self.upscale.isChecked())
            self.skip_option.setEnabled(shared or self._region() == 'USA')
            self.font_option.setEnabled(shared or self._region() == 'USA')
            for box in self.game_packs.values():
                box.setEnabled(self._common_ready() or box.isChecked())
        self.route.setEnabled(not mod and self._region() == 'USA')
        self.interpolation_box.setEnabled(not mod)
        if self.station is not None:
            self.station_language.setEnabled(mod and not self.russian.isChecked())
            if mod and self.russian.isChecked() and ntsc_resources():
                try:
                    russian = ntsc_language.selected(store.file(self.slot).with_suffix('.language'), 'USA')
                    self.station_language.setCurrentIndex(self.station_language.findData('ru' if russian else 'en'))
                except OSError as exc:
                    self.log.write(f'Cannot read language preference: {exc}')
            checkpoint = store.checkpoint(self.slot) if mod and self.station.isChecked() else None
            available = checkpoint is not None and checkpoint.is_file()
            self.station_resume.setEnabled(available)
            if not available or self.station_resume.property('checkpoint') != str(checkpoint):
                self.station_resume.setChecked(False)
            self.station_resume.setProperty('checkpoint', str(checkpoint) if available else None)
            self.station_resume.setToolTip(
                'Your checkpoint is kept if you start a new game.' if available
                else 'No unfinished game in this profile.' if checkpoint else 'Enable Station Square first.')
        badge = f'VS  ·  Profile {self.slot}   ›' if mod else (
            f'Save File {self.slot}   ›' if self._region() != 'USA' or self.route.currentData() == 'play'
            else 'Quick launch  ·  Temporary save')
        self.slot_badge.setText(badge)
        for n, button in enumerate(self.slot_buttons, 1):
            file = store.file(n)
            date = datetime.datetime.fromtimestamp(file.stat().st_mtime).strftime('%d %b %Y   %H:%M') if file.is_file() else 'New game'
            button.setChecked(n == self.slot)
            button.setText(('✓    ' if n == self.slot else '      ') + f'Save File {n}       ·       {date}')
        self.backup.setEnabled(store.file(self.slot).is_file())
        self.copies.clear()
        for path in sorted(store.backups(self.slot).glob('*.sav'), reverse=True):
            self.copies.addItem(path.stem, path)
        self.restore.setEnabled(bool(self.copies.count()))
        if not self.copies.count():
            self.copies.addItem('No backups yet')

    def _save_action(self, restore):
        store, slot = self._slot_store(), self.slot
        try:
            if restore:
                source = self.copies.currentData()
                if source is None or QMessageBox.question(
                    self, 'Restore backup', f'Restore Save File {slot}?'
                ) != QMessageBox.StandardButton.Yes:
                    return
                store.restore(slot, source)
            else:
                store.backup(slot)
            self._refresh_slots()
        except (ValueError,OSError) as exc:
            QMessageBox.warning(self, 'Save files', str(exc))

    def _package_folder(self, layout, key, title, placeholder, box, default):
        row = QHBoxLayout()
        row.addWidget(box)
        path = QLineEdit(self.model.data.get(key, default))
        path.setPlaceholderText(placeholder)
        path.setClearButtonEnabled(True)
        self.options[key] = path.text
        browse = QPushButton('Browse…')
        browse.clicked.connect(lambda: path.setText(
            QFileDialog.getExistingDirectory(self, title, path.text()) or path.text()))
        row.addWidget(path, 1)
        row.addWidget(browse)
        layout.addLayout(row)
        return path

    def _selected_station(self):
        if self._common_ready() and self.station and any(box.isChecked() for box in self.game_packs.values()):
            return station_install().selected(self._settings())
        return None

    def _language_pack(self, checked):
        language = self.station_language
        if checked:
            language.setProperty('prior', language.currentData())
            language.setCurrentIndex(language.findData('ru'))
        elif language.property('prior'):
            language.setCurrentIndex(language.findData(language.property('prior')))
            language.setProperty('prior', None)

    def _mods(self):
        page, _, body = self._scroll_page()
        runtime = station_install()
        if runtime:
            self.split_content = (runtime.root / 'Core').is_dir()
            self.game_packs = {}
            rows = GAME_PACKS if self.split_content else (('S', 'station', 'Station-Square', 'Station Square and VS modes'),)
            if self.split_content:
                installer, tools = self._card('INSTALL A MOD')
                picker = QComboBox()
                tools.addWidget(picker)
                actions = QStackedLayout()
                tools.addLayout(actions)
                picker.currentIndexChanged.connect(actions.setCurrentIndex)
                body.addWidget(installer)
            card, layout = self._card('ACTIVE MODS')
            # Migrate the old combined pack only if the existing path actually contains it.
            old = self.model.data.get('station_folder')
            legacy = old and 'modes_enabled' not in self.model.data and (Path(old) / 'Players/Meshes/9.mesh').is_file()
            rows = (*rows, ('', 'russian', 'Russian', 'Russian text and textures'))
            if self.split_content:
                rows = (*rows, ('', 'upscale', 'AI-Upscale', 'AI Upscale · 1080p movies'))
            for code, key, package, label in rows:
                box = QCheckBox(label)
                box.setMinimumWidth(201)
                migrated = bool(code and legacy and self.model.data.get('station_enabled') is True)
                box.setChecked(self.model.data.get(key + '_enabled', migrated) is True)
                self.options[key + '_enabled'] = box.isChecked
                setattr(self, key, box)
                if code:
                    self.game_packs[code] = box
                path = self._package_folder(layout, key + '_folder', 'Choose ' + package,
                                            package + ' folder', box, old if code and legacy else '')
                setattr(self, key + '_folder', path)
                if self.split_content:
                    panel = QWidget()
                    buttons = QVBoxLayout(panel)
                    buttons.setContentsMargins(0, 0, 0, 0)
                    install_controls(self, buttons, assets(), data_dir() / 'Packs' / package, path, box, package)
                    actions.addWidget(panel)
                    picker.addItem(label)
                elif key == 'russian':
                    install_controls(self, layout, assets(), data_dir() / 'Packs' / package, path, box, package)
            body.addWidget(card)
            card, layout = self._card('LOCAL VS')
            self.station_language = self._choice(layout, 'station_language', 'New menu language',
                                                 [('English', 'en'), ('Русский', 'ru')])
            self.station_resume = QCheckBox('Continue the unfinished VS game in this profile')
            layout.addWidget(self.station_resume)
            self.options['station_language'] = lambda: (self.station_language.property('prior') or
                                                         self.station_language.currentData())
            self.russian.toggled.connect(self._language_pack)
            for box in (*self.game_packs.values(), self.russian):
                box.toggled.connect(self._refresh_slots)
            if self.split_content:
                self.upscale.toggled.connect(self._refresh_slots)
                self.compatibility_hint = QLabel(
                    'Gameplay mods and AI Upscale use the shared English / Russian game client '
                    'with separate save slots. Disable them to return to the original disc languages.')
                self.compatibility_hint.setWordWrap(True)
                self.compatibility_hint.hide()
                layout.addWidget(self.compatibility_hint)
            self._language_pack(self.russian.isChecked())
            tip = QLabel('Each gameplay mod selection has separate saves. HD textures follow Extras. ' +
                         ('To use these packs online, check Play online with active mods in Online.'
                          if self.online.mods_online else 'Online uses the base game by default.'))
            tip.setWordWrap(True)
            layout.addWidget(tip)
            body.addWidget(card)
        if not MODS_AVAILABLE:
            body.addStretch()
            return page
        card, layout = self._card('MOD LOAD ORDER')
        tip = QLabel('Enable folders with the same layout as the disc. The first enabled mod wins when files overlap.')
        tip.setWordWrap(True)
        layout.addWidget(tip)
        self.mods = QListWidget()
        self.mods.setMinimumHeight(230)
        self.mods.setToolTip("Folders are loaded from top to bottom.")
        self.mods.setAlternatingRowColors(True)
        layout.addWidget(self.mods)
        row = QHBoxLayout()
        for text, action in [('Add folder',self._add_mod),('Move up',lambda: self._move_mod(-1)),
                             ('Move down',lambda: self._move_mod(1)),('Remove',lambda: self.mods.takeItem(self.mods.currentRow()))]:
            button = QPushButton(text)
            button.clicked.connect(action)
            row.addWidget(button)
        layout.addLayout(row)
        body.addWidget(card)
        body.addStretch()
        entries = self.model.data.get('mods')
        folders = {}
        if isinstance(entries, list):
            for entry in entries:
                if (isinstance(entry, list) and len(entry) == 2
                        and isinstance(entry[0], str) and isinstance(entry[1], bool)):
                    folders[entry[0]] = entry[1]
        root = (workspace() or data_dir()) / 'mods'
        for parent in (root,root/'generated'):
            if parent.is_dir():
                for mod in sorted(parent.iterdir()):
                    if mod.is_dir() and not mod.name.startswith('.') and mod.name != 'generated':
                        folders.setdefault(str(mod.resolve()), False)
        for folder, enabled in folders.items():
            self._insert_mod(folder,enabled)
        return page

    def _insert_mod(self, folder, enabled):
        item = QListWidgetItem(Path(folder).name if Path(folder).is_dir() else 'Missing  ·  ' + Path(folder).name)
        item.setToolTip(folder)
        item.setCheckState(Qt.CheckState.Checked if enabled else Qt.CheckState.Unchecked)
        self.mods.addItem(item)

    def _add_mod(self):
        folder = QFileDialog.getExistingDirectory(self, 'Choose mod folder',str((workspace() or data_dir()) / 'mods'))
        if folder and folder not in [path for path, _ in self._mod_list()]:
            self._insert_mod(folder,True)

    def _mod_list(self):
        return [(item.toolTip(), item.checkState() == Qt.CheckState.Checked)
                for item in (self.mods.item(i) for i in range(self.mods.count()))]

    def _move_mod(self, step):
        row = self.mods.currentRow()
        if row >= 0 and 0 <= row + step < self.mods.count():
            self.mods.insertItem(row + step, self.mods.takeItem(row))
            self.mods.setCurrentRow(row + step)

    @staticmethod
    def _scroll_page() -> tuple[QScrollArea, QWidget, QVBoxLayout]:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        content.setObjectName("page")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(1, 13, 9, 3)
        layout.setSpacing(12)
        scroll.setWidget(content)
        return scroll, content, layout

    @staticmethod
    def _card(title: str) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 11, 18, 11)
        layout.setSpacing(10)
        label = QLabel(title)
        label.setObjectName("section")
        layout.addWidget(label)
        return card, layout

    def _build_game_tab(self) -> QWidget:
        scroll, _content, layout = self._scroll_page()

        disc_card, disc_layout = self._card("SONIC SHUFFLE  ·  DREAMCAST DISC")
        disc_row = QHBoxLayout()
        disc_row.setSpacing(10)
        self.disc_edit = QLineEdit()
        self.disc_edit.setPlaceholderText("Select a CHD, GDI, CUE, CDI or zipped GDI…")
        self.disc_edit.setMinimumHeight(36)
        self.disc_edit.setReadOnly(True)
        self.disc_edit.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.disc_edit.hide()
        self.disc_name = PathLabel(DISC_HINT)
        self.disc_edit.textChanged.connect(self._on_disc_changed)
        disc_row.addWidget(self.disc_name, 1)
        self.browse_button = QPushButton("Browse…")
        self.browse_button.setObjectName("secondary")
        self.browse_button.setMinimumHeight(36)
        self.browse_button.clicked.connect(self._browse)
        disc_row.addWidget(self.browse_button)
        disc_layout.addLayout(disc_row)

        action_row = QHBoxLayout()
        action_row.setSpacing(10)
        self.prepare_button = QPushButton("Prepare image")
        self.prepare_button.setEnabled(False)
        self.prepare_button.setObjectName("secondary")
        self.prepare_button.setMinimumHeight(40)
        self.prepare_button.clicked.connect(lambda: self._prepare_image(notify=True))
        action_row.addWidget(self.prepare_button)
        self.rebuild_button = QPushButton("Rebuild")
        self.rebuild_button.setEnabled(False)
        self.rebuild_button.setObjectName("secondary")
        self.rebuild_button.setMinimumHeight(40)
        self.rebuild_button.clicked.connect(self._rebuild_image)
        action_row.addWidget(self.rebuild_button)
        self.status = QLabel("Choose a game image to begin.")
        self.status.setObjectName("status")
        self.status.setWordWrap(True)
        action_row.addWidget(self.status, 1)
        disc_layout.addLayout(action_row)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(4)
        self.progress.hide()
        disc_layout.addWidget(self.progress)
        layout.addWidget(disc_card)

        card, launch = self._card("LAUNCH OPTIONS")
        self.route = self._choice(launch,'route','Start at',[(name if key=='play' else group+'  /  '+name,key)
                                  for key,(group,name,_,_) in routes().items()])
        self.route.setMaxVisibleItems(12)
        self.route.setCurrentIndex(0)
        self.skip_option = self._check(launch,'skip','Skip intro',False)
        layout.addWidget(card)
        card, audio = self._card("AUDIO")
        self.volume_slider = self._slider(audio,'volume','Master')
        for channel in ('Music','Effects','Voices'):
            self._slider(audio,channel.lower(),channel)
        layout.addWidget(card)
        layout.addStretch()
        self.game_scroll = scroll
        self.video_tab, _, layout = self._scroll_page()
        settings_card, settings_layout = self._card("DISPLAY")
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(12)
        grid.setColumnStretch(1, 1)
        grid.setColumnMinimumWidth(0, 180)

        self.scale_box = QComboBox()
        for value in range(1, 9):
            width, height = 640 * value, 480 * value
            self.scale_box.addItem(f"{value}x  —  {width}×{height}", value)
        self.scale_box.setMinimumHeight(36)
        grid.addWidget(QLabel("Resolution scale"), 0, 0)
        grid.addWidget(self.scale_box, 0, 1)

        self.aspect_box = QComboBox()
        self.aspect_box.addItem("4:3  —  native", "4:3")
        self.aspect_box.addItem("16:9  —  expanded view", "16:9")
        self.aspect_box.addItem("16:10  —  handheld", "16:10")
        self.aspect_box.addItem("21:9  —  ultrawide", "21:9")
        self.aspect_box.setMinimumHeight(36)
        grid.addWidget(QLabel("Display aspect"), 1, 0)
        grid.addWidget(self.aspect_box, 1, 1)

        for pixels in (800,1080,1440,2160):
            self.scale_box.addItem(f'{pixels}p',pixels)
        self.fullscreen_box = QCheckBox("Start in fullscreen")
        self.fullscreen_box.setMinimumHeight(30)
        grid.addWidget(QLabel("Window"), 3, 0)
        grid.addWidget(self.fullscreen_box, 3, 1)

        self.interpolation_box = QComboBox()
        self.interpolation_box.addItem("Off  —  fastest", "off")
        self.interpolation_box.addItem("Auto  —  above 60 Hz", "auto")
        self.interpolation_box.addItem("60 FPS  —  smooth 30 Hz scenes", "smooth60")
        self.interpolation_box.setMinimumHeight(36)
        grid.addWidget(QLabel("Frame interpolation"), 4, 0)
        grid.addWidget(self.interpolation_box, 4, 1)
        self.msaa_box = QComboBox()
        for samples in (1, 2, 4):
            self.msaa_box.addItem("Off" if samples == 1 else f"MSAA {samples}×", samples)
        self.msaa_box.setMinimumHeight(36)
        grid.addWidget(QLabel("Edge smoothing"), 5, 0)
        grid.addWidget(self.msaa_box, 5, 1)
        self.aspect_box.currentIndexChanged.connect(self._resolution_labels)
        settings_layout.addLayout(grid)

        preset_row = QHBoxLayout()
        preset = QPushButton("Fast  ·  1×")
        preset.setToolTip("Use native resolution and avoid presenting duplicate frames on slower PCs.")
        preset.setObjectName("secondary")
        preset.setMinimumHeight(34)
        preset.clicked.connect(self._apply_fast_preset)
        preset_row.addWidget(preset)
        self.deck_button = QPushButton("Steam Deck  ·  1280 × 800")
        self.deck_button.setObjectName("secondary")
        self.deck_button.setMinimumHeight(34)
        self.deck_button.setToolTip("Experimental • Fullscreen, 4× filtering, MSAA off, smooth 60 FPS offline")
        self.deck_button.clicked.connect(self._apply_deck_preset)
        preset_row.addWidget(self.deck_button)
        settings_layout.addLayout(preset_row)

        layout.addWidget(settings_card)
        card, fx = self._card("IMAGE QUALITY")
        self.filter_box = self._choice(fx, 'af', 'Anisotropic filtering', [(f'{n}×',n) for n in (16,8,4,2,1)])
        self.edge_box = self._check(fx,'edges','Smooth character outlines')
        layout.addWidget(card)
        layout.addStretch()
        return scroll

    def _build_controls_tab(self) -> QWidget:
        scroll, _content, layout = self._scroll_page()

        card, card_layout = self._card("CONTROLLER BINDINGS")
        intro = QLabel(
            "Choose a device, then press a binding button to assign a new input. "
            "Bindings are written to your user profile and passed to the game on launch."
        )
        intro.setObjectName("note")
        intro.setWordWrap(True)
        card_layout.addWidget(intro)

        device_row = QHBoxLayout()
        device_row.setSpacing(10)
        device_row.addWidget(QLabel("Editing device"))
        self.device_box = QComboBox()
        self.device_box.addItem("Keyboard", "keyboard")
        self.device_box.addItem("Gamepad", "gamepad")
        self.device_box.setMinimumHeight(36)
        self.device_box.setMinimumWidth(180)
        self.device_box.currentIndexChanged.connect(self._switch_device)
        device_row.addWidget(self.device_box)
        device_row.addStretch(1)
        reset = QPushButton("Reset defaults")
        reset.setObjectName("secondary")
        reset.setMinimumHeight(36)
        reset.clicked.connect(self._reset_bindings)
        device_row.addWidget(reset)
        card_layout.addLayout(device_row)

        self.binding_stack = QStackedWidget()
        self.binding_stack.setObjectName("bindingStack")
        self.binding_stack.setStyleSheet("background: transparent;")
        self.binding_stack.addWidget(self._build_binding_page("keyboard"))
        self.binding_stack.addWidget(self._build_binding_page("gamepad"))
        card_layout.addWidget(self.binding_stack)
        layout.addWidget(card)

        options_card, options_layout = self._card("STICK & TRIGGERS")
        options_grid = QGridLayout()
        options_grid.setHorizontalSpacing(18)
        options_grid.setVerticalSpacing(12)
        options_grid.setColumnStretch(1, 1)
        options_grid.setColumnMinimumWidth(0, 180)

        deadzone_row = QHBoxLayout()
        deadzone_row.setSpacing(12)
        self.deadzone_slider = QSlider(Qt.Orientation.Horizontal)
        self.deadzone_slider.setRange(0, 50)
        self.deadzone_slider.setMinimumHeight(30)
        self.deadzone_value = QLabel("20 %")
        self.deadzone_value.setObjectName("value")
        self.deadzone_value.setFixedWidth(56)
        self.deadzone_slider.valueChanged.connect(
            lambda value: self.deadzone_value.setText(f"{value} %")
        )
        deadzone_row.addWidget(self.deadzone_slider, 1)
        deadzone_row.addWidget(self.deadzone_value)
        options_grid.addWidget(QLabel("Stick deadzone"), 0, 0)
        options_grid.addLayout(deadzone_row, 0, 1)

        self.trigger_ramp_box = QCheckBox("Ramp digital triggers over about 150 ms")
        self.trigger_ramp_box.setMinimumHeight(30)
        options_grid.addWidget(QLabel("Triggers"), 1, 0)
        options_grid.addWidget(self.trigger_ramp_box, 1, 1)
        options_layout.addLayout(options_grid)
        hint = QLabel(
            "A deadzone keeps a worn stick from steering on its own. Trigger ramping "
            "softens the jump from a keyboard's fully-down key to a full trigger."
        )
        hint.setObjectName("note")
        hint.setWordWrap(True)
        options_layout.addWidget(hint)
        layout.addWidget(options_card)
        layout.addStretch(1)
        return scroll

    def _build_binding_page(self, device: str) -> QWidget:
        page = QWidget()
        page.setObjectName("page")
        grid = QGridLayout(page)
        grid.setContentsMargins(0, 8, 0, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)
        grid.setColumnMinimumWidth(0, 190)

        header = QLabel("CONTROL")
        header.setObjectName("columnHeader")
        grid.addWidget(header, 0, 0)
        header = QLabel("BINDING")
        header.setObjectName("columnHeader")
        grid.addWidget(header, 0, 1)

        for row, (label, key) in enumerate(CONTROLS, start=1):
            grid.addWidget(QLabel(label), row, 0)
            button = QPushButton()
            button.setObjectName("bind")
            button.setMinimumHeight(36)
            button.clicked.connect(
                lambda _checked=False, d=device, k=key: self._edit_binding(d, k)
            )
            self.binding_buttons[device][key] = button
            grid.addWidget(button, row, 1)
            clear = QPushButton("Clear")
            clear.setObjectName("secondary")
            clear.setMinimumHeight(36)
            clear.clicked.connect(
                lambda _checked=False, d=device, k=key: self._clear_binding(d, k)
            )
            grid.addWidget(clear, row, 2)
        return page

    def _build_logs_tab(self) -> QWidget:
        scroll, _content, layout = self._scroll_page()
        card, card_layout = self._card("SESSION LOG")
        note = QLabel(
            "Every launch writes the game's stdout and stderr here. If the game exits "
            "immediately, this tab shows the reason."
        )
        note.setObjectName("note")
        note.setWordWrap(True)
        card_layout.addWidget(note)

        path_row = QHBoxLayout()
        self.log_path = PathLabel(str(self.log.path), muted=True)
        self.log_path.setToolTip(str(self.log.path))
        path_row.addWidget(self.log_path, 1)
        open_folder = QPushButton("Open log folder")
        open_folder.setObjectName("secondary")
        open_folder.clicked.connect(self._open_log_folder)
        path_row.addWidget(open_folder)
        card_layout.addLayout(path_row)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.log_view.setMinimumHeight(420)
        card_layout.addWidget(self.log_view, 1)

        buttons = QHBoxLayout()
        diagnostics = QPushButton("Run diagnostics")
        diagnostics.setObjectName("secondary")
        diagnostics.clicked.connect(self._run_diagnostics)
        buttons.addWidget(diagnostics)
        refresh = QPushButton("Refresh")
        refresh.setObjectName("secondary")
        refresh.clicked.connect(self._poll_log)
        buttons.addWidget(refresh)
        copy = QPushButton("Copy log")
        copy.setObjectName("secondary")
        copy.clicked.connect(self._copy_log)
        buttons.addWidget(copy)
        buttons.addStretch(1)
        card_layout.addLayout(buttons)
        layout.addWidget(card, 1)
        return scroll

    # -- Style -------------------------------------------------------------

    def _apply_style(self):
        theme = (assets() / 'theme.qss').read_text(encoding='utf-8')
        for icon in ('arrow','check'):
            theme = theme.replace('@'+icon, '"' + (assets() / (icon+'.svg')).as_posix() + '"')
        self.setStyleSheet(theme)
        self._resolution_labels()

    def _resolution_labels(self):
        ratio = {'16:10':16/10, '16:9':16/9, '21:9':21/9, '4:3':4/3}[self.aspect_box.currentData()]
        for index in range(self.scale_box.count()):
            value = self.scale_box.itemData(index)
            height = value if value > 8 else 480 * value
            label = f'{value}p' if value > 8 else f'{value}×'
            self.scale_box.setItemText(index, f'{label}   ·   {round(height*ratio)} × {height}')

    def _load_state(self) -> None:
        data = self.model.data
        saved_disc = str(data.get("disc", ""))
        if workspace() and not Path(saved_disc).is_file():
            local = workspace() / 'workspace/runtime/iso/Sonic Shuffle (USA).chd'
            if local.is_file():
                saved_disc = str(local)
        self.disc_edit.setText(saved_disc)
        index = self.scale_box.findData(int(data.get("height") or data.get("scale", 2)))
        self.scale_box.setCurrentIndex(index if index >= 0 else 1)
        index = self.aspect_box.findData(data.get("aspect", "16:9"))
        self.aspect_box.setCurrentIndex(index if index >= 0 else 0)
        self.volume_slider.setValue(int(data.get("volume", 100)))
        self.fullscreen_box.setChecked(bool(data.get("fullscreen", False)))
        index = self.interpolation_box.findData(data.get("interpolation", "smooth60"))
        self.interpolation_box.setCurrentIndex(index if index >= 0 else 0)
        self.msaa_box.setCurrentIndex(max(0, self.msaa_box.findData(data.get("msaa", 4))))
        self.deadzone_slider.setValue(int(self.model.deadzone))
        self.trigger_ramp_box.setChecked(bool(self.model.trigger_ramp))
        self._refresh_binding_buttons()
        self._write_startup_log()
        self.game_scroll.verticalScrollBar().setValue(0)
        if saved_disc:
            self.status.setText("Remembered image — preparing…")
            self._prepare_image(notify=False)

    def _settings(self) -> dict:
        return {
            **{key: get() for key,get in self.options.items()},
            "slot": self.slot, "pack": self.pack.text(),
            "separate_hand": self.online.separate_hand.isChecked(),
            "mods": self._mod_list() if MODS_AVAILABLE else self.model.data.get("mods", []),
            "height": self.scale_box.currentData() if self.scale_box.currentData()>8 else 0,
            "scale": self.scale_box.currentData() if self.scale_box.currentData()<=8 else 1,
            "msaa": self.msaa_box.currentData(),
            "aspect": str(self.aspect_box.currentData() or "4:3"),
            "volume": int(self.volume_slider.value()),
            "fullscreen": bool(self.fullscreen_box.isChecked()),
            "interpolation": str(self.interpolation_box.currentData() or "off"),
        }

    def _apply_deck_preset(self):
        for box, value in ((self.aspect_box, "16:10"), (self.scale_box, 800),
                           (self.filter_box, 4), (self.msaa_box, 1),
                           (self.interpolation_box, "smooth60")):
            box.setCurrentIndex(box.findData(value))
        self.edge_box.setChecked(True)
        self.fullscreen_box.setChecked(True)
        self.footer_status.setText("Handheld  ·  1280 × 800  ·  Experimental")

    def _apply_fast_preset(self) -> None:
        self.scale_box.setCurrentIndex(0)
        self.msaa_box.setCurrentIndex(0)
        self.filter_box.setCurrentIndex(self.filter_box.findData(1))
        self.edge_box.setChecked(False)
        self.interpolation_box.setCurrentIndex(0)
        self.fullscreen_box.setChecked(False)
        message = "Fast preset applied: 1× scale, 1× filtering, smoothing and interpolation off."
        self.footer_status.setText(message)
        self.log.write(message)

    def _save_settings(self) -> None:
        self.model.deadzone = int(self.deadzone_slider.value())
        self.model.trigger_ramp = bool(self.trigger_ramp_box.isChecked())
        self.model.save_bindings(
            self.model.binding_values,
            self.model.deadzone,
            self.model.trigger_ramp,
        )
        self.model.save_settings(self.disc_edit.text().strip(), self._settings())

    # -- Disc image --------------------------------------------------------

    @pyqtSlot()
    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Sonic Shuffle for Dreamcast",
            str(Path(self.disc_edit.text()).parent) if self.disc_edit.text() else "",
            "Dreamcast images (*.chd *.gdi *.cdi *.cue *.zip);;All files (*)",
        )
        if path:
            self.disc_edit.setText(path)
            self._prepare_image(notify=True)

    @pyqtSlot(str)
    def _on_disc_changed(self, value: str) -> None:
        self.disc_name.setPlainText(Path(value).name or DISC_HINT)
        self.disc_name.setToolTip(value)
        self.image_ready = False
        self.prepared_manifest = None
        self.launch_button.setEnabled(False)
        self.prepare_button.setEnabled(bool(value.strip()))
        self.rebuild_button.setEnabled(bool(value.strip()))
        self.game_status.setText("Waiting for the image to be prepared.")

    def _rebuild_image(self) -> None:
        self._prepare_image(rebuild=True, notify=True)

    def _prepare_image(self, rebuild: bool = False, notify: bool = True) -> None:
        if self.prepare_thread is not None:
            if self.prepare_thread.isRunning():
                return
            # The worker signalled completion but its QThread cleanup has not been
            # delivered yet. Finish that bookkeeping before starting another one.
            self.prepare_thread.wait(2000)
            self.prepare_thread.deleteLater()
            self.prepare_thread = None
            self.prepare_worker = None
        text = self.disc_edit.text().strip()
        if not text:
            return
        image = Path(text).expanduser()
        self.prepare_notify = notify
        self.prepared_manifest = None
        self.image_ready = False
        self.launch_button.setEnabled(False)
        self.prepare_button.setEnabled(False)
        self.rebuild_button.setEnabled(False)
        self.browse_button.setEnabled(False)
        # Until the disc is identified, the default USA profile may be unrelated.
        self.tabs.setTabEnabled(self.tabs.indexOf(self.save_tab), False)
        self.slot_badge.setEnabled(False)
        self.progress.show()
        self.status.setText("Preparing image…")
        self.game_status.setText("Preparing the disc image…")
        self.log.write(("rebuilding " if rebuild else "preparing ") + f"image: {image}")
        self.prepare_thread = QThread(self)
        self.prepare_worker = PrepareWorker(image, rebuild=rebuild)
        self.prepare_worker.moveToThread(self.prepare_thread)
        self.prepare_thread.started.connect(self.prepare_worker.run)
        self.prepare_worker.progress.connect(self._prepare_progress)
        self.prepare_worker.finished.connect(self._prepare_finished)
        self.prepare_worker.finished.connect(self.prepare_thread.quit)
        self.prepare_thread.finished.connect(self._prepare_finished_thread)
        self.prepare_thread.start()

    @pyqtSlot(str)
    def _prepare_progress(self, message: str) -> None:
        self.status.setText(message)
        self.log.write("prepare: " + message)

    @pyqtSlot(bool, str, dict)
    def _prepare_finished(self, ready: bool, message: str, manifest: dict) -> None:
        self.progress.hide()
        self.prepare_button.setEnabled(True)
        self.rebuild_button.setEnabled(True)
        self.browse_button.setEnabled(True)
        if ready:
            self.prepared_manifest = manifest
            self.image_ready = True
            if self._common_ready():
                self.status.setText(f"{self._region()} · Ready to launch.")
            else:
                issue = manifest.get('compatibility_error', 'Prepare the disc again.')
                self.status.setText(f"{self._region()} · Local game only. {issue}")
            self.game_status.setText("Ready to launch.")
            self.online_footer()
            self.launch_button.setEnabled(self.process is None)
            self.game_scroll.verticalScrollBar().setValue(0)
            self.disc_edit.setFocus(Qt.FocusReason.OtherFocusReason)
            self.model.save_settings(self.disc_edit.text().strip(), self._settings())
            self.log.write("prepare finished: " + manifest.get("prepared_path", ""))
        else:
            self.prepared_manifest = None
            self.image_ready = False
            self.launch_button.setEnabled(False)
            self.status.setText("Preparation failed: " + message)
            self.game_status.setText("Fix the image, then press Prepare image.")
            self.log.write("prepare failed: " + message)
            if self.prepare_notify:
                QMessageBox.critical(
                    self,
                    "Could not prepare the image",
                    message + f"\n\nFull log:\n{self.log.path}",
                )
        self._refresh_region()
        self.tabs.setTabEnabled(self.tabs.indexOf(self.save_tab), ready)
        self.slot_badge.setEnabled(ready)

    def _refresh_region(self):
        usa = self._region() == 'USA'
        available = self._common_ready()
        self.tabs.setTabEnabled(self.tabs.indexOf(self.online.page), available)
        self.skip_option.setEnabled(usa)
        self.font_option.setEnabled(usa)
        if self.station is not None:
            self.russian.setEnabled(self._region() != 'Japan' or bool(ntsc_resources()))
            self.russian.setToolTip({
                'Europe': 'Adds Русский to Language in the game menu.',
                'Japan': ('Choose 日本語 or Русский in the game menu.' if ntsc_resources()
                          else 'This installation has no Japanese language menu.'),
                'USA': 'Choose English or Русский in the game menu.' if ntsc_resources() else '',
            }.get(self._region(), ''))
        self._refresh_slots()

    @pyqtSlot()
    def _prepare_finished_thread(self) -> None:
        if self.prepare_thread:
            self.prepare_thread.deleteLater()
        self.prepare_thread = None
        self.prepare_worker = None

    # -- Bindings ----------------------------------------------------------

    def _refresh_binding_buttons(self) -> None:
        for device, buttons in self.binding_buttons.items():
            for key, button in buttons.items():
                button.setText(binding_label(self.model.binding_values[device].get(key, "")))

    def _switch_device(self, index: int) -> None:
        self.binding_stack.setCurrentIndex(0 if index == 0 else 1)

    def _edit_binding(self, device: str, key: str) -> None:
        label = next(text for text, name in CONTROLS if name == key)
        dialog = BindingDialog(
            device,
            label,
            self.model.binding_values[device].get(key, ""),
            self,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self.model.binding_values[device][key] = dialog.value or ""
        self.model.save_bindings(
            self.model.binding_values,
            self.deadzone_slider.value(),
            self.trigger_ramp_box.isChecked(),
        )
        self._refresh_binding_buttons()
        self.log.write(
            f"binding {device}/{key} = {dialog.value or '(unbound)'}"
        )

    def _clear_binding(self, device: str, key: str) -> None:
        self.model.binding_values[device][key] = ""
        self.model.save_bindings(
            self.model.binding_values,
            self.deadzone_slider.value(),
            self.trigger_ramp_box.isChecked(),
        )
        self._refresh_binding_buttons()
        self.log.write(f"binding {device}/{key} cleared")

    def _reset_bindings(self) -> None:
        self.model.binding_values = deepcopy(DEFAULT_BINDINGS)
        self.deadzone_slider.setValue(20)
        self.trigger_ramp_box.setChecked(True)
        self.model.save_bindings(self.model.binding_values, 20, True)
        self._refresh_binding_buttons()
        self.log.write("controller bindings reset to defaults")

    # -- Launch ------------------------------------------------------------

    def _launch(self) -> None:
        if self.online.sock:
            self.tabs.setCurrentWidget(self.online.page)
            return
        self.launch_game()

    def online_footer(self):
        in_tab = self.tabs.currentWidget() is self.online.page
        self.launch_button.setVisible(not in_tab)
        self.slot_badge.setVisible(not in_tab)
        self.launch_button.setText('Return to Room' if self.online.sock else '▶    Launch Game')
        if in_tab and not self.process:
            client = self.online.station_lan
            mode = 'Station Square Classic  •  LAN' if client and client.isChecked() else 'Online  •  Temporary save   /   Original textures'
            if self.online.mods_online and self.online.mods_online.isChecked():
                mode = 'Online  •  Active mods   /   Temporary save'
            self.footer_status.setText(mode)
        elif not self.process:
            self.footer_status.setText('Ready' if self.image_ready else 'Waiting for game image')

    def restart_online(self, players):
        # The old process is blocked at the disputed input boundary.
        old = self.process
        old.terminate()
        try:
            old.wait(timeout=2)
        except subprocess.TimeoutExpired:
            old.kill()
            old.wait(timeout=2)
        old.stdin.close()
        if self.temporary:
            shutil.rmtree(self.temporary, ignore_errors=True)
        self.process, self.temporary = self.model.launch(
            Path(self.disc_edit.text()).expanduser(), self._settings(), self.log, players, self.online.index,
            lan_key=self.online.lan_key)
        return self.process

    def launch_online(self,players,ping):
        self.launch_game(players,ping)
        if not self.online.match:
            self.online.send('end')

    def launch_game(self,players=0,ping=0,*,language_reload=False):
        if not self.image_ready or self.process is not None:
            return
        image = Path(self.disc_edit.text()).expanduser()
        try:
            station = None if players else self._selected_station()
            if players and self.online.lan_key:
                if self.online.lan_key.startswith('SS31-'):
                    station, _ = self.model.online_packs(self._settings())
                else:
                    station = self.model.station_client()
            problems = LauncherModel.preflight(image, station, runtime_only=bool(players),
                                               upscale=self._common_ready() and self._settings().get('upscale_enabled'))
        except (OSError, ValueError) as exc:
            problems = [str(exc)]
        if problems:
            self.log.write_block("preflight failed", problems)
            self.tabs.setCurrentWidget(self.logs_tab)
            QMessageBox.critical(
                self,
                "Cannot launch the game",
                "\n\n".join(problems) + f"\n\nFull log:\n{self.log.path}",
            )
            return
        self._save_settings()
        self.log.write("launch requested")
        self.launch_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.game_status.setText("Starting the game…")
        self.footer_status.setText("Starting the game…")
        try:
            self.process, self.temporary = self.model.launch(
                image, self._settings(), self.log, players, self.online.index,
                resume=bool(self.station and self.station_resume.isChecked()),
                lan_key=self.online.lan_key if players else "", language_reload=language_reload
            )
            if self.station and not players:
                self.station_resume.setChecked(False)
            if players:
                self.online.begin(self.process,players,ping)
        except Exception as exc:  # noqa: BLE001 - shown to the player
            self.log.write(f"launch failed: {exc}")
            self.launch_button.setEnabled(True)
            self.stop_button.setEnabled(False)
            self.game_status.setText("The game could not be started.")
            self.footer_status.setText("Launch failed.")
            self.tabs.setCurrentWidget(self.logs_tab)
            QMessageBox.critical(
                self,
                "Could not launch game",
                f"{exc}\n\nFull log:\n{self.log.path}",
            )
            return
        self._running(True)
        self.started_at = time.monotonic()
        self.game_status.setText("Game running…")
        self.footer_status.setText("Game running…")
        self.log.write(f"game process started (pid {self.process.pid})")
        self._poll_log()

    def _running(self, running):
        self.stop_button.setVisible(running)
        for i in range(self.tabs.count()):
            page = self.tabs.widget(i)
            if page is not self.logs_tab:
                page.setEnabled(not running)
        self._refresh_slots()

    def _poll_process(self) -> None:
        if self.process is None:
            return
        code = self.process.poll()
        if code is None:
            return
        elapsed = time.monotonic() - self.started_at
        self.log.write(f"game exited with code {code} after {elapsed:.1f} s")
        self.online.end(True)
        self.process = None
        self._running(False)
        self.stop_button.setEnabled(False)
        self.launch_button.setEnabled(self.image_ready)
        if self.temporary is not None:
            shutil.rmtree(self.temporary, ignore_errors=True)
            self.temporary = None
        self._poll_log()
        if self.stopping:
            self.stopping = False
            self.game_status.setText("Game stopped.")
            self.footer_status.setText("Game stopped.")
            return
        if code in (78, 79) and self.model.language_slot is not None:
            try:
                publish(self.model.language_slot, b'1\n' if code == 79 else b'0\n')
            except OSError as exc:
                QMessageBox.warning(self, 'Language', f'Could not save your language choice.\n{exc}')
                return
            self.launch_game(language_reload=True)
            return
        if code == 0:
            self.game_status.setText("Game exited normally.")
            self.footer_status.setText("Game exited normally.")
            return
        self.game_status.setText(f"Game exited with code {code}. See the Logs tab.")
        self.footer_status.setText(f"Game exited with code {code}.")
        self.tabs.setCurrentWidget(self.logs_tab)
        self._show_failure_dialog(code, elapsed)

    def _show_failure_dialog(self, code: int, elapsed: float) -> None:
        # A session log can contain earlier failures and successful Vulkan probes.
        tail = self._log_tail(24000).rpartition("--- game output ---")[2].strip()
        interesting = [
            line
            for line in tail.splitlines()
            if any(
                word in line.lower()
                for word in (
                    "error",
                    "cannot",
                    "failed",
                    "missing",
                    "disc:",
                    "window:",
                    "fatal",
                    "exception",
                    "not found",
                    "vulkan",
                )
            )
        ]
        details = "\n".join(interesting[-12:]) or "\n".join(tail.splitlines()[-12:])
        hint = ""
        if "doesn't implement the VK_KHR_surface extension" in tail:
            hint = (
                "\n\nUpdate your graphics driver. In a virtual machine, enable "
                "3D acceleration and install the VM guest tools."
            )
        elif code & 0xFFFFFFFF == 0xC0000005:
            hint = (
                "\n\nWindows reported an access violation (0xC0000005). "
                "Please include the full log and your enabled mods in a crash report."
            )
        QMessageBox.warning(
            self,
            "The game stopped",
            f"The game exited with code {code} after {elapsed:.1f} seconds.\n\n"
            f"{details}{hint}\n\nFull log:\n{self.log.path}",
        )

    def _stop_game(self) -> None:
        if self.process is None:
            return
        self.online.end(True)
        self.log.write("stopping the game")
        self.stopping = True
        self.process.terminate()
        try:
            self.process.wait(timeout=4)
        except subprocess.TimeoutExpired:
            self.process.kill()
        self.footer_status.setText("Stopping the game…")

    # -- Logs --------------------------------------------------------------

    def _write_startup_log(self) -> None:
        executable = LauncherModel.executable()
        cdirip = LauncherModel.cdirip()
        if executable is None:
            sdl = "NOT FOUND"
        elif os.name == "nt":
            sdl = executable.parent / "SDL3.dll"
        elif sys.platform == "darwin":
            bundled = executable.parent / "libSDL3.0.dylib"
            sdl = bundled if bundled.is_file() else Path("/opt/homebrew/opt/sdl3/lib/libSDL3.0.dylib")
        else:
            sdl = executable.parent / "libSDL3.so.0"
        lines = [
            f"{APP_NAME} {APP_VERSION}",
            f"platform: {sys.platform} {os.name}",
            f"launcher: {sys.executable}",
            f"app directory: {app_dir()}",
            f"settings: {settings_file()}",
            f"bindings: {self.model.bindings_path}",
            f"game: {executable or 'NOT FOUND'}",
            f"SDL3: {sdl}",
            f"config: {LauncherModel.config()}",
            f"cdirip: {cdirip or 'not bundled'}",
            f"disc: {self.disc_edit.text() or 'not selected'}",
            f"prepared: {(self.prepared_manifest or {}).get('prepared_path', 'not prepared')}",
        ]
        if sys.platform == "darwin":
            icd = app_dir() / "game" / "MoltenVK_icd.json"
            lines.append(f"vulkan ICD: {icd if icd.is_file() else 'system default'}")
        if os.name == "nt":
            ok, message = vulkan_probe()
            lines.append(("vulkan: OK — " if ok else "vulkan: FAILED — ") + message)
            if running_under_wine():
                lines.append(
                    "wine: yes — use 1x scale and interpolation off for best speed"
                )
        self.log.write_block("startup", lines)

    def _poll_log(self) -> None:
        try:
            size = self.log.path.stat().st_size
        except OSError:
            return
        if size < self.log_position:
            self.log_position = 0
            self.log_view.clear()
        if size <= self.log_position:
            return
        try:
            with self.log.path.open("rb") as stream:
                stream.seek(self.log_position)
                data = stream.read()
                self.log_position = stream.tell()
        except OSError:
            return
        text = data.decode("utf-8", errors="replace")
        cursor = self.log_view.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(text)
        self.log_view.setTextCursor(cursor)
        self.log_view.ensureCursorVisible()

    def _log_tail(self, limit: int) -> str:
        try:
            size = self.log.path.stat().st_size
            with self.log.path.open("rb") as stream:
                if size > limit:
                    stream.seek(size - limit)
                return stream.read().decode("utf-8", errors="replace")
        except OSError:
            return ""

    def _open_log_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(logs_dir())))

    def _copy_log(self) -> None:
        QApplication.clipboard().setText(self.log_view.toPlainText())

    def _run_diagnostics(self) -> None:
        image = Path(self.disc_edit.text()).expanduser()
        try:
            executable, config = LauncherModel.game_files(self._region())
        except ValueError as exc:
            executable, config = str(exc), None
        lines = [
            f"launcher version: {APP_VERSION}",
            f"platform: {sys.platform}",
            f"game executable: {executable}",
            f"config: {config}",
            f"cdirip: {LauncherModel.cdirip()}",
            f"disc: {image}",
        ]
        if image.is_file():
            valid, message = LauncherModel.validate_image(image)
            lines.append(f"disc check: {'OK' if valid else 'FAILED'} — {message}")
            prepared = LauncherModel.prepared_for(image)
            lines.append(
                "prepared: "
                + (str(prepared.get("prepared_path")) if prepared else "NO — press Prepare image")
            )
        else:
            lines.append("disc check: file not found")
        if sys.platform == "darwin":
            icd = app_dir() / "game" / "MoltenVK_icd.json"
            lines.append(f"vulkan ICD: {icd if icd.is_file() else 'system default'}")
        if os.name == "nt":
            ok, message = vulkan_probe()
            lines.append(("vulkan: OK — " if ok else "vulkan: FAILED — ") + message)
            if running_under_wine():
                lines.append("wine: yes — use 1x scale and interpolation off for best speed")
        station = self._selected_station()
        problems = LauncherModel.preflight(image, station) if image.is_file() else []
        lines.append("preflight: " + ("OK" if not problems else "; ".join(problems)))
        self.log.write_block("diagnostics", lines)
        self._poll_log()
        self.tabs.setCurrentWidget(self.logs_tab)

    # -- Window ------------------------------------------------------------

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API
        if self.prepare_thread is not None and self.prepare_thread.isRunning():
            QMessageBox.information(
                self,
                "Preparing the image",
                "Please wait for the image preparation to finish before closing.",
            )
            event.ignore()
            return
        if self.prepare_thread is not None:
            self.prepare_thread.wait(2000)
        if self.process is not None and self.process.poll() is None:
            answer = QMessageBox.question(
                self,
                "Game is running",
                "Stop the game and close the launcher?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self._stop_game()
        self._save_settings()
        if self.temporary is not None:
            shutil.rmtree(self.temporary, ignore_errors=True)
            self.temporary = None
        self.online.disconnect_room("")
        self.log.write("launcher closed")
        event.accept()


def main() -> int:
    QApplication.setApplicationName(APP_NAME)
    QApplication.setOrganizationName("ChippyOne")
    app = QApplication(sys.argv)
    for folder in (app_dir() / "launcher/icons", app_dir() / "icons"):
        icon = folder / "icon-512.png"
        if icon.is_file():
            app.setWindowIcon(QIcon(str(icon)))
            break
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI" if os.name == "nt" else app.font().family(), 10))
    window = LauncherWindow()
    if sys.platform.startswith("linux") and "--no-pad" not in sys.argv:
        if __package__:
            from .pad_navigation import install
        else:
            from pad_navigation import install
        install(window)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
