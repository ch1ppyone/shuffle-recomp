"""Install the launcher's pinned data packs from local ZIPs or a GitHub release."""
import hashlib
import json
import os
import re
import stat
import tempfile
import zipfile
from concurrent.futures import CancelledError
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

RELEASES = 'https://github.com/ch1ppyone/shuffle-recomp/releases/download/'
KEYS = ('Station-Square', 'City-Escape', 'Characters', 'Russian', 'VS-Modes', 'AI-Upscale', 'HD')
MOVIES = tuple(f'MV{i:03}.mp4' for i in range(6))


def upscale_folder(folder):
    if not folder:
        raise ValueError('Choose the AI-Upscale folder in Mods.')
    root = Path(folder).expanduser().resolve()
    for name in MOVIES:
        path = root / name
        if not path.is_file() or path.is_symlink() or not path.stat().st_size:
            raise ValueError(f'AI-Upscale is incomplete. Check {path}')
    return root


def _parts(assets, key):
    if key not in KEYS:
        raise ValueError(f'Unknown pack: {key}')
    path = Path(assets) / ('hd.json' if key == 'HD' else 'packs.json')
    try:
        index = json.loads(path.read_text(encoding='utf-8'))
        parts = index if key == 'HD' else [index[key]]
        if (not isinstance(parts, list) or not parts or
                len({p['name'] for p in parts}) != len(parts) or
                any(not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*\.zip', p['name'])
                    or not re.fullmatch(r'[a-f0-9]{64}', p['sha256'])
                    or any(type(p[k]) is not int or p[k] <= 0 for k in ('bytes', 'count'))
                    for p in parts)):
            raise ValueError
        return parts
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise ValueError(f'Missing or invalid {key} release details in {path.name}. '
                         'Use the launcher supplied with this release.') from exc


def _sources(parts, files):
    if files is None:
        return [None] * len(parts)
    paths = [Path(p) for p in files]
    if not paths or len(paths) > len(parts):
        raise ValueError('Select the ZIP files for this pack.')
    if len(parts) == 1:
        return paths
    selected = {p.name: p for p in paths}
    if not selected.keys() <= {p['name'] for p in parts}:
        raise ValueError('Select both original HD ZIPs with their release filenames.')
    paths = [selected.get(p['name'], paths[0].with_name(p['name'])) for p in parts]
    for path in paths:
        if not path.is_file():
            raise ValueError(f'Missing {path.name}. Select both HD ZIPs.')
    return paths


def _receipt(version, hashes):
    return version.encode() + hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).digest()


def _intact(dest, version, count, check):
    marker = dest / '.complete'
    if dest.is_symlink() or marker.is_symlink() or not marker.is_file() or marker.stat().st_size != len(version) + 32:
        return False
    receipt = marker.read_bytes()
    if not receipt.startswith(version.encode()):
        return False
    hashes = {}
    for path in dest.rglob('*'):
        check()
        if path.is_symlink():
            return False
        if path == marker or path.is_dir():
            continue
        if not path.is_file() or len(hashes) >= count:
            return False
        digest = hashlib.sha256()
        with path.open('rb') as src:
            while block := src.read(1024 * 1024):
                check()
                digest.update(block)
        hashes[path.relative_to(dest).as_posix()] = digest.hexdigest()
    return len(hashes) == count and receipt == _receipt(version, hashes)


def _location(target, version, count, check):
    # A previous installation or a user-selected folder must stay intact.
    dest = target
    suffix = 0
    while os.path.lexists(dest):
        if _intact(dest, version, count, check):
            return dest, True
        label = version[:16] + (f'-{suffix}' if suffix else '')
        dest = target.parent / 'versions' / label / target.name
        if dest.parent.is_symlink() or dest.parent.parent.is_symlink():
            raise ValueError('Choose a local installation folder without linked version directories.')
        suffix += 1
    return dest, False


def _member(item, key):
    # Check the literal ZIP path before Path can normalize it for the host OS.
    name = item.orig_filename
    parts = name.removesuffix('/').split('/')
    kind = stat.S_IFMT(item.external_attr >> 16)
    if (kind not in (0, stat.S_IFDIR if item.is_dir() else stat.S_IFREG)
            or any(not p or p.endswith((' ', '.')) or re.search(r'[\\:\x00-\x1f<>|?*"]', p)
                   or re.fullmatch(r'(?i)(?:aux|con|prn|nul|com[1-9]|lpt[1-9])(?:\..*)?', p)
                   for p in parts)):
        raise ValueError(f'Invalid ZIP entry: {name!r}')
    if key == 'HD':
        if not re.fullmatch(r'[A-Za-z0-9_]+\.png', name):
            raise ValueError(f'Invalid HD texture: {name!r}')
    else:
        if parts.pop(0) != key or (not parts and not item.is_dir()):
            raise ValueError(f'The ZIP must contain a single {key} folder.')
        if key == 'AI-Upscale':
            if parts and '/'.join(parts) not in MOVIES:
                raise ValueError(f'Unexpected AI-Upscale file: {name!r}')
        elif key == 'Russian' and re.fullmatch(r'Files/MISCDATA/(LP[0-7]\.LPC|ENDCTRL\.CSV)', '/'.join(parts)):
            return Path(*parts)
        elif not item.is_dir() and Path(parts[-1]).suffix.lower() not in {
                '.png', '.mdl', '.mesh', '.z', '.pcm', '.txt', '.bin', '.md',
                '.wav', '.pvm', '.ru', '.json'}:
            raise ValueError(f'Unexpected data file: {name!r}')
    return Path(*parts)


