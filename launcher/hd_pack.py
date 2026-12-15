"""Install immutable HD releases from GitHub or local archives."""
import hashlib
import json
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from urllib.request import urlopen

BASE = 'https://github.com/ch1ppyone/shuffle-recomp/releases/download/hd-4x-v1/'


def install(manifest, target, files, progress):
    if (target / '.complete').is_file():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    total = sum(p['bytes'] for p in manifest)
    done = 0
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp) / 'textures'
        stage.mkdir()
        archive = Path(tmp) / 'download.zip'
        for part in manifest:
            name = part['name']
            digest = hashlib.sha256()
            size = 0
            source = files[name].open('rb') if files else urlopen(BASE + name, timeout=60)
            with source, archive.open('wb') as out:
                while data := source.read(1024 * 1024):
                    size += len(data)
                    if size > part['bytes']:
                        raise ValueError('Unexpected archive size')
                    digest.update(data)
                    out.write(data)
                    progress((done + size) * 100 // total)
            if size != part['bytes'] or digest.hexdigest() != part['sha256']:
                raise ValueError('Verification failed for ' + name)
            with zipfile.ZipFile(archive) as z:
                if len(z.infolist()) != part['count']:
                    raise ValueError('Incorrect texture count')
                for item in z.infolist():
                    if not re.fullmatch(r'[A-Za-z0-9_]+[.]png', item.filename):
                        raise ValueError('Invalid texture name')
                    with z.open(item) as src, (stage / item.filename).open('xb') as dst:
                        shutil.copyfileobj(src, dst)
            archive.unlink()
            done += size
        (stage / '.complete').touch()
        stage.rename(target)


def controls(parent, layout, assets, target, field, enabled):
    from PyQt6.QtCore import QThread, pyqtSignal, Qt
    from PyQt6.QtWidgets import QFileDialog, QMessageBox, QPushButton, QProgressDialog, QHBoxLayout
    manifest = json.loads((assets / 'hd.json').read_text())
    class Worker(QThread):
        progress = pyqtSignal(int)
        error = ''
        def run(self):
            try:
                install(manifest, target, self.files, self.progress.emit)
            except Exception as exc:
                self.error = str(exc)

    def start(local):
        files = {}
        if local and not (target / '.complete').exists():
            paths, _ = QFileDialog.getOpenFileNames(parent, 'Select both HD archives', '', 'ZIP (*.zip)')
            if not paths:
                return
            files = {Path(p).name: Path(p) for p in paths}
            for part in manifest:
                name = part['name']
                if name not in files:
                    files[name] = Path(paths[0]).with_name(name)
                if not files[name].is_file():
                    QMessageBox.warning(parent, 'HD textures', 'Missing ' + name)
                    return
        dialog = QProgressDialog('Installing HD textures…', '', 0, 101, parent)
        dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
        dialog.setCancelButton(None)
        dialog.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
        dialog.show()
        worker = Worker(parent)
        worker.files = files
        worker.progress.connect(dialog.setValue)
        def finish():
            dialog.close()
            if worker.error:
                QMessageBox.warning(parent, 'HD textures', worker.error)
            else:
                field.setText(str(target))
                enabled.setChecked(True)
                QMessageBox.information(parent, 'HD textures', 'HD 4× is ready for offline play.')
            worker.deleteLater()
        worker.finished.connect(finish)
        worker.start()
    row = QHBoxLayout()
    for label, local in [('Download from GitHub · 2.58 GB', False), ('Import ZIPs', True)]:
        button = QPushButton(label)
        button.clicked.connect(lambda _, local=local: start(local))
        row.addWidget(button)
    layout.addLayout(row)
