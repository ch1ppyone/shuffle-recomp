"""Online tab, with optional embedded lobby for a trusted LAN."""
from concurrent.futures import ThreadPoolExecutor
import ipaddress
import json
import mmap
import os
import re
import sys
import sqlite3
import time
from pathlib import Path
from PyQt6.QtCore import QObject, QSettings, QTimer, Qt, QUrl
from PyQt6.QtNetwork import QNetworkInterface, QAbstractSocket
from PyQt6.QtWebSockets import QWebSocket
from PyQt6.QtWidgets import (QApplication,QComboBox,QCheckBox,QGridLayout,QHBoxLayout,
                             QLabel,QLineEdit,QPushButton)
if __package__:
    from .station import GAME_PACKS
    from .relay import CHECK_INTERVAL, GAME_VERSION, PROTOCOL, RETURN_WINDOW, Relay, send
    from .match import Match
    from .hand import HandWindow
    from .online_hud import OnlineHud
    from .online_save import Saves
else:
    from station import GAME_PACKS
    from relay import CHECK_INTERVAL, GAME_VERSION, PROTOCOL, RETURN_WINDOW, Relay, send
    from match import Match
    from hand import HandWindow
    from online_hud import OnlineHud
    from online_save import Saves

LOCAL = 'ws://127.0.0.1:27888'
_checks = ThreadPoolExecutor(2, thread_name_prefix='online-mods')


def verify_mods(model, settings):
    """Worker task. The model and the settings snapshot contain no widgets."""
    station, russian = model.online_packs(settings)
    if game_version(station.binary) != GAME_VERSION:
        raise ValueError('Incompatible game executable. Install an online build first.')
    return station.online_key(russian)


def shared_server():
    assets = Path(__file__).parent / 'assets'
    if getattr(sys,'frozen',False):
        root = Path(sys.executable).resolve().parent
        if root.name=='MacOS' and root.parent.name=='Contents':
            root = root.parent / 'Resources'
        assets = root / 'launcher' / 'assets'
    try:
        value = (assets/'temporary-server.txt').read_text().strip()
    except OSError:
        return ''
    return value if re.fullmatch(r'wss://[a-z0-9-]+\.trycloudflare\.com',value) else ''


def game_version(path):
    # This tag is shared across platform builds with compatible simulation code.
    if path:
        try:
            with path.open('rb') as binary, mmap.mmap(binary.fileno(),0,access=mmap.ACCESS_READ) as data:
                tag = re.search(rb'SSPAD (USA-[0-9.]+) %u %llu %llu',data)
                if tag:
                    return tag[1].decode()
        except (OSError,ValueError):
            pass
    return None


