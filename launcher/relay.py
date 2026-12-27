"""Small in-memory WebSocket relay. One socket owns one player slot."""
import argparse
import json
import re
import secrets
import struct
import sys
import time

from PyQt6.QtCore import QCoreApplication, QObject, QTimer
from PyQt6.QtNetwork import QHostAddress
from PyQt6.QtWebSockets import QWebSocketServer

ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
PROTOCOL = 6
GAME_VERSION = 'USA-5.0'
MOD_PREFIX = GAME_VERSION + '-SS31-'
MOD_NAMES = {'M': 'VS-Modes', 'R': 'Characters', 'S': 'Station Square',
             'C': 'City Escape', 'U': 'Russian'}
NEUTRAL = 0x808080800000FFFF
CHECK_INTERVAL = 300
GRACE = 30
RETURN_WINDOW = 300
HISTORY = 60 * RETURN_WINDOW + 180
PAGE = 32


def send(sock, *parts):
    sock.sendTextMessage(json.dumps(parts, separators=(',', ':')))


def mod_codes(build):
    if build == GAME_VERSION:
        return ''
    if build.startswith(MOD_PREFIX):
        match = re.fullmatch(r'(M?R?S?C?U?)-[a-fA-F0-9]{64}', build[len(MOD_PREFIX):])
        if match and match[1]:
            return match[1]
    return None


def build_error(host, guest):
    # Admission always requires the complete build string to match. Only send
    # labels from the local list, never a peer's build string or digest.
    required, active = mod_codes(host), mod_codes(guest)
    if required is not None and active is not None and required != active:
        hints = []
        for action, codes, other in (('Enable', required, active), ('Disable', active, required)):
            names = [MOD_NAMES[key] for key in codes if key not in other]
            if names:
                hints.append(action + ' ' + ', '.join(names) + '.')
        hint = ' '.join(hints)
    elif required or active:
        hint = 'The game client or mod files differ. Install the same versions as the host.'
    elif '-SS30-' in host:
        hint = 'This room requires the same Station Square LAN build and mod files as the host.'
    elif '-SS30-' in guest:
        hint = 'This room uses the original game. Disable Station Square LAN to join.'
    else:
        hint = 'Use the same build as the host.'
    return 'Incompatible game version. ' + hint