def install(assets, target, key, files=None, progress=lambda value: None, cancelled=lambda: False):
    """Return the installed folder. Pass ZIP paths for local import, None for GitHub."""
    parts = _parts(assets, key)
    version = hashlib.sha256(json.dumps([key, parts], sort_keys=True).encode()).hexdigest()
    count = sum(p['count'] for p in parts)
    def check():
        if cancelled():
            raise CancelledError

    dest, ready = _location(Path(target), version, count, check)
    if ready and files is None:
        progress(100)
        return dest

    total = sum(p['bytes'] for p in parts)
    received = written = 0
    release = 'hd-4x-v1' if key == 'HD' else 'v3.0.0'
    sources = _sources(parts, files)
    check()
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        # Keep a private copy even for imports. Extract exactly the bytes verified here.
        for part, local in zip(parts, sources):
            check()
            name = part['name']
            try:
                source = local.open('rb') if local else urlopen(RELEASES + release + '/' + name, timeout=15)
            except HTTPError as exc:
                exc.close()
                if exc.code == 404:
                    raise ValueError(f'{name} is not available on GitHub yet. Import the ZIP locally '
                                     'or try again after the release is published.') from exc
                raise
            digest = hashlib.sha256()
            size = 0
            with source, (Path(tmp) / name).open('xb') as copy:
                # HTTPResponse.read() may wait for a full MiB on a slow connection.
                read = source.read if local else getattr(source, 'read1', source.read)
                while data := read(1024 * 1024):
                    check()
                    size += len(data)
                    if size > part['bytes']:
                        raise ValueError(f'Unexpected size for {name}.')
                    copy.write(data)
                    digest.update(data)
                    progress((received + size) * 70 // total)
            if size != part['bytes'] or digest.hexdigest() != part['sha256']:
                raise ValueError(f'Verification failed for {name}. Select the exact release ZIP.')
            received += size
        check()
        if not ready:
            stage = Path(tmp) / 'data'
            stage.mkdir()
            hashes = {}
            for part in parts:
                path_to_zip = Path(tmp) / part['name']
                with zipfile.ZipFile(path_to_zip) as archive:
                    if sum(not item.is_dir() for item in archive.infolist()) != part['count']:
                        raise ValueError(f'Incorrect file count in {part["name"]}.')
                    for item in archive.infolist():
                        check()
                        path = stage / _member(item, key)
                        if item.is_dir():
                            continue
                        path.parent.mkdir(parents=True, exist_ok=True)
                        digest = hashlib.sha256()
                        with archive.open(item) as src, path.open('xb') as dst:
                            while block := src.read(1024 * 1024):
                                check()
                                dst.write(block)
                                digest.update(block)
                        hashes[path.relative_to(stage).as_posix()] = digest.hexdigest()
                        written += 1
                        progress(70 + 29 * written // count)
                path_to_zip.unlink()
            if key == 'AI-Upscale':
                upscale_folder(stage)
            (stage / '.complete').write_bytes(_receipt(version, hashes))
            check()
            stage.rename(dest)
    progress(100)
    return dest


def run_progress(parent, key, title, task, done):
    from PyQt6.QtCore import QThread, pyqtSignal, Qt
    from PyQt6.QtWidgets import QDialog, QLabel, QMessageBox, QProgressBar, QPushButton, QVBoxLayout

    class Worker(QThread):
        progress = pyqtSignal(int)
        error = ''
        result = None

        def run(self):
            last = -1

            def update(percent):
                nonlocal last
                if percent != last:
                    self.progress.emit(percent)
                    last = percent

            try:
                self.result = task(update, self.isInterruptionRequested)
            except CancelledError:
                pass
            except Exception as exc:
                if not self.isInterruptionRequested():
                    self.error = str(exc)

    class Progress(QDialog):
        # Keep the owner alive until the worker has closed its files and discarded staging.
        def reject(self):
            worker.requestInterruption()
            label.setText('Cancelling…')
            cancel.setEnabled(False)

    dialog = Progress(parent)
    dialog.setWindowTitle(key)
    dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
    box = QVBoxLayout(dialog)
    label = QLabel(title)
    bar = QProgressBar()
    cancel = QPushButton('Cancel')
    cancel.clicked.connect(dialog.reject)
    box.addWidget(label)
    box.addWidget(bar)
    box.addWidget(cancel)
    worker = Worker(dialog)
    worker.progress.connect(bar.setValue)

    def finish():
        dialog.accept()
        dialog.deleteLater()
        if worker.error:
            QMessageBox.warning(parent, key, worker.error)
        elif worker.result is not None:
            done(worker.result)

    worker.finished.connect(finish)
    dialog.show()
    worker.start()


def controls(parent, layout, assets, target, field, enabled, key):
    from PyQt6.QtWidgets import QFileDialog, QHBoxLayout, QMessageBox, QPushButton

    def installed(folder):
        field.setText(str(folder))
        enabled.setChecked(True)
        try:
            parent._save_settings()
        except OSError as exc:
            QMessageBox.warning(parent, key, f'Installed, but settings could not be saved. {exc}')

    def start(local):
        files = None
        if local:
            if key == 'HD':
                files, _ = QFileDialog.getOpenFileNames(parent, 'Select both HD archives', '', 'ZIP (*.zip)')
            else:
                path, _ = QFileDialog.getOpenFileName(parent, f'Select {key} archive', '', 'ZIP (*.zip)')
                files = [path] if path else []
            if not files:
                return

        def task(progress, cancelled):
            return install(assets, target, key, files, progress, cancelled)

        run_progress(parent, key, f'Installing {key}…', task, installed)

    row = QHBoxLayout()
    for title, local in [('Import ZIPs' if key == 'HD' else 'Import ZIP', True), ('Download from GitHub', False)]:
        button = QPushButton(title)
        button.clicked.connect(lambda _, local=local: start(local))
        row.addWidget(button)
    layout.addLayout(row)