class Online(QObject):
    def __init__(self, window, save_root):
        super().__init__(window)
        self.window = window
        self.save_root = save_root
        self.roster = self.selection = self.restore = None
        self.catalog = {}
        self.save_warning = ''
        self.rematch = False
        self.sock = self.relay = self.match = None
        self.ticket = ''
        self.result = ''
        self.retry_until = 0
        self.retry = QTimer(self)
        self.retry.setSingleShot(True)
        self.retry.timeout.connect(self.reconnect)
        self.pending = None
        self.poll = QTimer(self)
        self.poll.timeout.connect(self.finish_check)
        self.overlay = QLabel(window, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                              Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput |
                              Qt.WindowType.WindowDoesNotAcceptFocus)
        self.overlay.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.overlay.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.overlay.setTextFormat(Qt.TextFormat.PlainText)
        self.overlay.setStyleSheet('background:#101d39;color:#edf6ff;border-left:3px solid #54d9fb;'
                                   'padding:9px 14px;font: bold 13px "Arial";')
        self.overlay.setWindowOpacity(.91)
        self.code = ''
        self.index = -1
        self.host = -1
        self.hand = HandWindow(window)
        self.hud = OnlineHud(self)
        self.rows = []
        self.consent = False
        if os.environ.get("RECOMPLAUNCHER_DATA"):
            self.settings = QSettings(str(save_root.parent / 'Online.ini'), QSettings.Format.IniFormat)
        else:
            self.settings = QSettings('ChippyOne','SonicShuffleOnline')
        self.page,_,layout = window._scroll_page()
        self.entry,box = window._card('ONLINE   /   VERSUS')
        layout.addWidget(self.entry)
        grid = QGridLayout()
        grid.setSpacing(10)
        box.addLayout(grid)
        self.nick = QLineEdit(self.settings.value('nick',''))
        self.nick.setPlaceholderText('Your nickname')
        self.nick.setMaxLength(16)
        self.shared = shared_server()
        saved = self.settings.value('server',LOCAL)
        self.server = QLineEdit(self.shared or saved)
        self.advanced = QCheckBox('Custom server or LAN')
        self.advanced.setChecked(not self.shared)
        self.advanced.toggled.connect(self.server_options)
        self.server.setPlaceholderText(LOCAL)
        self.lan = QCheckBox('Host on my local network')
        grid.addWidget(QLabel('Nickname'),0,0)
        grid.addWidget(self.nick,0,1)
        self.server_label = QLabel('Server')
        grid.addWidget(self.server_label,1,0)
        grid.addWidget(self.server,1,1)
        grid.addWidget(self.lan,2,1)
        if self.shared:
            box.addWidget(self.advanced)
        self.server_options(not self.shared)
        self.separate_hand = QCheckBox('Show my cards in a separate window')
        self.separate_hand.setToolTip('By default, press F6 to hide or show your cards in the game.')
        self.separate_hand.setChecked(self.settings.value('separateHand',False,type=bool))
        self.separate_hand.clicked.connect(lambda on: self.settings.setValue('separateHand',on))
        box.addWidget(self.separate_hand)
        self.lan_key = ''
        self.station_lan = None
        self.mods_online = None
        if window.model.mods_client():
            self.mods_online = QCheckBox('Play online with active mods')
            self.mods_online.setToolTip('Enable the same packs in Mods on each device, including Russian. '
                                        'External HD textures can differ. Online saves are separate.')
            self.mods_online.toggled.connect(window.online_footer)
            box.addWidget(self.mods_online)
        if window.model.station_client():
            self.station_lan = QCheckBox('Station Square Classic · LAN test')
            self.station_lan.setToolTip('Each player needs the same build and game assets. Uses a fresh local profile.')
            self.station_lan.toggled.connect(self.station_options)
            box.addWidget(self.station_lan)
            if self.mods_online:
                self.mods_online.toggled.connect(self.station_lan.setDisabled)
                self.station_lan.toggled.connect(self.mods_online.setDisabled)
        self.create = QPushButton('Create Room')
        self.create.setObjectName('onlineAction')
        self.create.clicked.connect(lambda: self.connect_room(True))
        box.addWidget(self.create)
        self.join_card,box = window._card('JOIN A ROOM')
        layout.addWidget(self.join_card)
        row = QHBoxLayout()
        self.key = QLineEdit()
        self.key.setMaxLength(101)
        self.key.setPlaceholderText('6-character code')
        self.join = QPushButton('Join Room')
        self.join.clicked.connect(lambda: self.connect_room(False))
        self.key.returnPressed.connect(self.join.click)
        row.addWidget(self.key,1)
        row.addWidget(self.join)
        box.addLayout(row)
        self.room,box = window._card('VERSUS   /   PRIVATE ROOM')
        layout.addWidget(self.room)
        row = QHBoxLayout()
        self.title = QLabel()
        self.title.setObjectName('roomCode')
        row.addWidget(self.title,1)
        self.copy = QPushButton('Copy Code')
        self.copy.clicked.connect(lambda: QApplication.clipboard().setText(self.code))
        row.addWidget(self.copy)
        self.invite = QPushButton('Copy Invite')
        self.invite.clicked.connect(self.copy_invite)
        row.addWidget(self.invite)
        box.addLayout(row)
        self.address = QLabel()
        self.address.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.address.setWordWrap(True)
        self.address.setTextFormat(Qt.TextFormat.PlainText)
        self.address.setObjectName('note')
        box.addWidget(self.address)
        grid = QGridLayout()
        grid.setColumnStretch(1,1)
        grid.setVerticalSpacing(12)
        grid.setHorizontalSpacing(18)
        box.addLayout(grid)
        self.cells = []
        for i in range(5):
            cells = []
            for j,text in enumerate(['SEAT','PLAYER','PING','STATUS']):
                label = QLabel(text)
                label.setTextFormat(Qt.TextFormat.PlainText)
                if i == 0:
                    label.setObjectName('section')
                grid.addWidget(label,i,j)
                cells.append(label)
            if i:
                self.cells.append(cells)
        row = QHBoxLayout()
        self.mode = QComboBox()
        self.mode.setAccessibleName('Match or saved game')
        self.mode.activated.connect(lambda i: self.send('select',self.mode.itemData(i)))
        box.addWidget(self.mode)
        self.save_note = QLabel()
        self.save_note.setObjectName('note')
        self.save_note.setWordWrap(True)
        box.addWidget(self.save_note)
        self.leave = QPushButton('Leave Room')
        self.leave.clicked.connect(lambda: self.disconnect_room('Left the room.'))
        self.ready = QPushButton('Ready')
        self.ready.clicked.connect(self.toggle)
        self.start = QPushButton('Start Match')
        self.start.setObjectName('onlineAction')
        self.start.clicked.connect(lambda: self.toggle() if self.voting else self.send('start'))
        for button in (self.leave,self.ready,self.start):
            row.addWidget(button)
        box.addLayout(row)
        self.status = QLabel()
        self.status.setObjectName('note')
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        layout.addStretch()
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(lambda: self.lost('Server timed out.'))
        self.reset_view('2–4 players  •  Shared server  •  Enter a nickname to host or join by code.'
                        if self.shared else '2–4 players  •  Use the same server or paste a room invite.')

    def server_options(self,custom):
        for widget in (self.server_label,self.server,self.lan):
            widget.setVisible(custom)
        if custom and self.server.text()==self.shared:
            self.server.setText(LOCAL)
        if not custom:
            self.lan.setChecked(False)
            self.server.setText(self.shared)

    def station_options(self, checked):
        if checked:
            self.previous_custom = self.advanced.isChecked()
            self.previous_status = self.status.text()
            self.advanced.setChecked(True)
            self.status.setText('Station Square Classic  •  Use the same LAN build and local server.')
        else:
            self.advanced.setChecked(self.previous_custom)
            self.status.setText(self.previous_status)
        self.advanced.setEnabled(not checked)
        self.window.online_footer()

    def copy_invite(self):
        slug = self.endpoint.removeprefix('wss://').removesuffix('.trycloudflare.com')
        QApplication.clipboard().setText(self.code+'@'+slug)

    def reset_view(self, message):
        self.room.hide()
        self.entry.show()
        self.join_card.show()
        self.entry.setEnabled(True)
        self.join_card.setEnabled(True)
        self.status.setText(message)

    def send(self,*msg):
        if self.sock:
            send(self.sock,*msg)

    def mod_settings(self):
        state = self.window._settings()
        names = [name for _, name, _, _ in GAME_PACKS] + ['russian']
        return {key: state.get(key) for name in names for key in (name + '_enabled', name + '_folder')}

    def check_mods(self, create):
        if self.pending is not None:
            return
        settings = self.mod_settings()
        self.entry.setEnabled(False)
        self.join_card.setEnabled(False)
        self.status.setText('Checking active mods…')
        self.pending = (_checks.submit(verify_mods, self.window.model, settings), settings, create)
        self.poll.start(35)

    def finish_check(self):
        if not self.pending or not self.pending[0].done():
            return
        task, settings, create = self.pending
        self.pending = None
        self.poll.stop()
        self.entry.setEnabled(True)
        self.join_card.setEnabled(True)
        try:
            key = task.result()
            if settings != self.mod_settings() or not self.mods_online.isChecked():
                raise ValueError('Your active mods changed. Check Mods and try again.')
            if create is None:
                if key != self.lan_key:
                    raise ValueError('Your online client or active mods changed. Rejoin the room.')
                self.reconnect(verified=True)
            else:
                self.connect_room(create, key)
        except (OSError, ValueError) as exc:
            if create is None:
                self.disconnect_room(str(exc))
            else:
                self.status.setText(str(exc))

    def connect_room(self, create, checked_key=''):
        if self.sock or self.match or self.pending:
            return
        self.lan_key = ''
        station = None
        modded = self.mods_online and self.mods_online.isChecked()
        if not modded and self.station_lan and self.station_lan.isChecked():
            station = self.window.model.station_client()
            if station is None:
                self.status.setText('Station Square LAN is no longer installed.')
                return
        build = GAME_VERSION if modded else game_version(station.binary if station else self.window.model.executable())
        if build != GAME_VERSION:
            self.status.setText('Incompatible game executable. Install an online build first.')
            return
        nickname = self.nick.text().strip()
        code = self.key.text().strip().upper()
        address = self.server.text().strip() or LOCAL
        if self.shared and not self.advanced.isChecked():
            address = shared_server() or self.shared
        if not create and '@' in code:
            code,slug = code.split('@',1)
            if not re.fullmatch('[A-Z0-9-]{1,63}',slug):
                self.status.setText('Invalid invite.')
                return
            address = 'wss://'+slug.lower()+'.trycloudflare.com'
        url = QUrl(address)
        if not nickname or not nickname.isprintable():
            self.status.setText('Enter a nickname first.')
            return
        if not create and len(code)!=6:
            self.status.setText('Enter the six-character room code.')
            return
        if not url.isValid() or url.scheme() not in ('ws','wss') or not url.host() or url.userInfo():
            self.status.setText('Use a server address starting with ws:// or wss://.')
            return
        local = url.host() in ('127.0.0.1','localhost') and url.scheme()=='ws'
        if create and self.lan.isChecked() and not local:
            self.status.setText('For local hosting, use '+LOCAL)
            return
        if modded:
            if not checked_key:
                self.check_mods(create)
                return
            self.lan_key = checked_key
        elif station:
            try:
                host = ipaddress.ip_address('127.0.0.1' if url.host() == 'localhost' else url.host())
                if (url.scheme() != 'ws' or not host.is_private or host.is_unspecified
                        or host.is_link_local or host.is_multicast):
                    raise ValueError
            except ValueError:
                self.status.setText('Station Square tests require a local relay on a private IP address.')
                return
            try:
                self.lan_key = station.lan_key()
            except (OSError, ValueError) as exc:
                self.status.setText(str(exc))
                return
        if self.lan_key:
            build += '-' + self.lan_key
        self.endpoint = url.toString()
        public = bool(re.fullmatch(r'wss://[a-z0-9-]+\.trycloudflare\.com',self.endpoint))
        self.invite.setVisible(public)
        self.address.setText('Shared server  •  Temporary session' if public else self.endpoint)
        if create and local:
            lan = self.lan.isChecked()
            try:
                self.relay = Relay('0.0.0.0' if lan else '127.0.0.1',url.port(80),self)
            except OSError:
                if lan:
                    self.status.setText('Port in use. Choose another local port.')
                    return
            if lan:
                ips = [ip.toString() for ip in QNetworkInterface.allAddresses()
                       if ip.protocol()==QAbstractSocket.NetworkLayerProtocol.IPv4Protocol
                       and not ip.isLoopback()]
                self.address.setText('LAN  •  '+'   '.join(f'ws://{ip}:{url.port(80)}' for ip in ips)
                                     if ips else 'No LAN address. Local connections only.')
        self.settings.setValue('nick',nickname)
        if not public:
            self.settings.setValue('server',url.toString())
        self.entry.setEnabled(False)
        self.join_card.setEnabled(False)
        self.status.setText('Connecting…')
        self.open_socket(url, ('create' if create else 'join',PROTOCOL,nickname,code,build))

    def open_socket(self, url, request):
        sock = self.sock = QWebSocket(parent=self)
        sock.setMaxAllowedIncomingMessageSize(4096)
        sock.setMaxAllowedIncomingFrameSize(4096)
        sock.connected.connect(lambda: send(sock,*request) if sock is self.sock else None)
        sock.textMessageReceived.connect(lambda data: self.receive(data) if sock is self.sock else None)
        sock.disconnected.connect(lambda: self.lost('Connection closed.') if sock is self.sock else None)
        sock.errorOccurred.connect(lambda _: self.lost(sock.errorString()) if sock is self.sock else None)
        self.timeout.start(4000 if self.retry_until else 10000)
        sock.open(url)

    def _close_socket(self, *, abort=False):
        sock, self.sock = self.sock, None
        if sock:
            # Qt can deliver disconnected during teardown, after Python releases the room.
            sock.blockSignals(True)
            if abort:
                sock.abort()
            else:
                sock.close()
            sock.deleteLater()

    def lost(self, message):
        if not self.match or not self.match.running or not self.ticket:
            self.disconnect_room(message)
            return
        self.timeout.stop()
        self.match.offline = True
        self.hand.hide()
        self._close_socket(abort=True)
        if not self.retry_until:
            self.retry_until = time.monotonic() + RETURN_WINDOW
        late = self.retry_until - time.monotonic() < RETURN_WINDOW - 30
        self.show_overlay('CPU playing · Reconnecting…' if late else 'Reconnecting…')
        self.retry.start(3000 if late else 750)

    def reconnect(self, verified=False):
        if not self.match or time.monotonic() >= self.retry_until:
            self.disconnect_room('Reconnect timed out.')
            return
        request = ('resume', PROTOCOL, self.code, self.ticket, self.match.received)
        if self.lan_key:
            try:
                if self.lan_key.startswith('SS31-'):
                    if not verified:
                        self.check_mods(None)
                        return
                else:
                    self.window.model.checked_station_client(self.lan_key)
            except (OSError, ValueError) as exc:
                self.disconnect_room(str(exc))
                return
            request += (GAME_VERSION + '-' + self.lan_key,)
        self.open_socket(QUrl(self.endpoint), request)

    def resumed(self, seq, check, repairing, acknowledged):
        m = self.match
        if (not m or not m.offline or type(seq) is not int or not m.received <= seq <= m.seq
                or type(check) is not int or type(repairing) is not bool or type(acknowledged) is not bool):
            raise ValueError
        self.retry_until = 0
        self.timeout.start(10000)
        m.offline = False
        self.refresh_hand()
        m.catch_target = None
        m.rebase()
        for f in range(seq, m.seq):
            self.send('pad', f, m.outgoing[f])
        if m.digest is not None:
            if check == m.frame + CHECK_INTERVAL:
                m.verified(m.frame)
            elif check != m.frame:
                raise ValueError
            elif repairing and not m.repaired:
                self.recover(check)
            elif not acknowledged:
                m.report()

    def recover(self, frame):
        if self.match.frame != frame:
            raise ValueError
        self.hand.display('')
        self.match.replay()
        self.show_overlay('Recovering match…')
        try:
            self.match.attach(self.window.restart_online(self.match.count))
            self.show_overlay('Recovering match…')
        except Exception as exc:
            self.window.log.write(f'Recovery failed: {exc}')
            self.failure('Could not restart the game for recovery.')

    def show_overlay(self, title):
        lines = [title]
        for i, (ping, state) in enumerate(self.presence):
            if self.match.offline and i == self.index:
                state = 'away'
            label = {'sync':'Catching up', 'cpu':'CPU · Normal', 'away':'Reconnecting', 'online': '…' if ping is None else f'{ping} ms'}[state]
            if state=='online' and self.waiting_ports & (1 << i):
                label = 'Next turn'
            role = '  ·  Host' if i==self.host else ''
            lines.append(f'P{i+1}   {self.rows[i][0]}{role}   ·   {label}')
        self.overlay.setText('\n'.join(lines))
        # When input is paused the native window cannot present a new frame.
        published = self.hud.update(self.window.temporary,self.rows,self.presence,
                                    self.waiting_ports,self.index,self.match.offline)
        if published and title == 'ONLINE   /   VERSUS' and not self.match.paused and not self.match.offline:
            self.overlay.hide()
            return
        self.overlay.adjustSize()
        area = self.window.screen().availableGeometry()
        self.overlay.move(area.right()-self.overlay.width()-16,area.top()+16)
        self.overlay.show()

    def update_presence(self, rows, host):
        m = self.match
        if not isinstance(rows,list) or len(rows) != m.count:
            raise ValueError
        for ping,state in rows:
            if (state not in ('online','away','cpu','sync') or
                    (ping is not None and (type(ping) is not int or not 0 <= ping <= 60000))):
                raise ValueError
        self.timeout.start(10000)
        if type(host)!=int or not -1<=host<len(rows):
            raise ValueError
        self.host = host
        self.presence = rows
        paused = any(state=='away' for _,state in rows)
        if paused != m.paused:
            m.paused = paused
            m.rebase()
        progress = int(100*(m.frame if m.replay_cursor is None else m.replay_cursor)/m.frame) if m.restoring else 0
        self.show_overlay(f'Restoring autosave… {progress}%' if m.restoring else 'Waiting for player…' if paused else
                          'Recovering match…' if m.repaired else 'ONLINE   /   VERSUS')

    def disconnect_room(self,message):
        if self.pending:
            self.poll.stop()
            self.pending[0].cancel()
            self.pending = None
        self.retry.stop()
        self.retry_until = 0
        self.ticket = ''
        self.timeout.stop()
        self._close_socket()
        self.end()
        if self.relay:
            relay,self.relay = self.relay,None
            if len(self.rows)>1 and message:
                relay.retiring = True
                message += ' Keep the launcher open while others use this server.'
            else:
                relay.stop()
                relay.deleteLater()
        self.roster = self.selection = self.restore = None
        self.code,self.index,self.rows,self.consent = '',-1,[],False
        self.result = ''
        self.reset_view(message)
        self.window.online_footer()

    @property
    def voting(self):
        return self.rematch and self.selection is None

    def toggle(self):
        if not self.window.image_ready:
            self.status.setText('Prepare your game image on the Game tab first.')
            return
        self.result = ''
        self.consent = not self.rows[self.index][2]
        self.send('rematch' if self.voting else 'ready',self.consent,self.selection)

    def save_error(self, exc):
        self.save_warning = 'Autosave unavailable. Check free disk space and folder permissions.'
        self.save_note.setText(self.save_warning)
        self.window.log.write(f'Online autosave failed: {exc}')

    def offer_saves(self):
        names = tuple(r[0] for r in self.rows)
        if self.roster == names:
            return
        self.roster = names
        self.catalog = {}
        self.save_warning = ''
        if len(names)<2:
            return
        root = self.save_root / self.lan_key if self.lan_key else self.save_root
        self.saves = Saves(root,names,self.index)
        try:
            self.catalog = self.saves.catalog()
        except (sqlite3.Error,OSError) as exc:
            self.save_error(exc)
        self.send('saves',[[game,frame,key] for key,(game,frame,_) in self.catalog.items()])

    def modes(self, choices, selected, rematch):
        if (not isinstance(choices,list) or len(choices)>4 or type(rematch)!=bool or
                (selected is not None and selected not in choices)):
            raise ValueError
        if self.selection!=selected:
            self.consent = False
            self.result = ''
        self.selection,self.rematch = selected,rematch
        self.mode.clear()
        self.mode.addItem('New game')
        for choice in choices:
            game,frame,key = choice
            if key not in self.catalog or self.catalog[key][:2]!=(game,frame):
                raise ValueError
            stamp = time.strftime('%d %b %Y  %H:%M',time.localtime(self.catalog[key][2]/1e9))
            minutes,seconds = divmod(frame//60,60)
            self.mode.addItem(f'Continue   ·   {stamp}   ·   {minutes}:{seconds:02d} played',choice)
            if choice==selected:
                self.mode.setCurrentIndex(self.mode.count()-1)
        self.mode.setVisible(bool(choices))
        self.mode.setEnabled(self.index==self.host)
        if self.voting:
            self.start.setText('Cancel Rematch' if self.rows[self.index][2] else 'Rematch')
        else:
            self.start.setText('Continue' if selected else 'Start Match')
        self.save_note.setText(self.save_warning or (
            'Restores the selected checkpoint by replaying inputs. Longer matches take longer to load.'
            if selected else 'Autosave every 5 seconds of verified play. Rejoin in the same seat order to continue.'
            if choices or not self.catalog else 'No matching save on all connected players’ devices.'))


    def receive(self,data):
        try:
            op,*args = json.loads(data)
            if op=='ticket' and not self.code and isinstance(args[0],str):
                self.ticket = args[0]
            elif op=='catchup' and self.match:
                self.match.catch_up(*args)
                self.timeout.start(10000)
            elif op=='history' and self.match:
                self.match.history(*args)
            elif op=='caught' and self.match:
                self.match.caught(*args)
                self.retry_until = 0
            elif op=='resumed':
                self.resumed(*args)
            elif op=='expired' and self.retry_until:
                self.lost('Seat unavailable.')
            elif op=='presence' and self.match:
                self.update_presence(*args)
            elif op=='repair' and self.match:
                self.match.repair(*args)
                self.show_overlay('Checking local snapshot…')
            elif op=='verified' and self.match:
                self.match.verified(*args)
                self.refresh_hand()
            elif op=='replay' and self.match:
                self.recover(*args)
            elif op=='room':
                code,idx,rows,host,choices,selected,rematch = args
                if type(host)!=int or not 0<=host<len(rows):
                    raise ValueError
                self.host = host
                if (not isinstance(code,str) or len(code)!=6 or not code.isalnum()
                        or type(idx) is not int or not isinstance(rows,list)
                        or not 0<=idx<len(rows)<=4):
                    raise ValueError
                for nick,ping,ready in rows:
                    if (not isinstance(nick,str) or not 1<=len(nick)<=16 or type(ready)!=bool
                            or (ping is not None and (type(ping)!=int or not 0<=ping<=60000))):
                        raise ValueError
                self.timeout.start(16000)
                # A roster update can cross our outgoing Ready request. Only
                # revoke an acknowledged ready state or a changed roster.
                if self.rows and (self.index != idx or self.code != code
                        or [r[0] for r in self.rows] != [r[0] for r in rows]
                        or (self.rows[idx][2] and not rows[idx][2])):
                    self.consent = False
                self.code,self.index,self.rows = code,idx,rows
                self.offer_saves()
                self.modes(choices,selected,rematch)
                self.render()
            elif op=='error':
                if self.code and not self.retry_until:
                    self.status.setText(str(args[0]))
                else:
                    self.disconnect_room(str(args[0]))
            elif op=='start':
                ping,game,selected = args
                if (not isinstance(game,str) or not re.fullmatch('[a-f0-9]{16}',game) or
                        selected!=self.selection or (selected and selected[0]!=game) or
                        not self.consent or self.match or len(self.rows)<2 or
                        not all(row[2] for row in self.rows) or type(args[0])!=int
                        or not 0<=args[0]<=60000):
                    raise ValueError
                self.timeout.stop()
                self.consent = False
                try:
                    self.restore = (self.saves,*self.saves.start(game,selected))
                except (sqlite3.Error,OSError,ValueError,OverflowError):
                    self.send('end')
                    self.result = 'Could not verify the local autosave. Choose another checkpoint.'
                    self.status.setText(self.result)
                    return
                self.window.launch_online(len(self.rows),ping)
            elif op=='go' and self.match:
                self.match.go()
                self.refresh_hand()
            elif op=='pads' and self.match:
                self.match.receive(*args)
            elif op=='end':
                self.roster = self.restore = None
                self.end()
                self.result = str(args[0])
                self.status.setText(self.result)
            elif op not in ('go','pads','presence','verified','replay'):
                raise ValueError
        except (ValueError,TypeError,IndexError,KeyError,RecursionError):
            self.disconnect_room('Invalid room message. Check the server version.')

    def next_turn(self, ports):
        if self.sender() is self.match and not self.match.offline:
            self.waiting_ports = ports
            self.refresh_hand()
            self.show_overlay('ONLINE   /   VERSUS')

    def receive_hand(self,cards):
        if self.sender() is self.match and not self.match.closed:
            self.local_cards = cards
            self.refresh_hand()

    def refresh_hand(self):
        m = self.match
        hidden = (not self.separate_hand.isChecked() or not m or m.restoring or m.offline or m.catch_target or m.repaired or
                  self.waiting_ports & (1 << self.index))
        self.hand.display('' if hidden else self.local_cards)

    def begin(self,process,count,ping):
        self.hud.reset()
        self.waiting_ports = 0
        self.local_cards = ''
        if self.separate_hand.isChecked():
            self.hand.start(self.index,self.window.pack.text())
        self.presence = [[row[1], 'online'] for row in self.rows]
        self.match = Match(process,count,ping,self.send,self.window.log.path,self,self.restore)
        self.restore = None
        self.show_overlay('Restoring autosave…' if self.match.restoring else 'Connecting…')
        self.match.cards.connect(self.receive_hand)
        self.match.atlas.connect(self.hand.load_strip)
        self.match.failed.connect(self.failure)
        self.match.awaiting_turn.connect(self.next_turn)
        self.status.setText('Starting Versus…')
        self.window.online_footer()

    def failure(self,message):
        self.end(True)
        self.status.setText(message)

    def end(self,notify=False):
        if self.match:
            self.hud.reset()
            self.overlay.hide()
            self.hand.display('')
            self.local_cards = ''
            self.retry.stop()
            match,self.match = self.match,None
            match.stop()
            if notify and match.offline:
                self.disconnect_room('Disconnected during match.')
            elif notify and match.catch_target:
                self.disconnect_room('Left during catch-up.')
            elif notify:
                self.send('end')
            if match.process.poll() is None:
                match.process.terminate()
                self.window.stopping = True

    def render(self):
        self.entry.hide()
        self.join_card.hide()
        self.room.show()
        self.title.setText(self.code)
        for i,cells in enumerate(self.cells):
            values = [str(i+1),'Open slot','—','Waiting']
            if i < len(self.rows):
                nick,ping,ready = self.rows[i]
                values = [str(i+1),nick+('  ·  Host' if i==self.host else '')+
                          ('  ·  You' if i==self.index else ''),
                          '…' if ping is None else f'{ping} ms','Ready' if ready else 'Not ready']
            for cell,text in zip(cells,values):
                cell.setText(text)
            cells[3].setStyleSheet('color:#69ecc9;font-weight:700' if values[3]=='Ready' else 'color:#aabedb')
        can_start = len(self.rows)>=2 and all(r[2] and r[1] is not None for r in self.rows)
        self.ready.setVisible(not self.voting)
        self.ready.setEnabled(len(self.rows) >= 2)
        self.start.setVisible(self.voting or self.index==self.host)
        self.start.setEnabled(self.voting or can_start)
        self.ready.setText('Unready' if self.rows[self.index][2] else 'Ready')
        self.status.setText(self.result if self.result else
                            'Prepare your disc in Game before readying up.' if not self.window.image_ready
                            else 'The rematch starts when everyone votes. Click again to cancel your vote.' if self.voting else
                            'Waiting for the host to start.' if can_start and self.index!=self.host else
                            'All players ready.' if can_start else
                            ('Share the code with players on this server, or copy an invite.' if self.invite.isVisible()
                             else 'Share the server address and room code.') if len(self.rows)==1 else
                            'Each player must be ready. Empty slots are filled by the CPU.')
        self.window.online_footer()