class Room:
    def __init__(self, code, build):
        self.build = build
        self.code = code
        self.players = {}
        self.host = None
        self.attempted = False
        self.playing = False
        self.turn = 0
        self.selection = None
        self.rematch = False
        self.floor = 0

    def common(self):
        if len(self.players)<2:
            return []
        shared = {}
        for item in next(iter(self.players.values())).get('saves',[]):
            if all(item in p.get('saves',[]) for p in self.players.values()):
                shared.setdefault(item[0],item)
        return list(shared.values())

    def broadcast(self, *parts):
        for sock, player in list(self.players.items()):
            if player['status'] == 'online' or (
                    player['status'] == 'sync' and parts[0] in ('presence','end')):
                send(sock, *parts)

    def host_index(self):
        # Keep seat order stable throughout a game, even across new sockets.
        active = [(i,p) for i,p in enumerate(self.players.values()) if p['status']=='online']
        for i,p in active:
            if p is self.host:
                return i
        if not active:
            return -1
        index,self.host = active[0]
        return index

    def update(self):
        rows = [[p['nick'], p['ping'], p['ready']] for p in self.players.values()]
        for idx, sock in enumerate(self.players):
            send(sock, 'room', self.code, idx, rows, self.host_index(),
                 self.common(),self.selection,self.rematch)

    def reset(self, rematch=False):
        self.rematch = rematch and len(self.players)>=2
        self.playing = False
        self.selection = None
        for p in self.players.values():
            p['saves'] = []
            p['ready'] = False
        self.update()

    def presence(self):
        self.broadcast('presence', [[p['ping'], p['status']] for p in self.players.values()], self.host_index())

    def drain(self):
        while self.turn in self.pending:
            row = self.pending[self.turn]
            cpu_ports = 0
            for i, p in enumerate(self.players.values()):
                if p['status'] in ('cpu','sync'):
                    # Never inherit buffered button presses from a departed player.
                    row[i] = NEUTRAL
                    cpu_ports |= 1 << i
            if len(row) != len(self.players):
                break
            pads = [row[i] for i in range(len(row))]
            self.history[self.turn] = self.record.pack(cpu_ports,*pads)
            self.history.pop(self.turn - HISTORY, None)
            self.broadcast('pads', self.turn, pads, cpu_ports)
            del self.pending[self.turn]
            self.turn += 1
            for sock, p in self.players.items():
                if p.get('waiting_page'):
                    self.page(sock, p)

    def inputs(self, frame):
        mask, *pads = self.record.unpack(self.history[frame])
        return pads, mask

    def page(self, sock, player):
        # Pipeline up to eight messages per acknowledgement. A full history
        # then costs at most 72 round trips, below the normal input rate limit.
        start = player['cursor']
        end = min(start + 8*PAGE, self.check, self.turn)
        player['waiting_page'] = end < min(start+PAGE,self.check)
        if player['waiting_page']:
            return
        for offset in range(start,end,PAGE):
            stop = min(offset+PAGE,end)
            send(sock, 'history', offset, [self.inputs(f) for f in range(offset,stop)],
                 stop == end and end < self.check)
        player['cursor'] = end

    def admit(self):
        # All participants are blocked at the same checkpoint.
        # History is immutable. Unpublished rows can still hold CPU
        # placeholders or input queued before the disconnect. Never send
        # those as the returning user's first live input.
        for seat, (sock, p) in enumerate(self.players.items()):
            if p['status'] != 'sync':
                continue
            tail = [self.inputs(f) for f in range(p['cursor'],self.turn)]
            for start in range(0,len(tail),PAGE):
                send(sock,'history',p['cursor']+start,tail[start:start+PAGE],False)
            for row in self.pending.values():
                row.pop(seat, None)
            p.update(status='online', seq=self.turn, waiting_page=False)
            send(sock,'caught',self.turn)


    def verify(self):
        humans = [p for p in self.players.values() if p['status'] != 'cpu']
        if not humans or not all(p['digest'] is not None for p in humans):
            return
        same = len({p['digest'] for p in humans}) == 1
        if (not same and not self.recovering and not self.attempted and len(humans)>=3
                and all(p['status']=='online' for p in humans)):
            # One outlier only. Require agreement on both the full state
            # fingerprint and which pages are unchanged since the last check.
            for reference in humans:
                mask = reference.get('mask')
                if not mask:
                    continue
                target = reference['digest']
                others = [s for s,p in self.players.items() if p['status']=='online' and
                          (p['digest']!=target or p.get('mask')!=mask)]
                if len(others)==1 and self.players[others[0]]['digest']!=target:
                    self.attempted = True
                    self.players[others[0]]['digest'] = None
                    send(others[0],'repair',self.check,target,mask)
                    return
        if any(p['status']=='sync' for p in humans):
            self.admit()
            self.presence()
        for p in humans:
            p['digest'] = None
        if same:
            self.broadcast('verified', self.check)
            self.check += CHECK_INTERVAL
            self.attempted = False
            self.recovering = False
        elif self.recovering:
            self.finish('State mismatch after replay. Match stopped.')
        else:
            self.recovering = True
            self.broadcast('replay', self.check)

    def finish(self, message):
        self.broadcast('end', message)
        for sock, p in list(self.players.items()):
            if p['status']=='sync':
                p['status'] = 'online'
            elif p['status']!='online':
                del self.players[sock]
        self.reset(rematch=True)

    def resume(self, sock, token, received):
        if not self.playing or type(received) is not int or not isinstance(token, str):
            return False
        for old, p in self.players.items():
            if (p['status'] not in ('away','cpu') or not secrets.compare_digest(p['token'],token)
                    or not max(self.floor,self.turn-HISTORY) <= received <= self.turn
                    or (p['status']=='away' and received > p['seq'])):
                continue
            late = p['status']=='cpu' or time.monotonic() >= p['deadline']
            if not late and received < self.turn-160:
                return False
            if late and (self.recovering or time.monotonic() > p['expires']):
                return False
            self.players = {sock if k is old else k: v for k,v in self.players.items()}
            if late:
                p.update(status='sync', ping=None, cursor=received, digest=None, waiting_page=False,
                         sync_until=time.monotonic()+50)
                send(sock,'catchup',self.check)
                self.page(sock,p)
                self.presence()
                return True
            p.update(status='online', ping=None)
            send(sock, 'resumed', p['seq'], self.check, self.recovering, p['digest'] is not None)
            for f in range(received, self.turn):
                send(sock, 'pads', f, *self.inputs(f))
            self.presence()
            return True
        return False

    def can_start(self):
        return len(self.players)>=2 and all(
            p['ready'] and p['ping'] is not None for p in self.players.values())

    def start(self):
        self.playing = True
        self.floor = self.selection[1] if self.selection else 0
        self.turn = self.floor
        self.game = self.selection[0] if self.selection else secrets.token_hex(8)
        self.pending = {}
        self.attempted = False
        self.check = self.floor + CHECK_INTERVAL
        self.recovering = False
        self.record = struct.Struct('<B' + 'Q'*len(self.players))
        self.history = {}
        for p in self.players.values():
            p.update(loaded=False, seq=self.floor, digest=None, waiting_page=False)
        self.broadcast('start', max(p['ping'] for p in self.players.values()), self.game, self.selection)

    def select(self, choice):
        self.selection = choice
        for p in self.players.values():
            p['ready'] = False
        self.update()

    def handle(self, sock, op, args):
        player = self.players[sock]
        if player['status']=='sync':
            if op=='more' and not player['waiting_page'] and player['cursor'] < self.check:
                self.page(sock,player)
                return
            if op!='check' or player['cursor'] < self.check:
                raise ValueError
        if op=='saves' and not self.playing:
            offers, = args
            if (not isinstance(offers,list) or len(offers)>8 or
                    any(not isinstance(item,list) or len(item)!=3 or
                        not isinstance(item[0],str) or not re.fullmatch('[a-f0-9]{16}',item[0]) or
                        type(item[1])!=int or item[1]<=0 or item[1]%CHECK_INTERVAL or
                        not isinstance(item[2],str) or not re.fullmatch('[a-f0-9]{32}',item[2])
                        for item in offers)):
                raise ValueError
            player['saves'] = offers
            if self.selection and self.selection not in self.common():
                self.select(None)
            else:
                self.update()
        elif op=='select' and not self.playing:
            choice, = args
            if (list(self.players).index(sock)!=self.host_index() or
                    (choice is not None and choice not in self.common())):
                send(sock,'error','That checkpoint is no longer available.')
                return
            self.select(choice)
        elif op in ('ready','rematch') and not self.playing and len(args)==2 and type(args[0]) is bool:
            voting = self.rematch and self.selection is None
            if args[1]!=self.selection or (op=='rematch')!=voting:
                self.update()
                return
            player['ready'] = args[0]
            self.update()
            if voting and self.can_start():
                self.start()
        elif op == 'start' and not self.playing:
            if list(self.players).index(sock) != self.host_index() or not self.can_start():
                send(sock,'error','Wait for the host and all players to be ready.')
                return
            self.start()
        elif op == 'loaded' and self.playing and not player['loaded']:
            if self.floor:
                digest, = args
                if type(digest)!=int or not 0<=digest<2**64:
                    raise ValueError
                player['restored'] = digest
            player['loaded'] = True
            if all(p['loaded'] for p in self.players.values()):
                if self.floor and len({p['restored'] for p in self.players.values()})!=1:
                    self.finish('Checkpoint mismatch. Choose another save or start a new game.')
                    return
                self.broadcast('go')
                self.presence()
        elif op == 'pad' and self.playing and len(args)==2:
            frame, pad = args
            if (not all(p['loaded'] for p in self.players.values()) or type(frame) is not int
                    or frame != player['seq'] or frame > self.turn + 90
                    or type(pad) is not int or not 0 <= pad < 2**64):
                raise ValueError
            player['seq'] += 1
            pair = self.pending.setdefault(frame,{})
            pair[list(self.players).index(sock)] = pad
            self.drain()
        elif op == 'check' and self.playing:
            frame, digest, *extra = args
            if len(extra)>1 or (extra and (not isinstance(extra[0],str) or
                                          not re.fullmatch('[a-f0-9]{512}',extra[0]))):
                raise ValueError
            player['mask'] = extra[0] if extra else None
            if (frame != self.check or self.turn < frame or player['digest'] is not None
                    or type(digest) is not int or not 0 <= digest < 2**64):
                raise ValueError
            player['digest'] = digest
            self.verify()
        elif op == 'end' and self.playing:
            self.finish('Match ended. Choose Rematch or continue a shared save.')
        elif op not in ('end','pad','loaded','check','rematch','select','saves','ready','start'):
            raise ValueError



class Relay(QObject):
    def __init__(self, address='127.0.0.1', port=27888, parent=None):
        super().__init__(parent)
        self.rooms = {}
        self.retiring = False
        self.connections = {}
        self.server = QWebSocketServer('Shuffle',QWebSocketServer.SslMode.NonSecureMode,self)
        self.server.originAuthenticationRequired.connect(
            lambda auth: auth.setAllowed(not auth.origin()))
        self.server.newConnection.connect(self.accept)
        host = QHostAddress(address)
        if host.isNull() or not self.server.listen(host,port):
            raise OSError(self.server.errorString() or 'Invalid listen address.')
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.pulse)
        self.timer.start(2000)

    def accept(self):
        sock = self.server.nextPendingConnection()
        if len(self.connections)>=128:
            sock.close()
            sock.deleteLater()
            return
        sock.setMaxAllowedIncomingMessageSize(1024)
        sock.setMaxAllowedIncomingFrameSize(1024)
        self.connections[sock] = [None,time.monotonic(),time.monotonic(),0]
        sock.textMessageReceived.connect(lambda text: self.receive(sock,text))
        sock.disconnected.connect(lambda: self.drop(sock))
        sock.pong.connect(lambda elapsed,_: self.pong(sock,elapsed))

    def pulse(self):
        if self.retiring and not self.rooms:
            self.stop()
            self.deleteLater()
            return
        for room in list(self.rooms.values()):
            if not room.playing:
                continue
            for sock,p in list(room.players.items()):
                if p['status']=='sync' and time.monotonic() >= p['sync_until']:
                    sock.abort()
                if p['status'] == 'away' and time.monotonic() >= p['deadline']:
                    p.update(status='cpu', ping=None, digest=None)
            if not any(p['status'] in ('online','away') for p in room.players.values()):
                room.finish('No connected players remain.')
                for sock in list(room.players):
                    self.connections[sock][0] = None
                    sock.close()
                del self.rooms[room.code]
                continue
            room.presence()
            room.drain()
            room.verify()
        for sock,(_,last,*_) in list(self.connections.items()):
            if time.monotonic()-last > 15 or sock.bytesToWrite()>262144:
                sock.abort()
            else:
                sock.ping()

    def pong(self,sock,elapsed):
        if sock in self.connections:
            entry = self.connections[sock]
            room = entry[0]
            if room:
                entry[1] = time.monotonic()
                room.players[sock]['ping'] = int(elapsed)
                if not room.playing:
                    room.update()
                    if room.rematch and room.selection is None and room.can_start():
                        room.start()

    def receive(self,sock,text):
        try:
            entry = self.connections[sock]
            now = time.monotonic()
            if now - entry[2] >= 1:
                entry[2:4] = [now,0]
            entry[3] += 1
            if entry[3] > (180 if entry[0] and entry[0].playing else 15):
                sock.close()
                return
            msg = json.loads(text)
            if not isinstance(msg,list) or not msg:
                raise ValueError
            op,*args = msg
            room = self.connections[sock][0]
            if room:
                was_playing = room.playing
                room.handle(sock,op,args)
                if was_playing and not room.playing:
                    for member in room.players:
                        self.connections[member][2:] = [now,0]
                return
            if not args or args[0] != PROTOCOL:
                send(sock, 'error', 'Incompatible online protocol. Update the launcher and server.')
                return
            if op == 'resume':
                # Original clients resume without an extra build field.
                _, code, token, received, build = args + ([GAME_VERSION] if len(args)==4 else [])
                if not isinstance(build,str):
                    raise ValueError
                room = self.rooms.get(code)
                if room and room.build != build:
                    send(sock, 'error', build_error(room.build, build))
                    return
                if room and room.resume(sock, token, received):
                    entry[0] = room
                    sock.ping()
                else:
                    send(sock, 'expired')
                return
            if op not in ('create','join'):
                raise ValueError
            _,nick,code,build = args
            if not isinstance(build,str) or not 1 <= len(build) <= 96:
                raise ValueError
            if build.startswith(MOD_PREFIX) and mod_codes(build) is None:
                send(sock, 'error', 'Invalid mod selection or build. Update the launcher.')
                return
            if not isinstance(nick,str) or not isinstance(code,str):
                raise ValueError
            nick = nick.strip()
            if not nick.isprintable() or not 1<=len(nick)<=16:
                send(sock,'error','Enter a nickname of 1–16 characters.')
                return
            if op=='create':
                if self.retiring:
                    send(sock,'error','The original host left. This relay only serves existing rooms.')
                    return
                while True:
                    code = ''.join(secrets.choice(ALPHABET) for _ in range(6))
                    if code not in self.rooms:
                        break
                self.rooms[code] = Room(code, build)
            room = self.rooms.get(code)
            if not room:
                send(sock,'error','Room not found. Check the code and server.')
                return
            if room.build != build:
                send(sock,'error',build_error(room.build,build))
                return
            if room.playing or len(room.players)>=4:
                send(sock,'error','Match in progress.' if room.playing else 'Room is full.')
                return
            if any(p['nick'].casefold()==nick.casefold() for p in room.players.values()):
                send(sock,'error','Nickname already taken in this room.')
                return
            self.connections[sock][0] = room
            token = secrets.token_urlsafe(24)
            room.players[sock] = dict(nick=nick,ready=False,ping=None,status='online',token=token)
            send(sock, 'ticket', token)
            room.reset()
            sock.ping()
        except (ValueError,TypeError,KeyError,RecursionError):
            sock.close()

    def drop(self,sock):
        if sock not in self.connections:
            return
        room = self.connections.pop(sock)[0]
        sock.deleteLater()
        if not room:
            return
        if room.playing:
            if all(p['loaded'] for p in room.players.values()):
                p = room.players[sock]
                if p['status']=='sync':
                    p.update(status='cpu',waiting_page=False,digest=None,ping=None)
                else:
                    now = time.monotonic()
                    p.update(status='away',deadline=now+GRACE,expires=now+RETURN_WINDOW)
                room.presence()
                return
            room.finish('A player disconnected during startup.')
        del room.players[sock]
        if not room.players:
            self.rooms.pop(room.code,None)
        else:
            room.reset()

    def stop(self):
        self.timer.stop()
        self.server.close()
        # A disconnect can arrive synchronously or during Qt teardown.
        # Detach all seats before closing any socket to avoid room broadcasts.
        sockets = list(self.connections)
        self.connections.clear()
        self.rooms.clear()
        for sock in sockets:
            sock.blockSignals(True)
            sock.close()
            sock.deleteLater()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--bind',default='127.0.0.1')
    parser.add_argument('--port',type=int,default=27888)
    args = parser.parse_args()
    app = QCoreApplication(sys.argv)
    relay = Relay(args.bind,args.port)
    print('Listening on',args.bind,relay.server.serverPort(),flush=True)
    sys.exit(app.exec())
