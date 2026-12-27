"""Loopback integration tests. Run with QT_QPA_PLATFORM=offscreen."""
import os
import json
import struct
import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication
if __package__:
    from . import launcher, online
    from .relay import Relay
else:
    import launcher
    import online
    from relay import Relay


class CompatibilityTest(unittest.TestCase):
    def test_save_integrity_and_cpu_catchup(self):
        import sqlite3
        from contextlib import closing
        with TemporaryDirectory() as root:
            a,b = [online.Saves(Path(root),('Alice','Bob'),i) for i in range(2)]
            game = 'abcd'*4
            data = struct.pack('<BQQ',2,1,0x808080800000FFFF)*600
            for saves in (a,b):
                saves.start(game,None)
            a.commit(300,42,data[:300*17])
            a.commit(600,2**64-1,data)
            b.commit(600,2**64-1,data)
            self.assertEqual(a.head,b.head)
            self.assertEqual(len(b.catalog()),1)
            saved = [game,600,b.head]
            self.assertEqual(b.start(game,saved),(data,2**64-1))
            self.assertFalse(online.Saves(Path(root),('Bob','Alice'),0).catalog())
            with closing(b.connect()) as db, db:
                db.execute("UPDATE checkpoints SET data=zeroblob(5100) WHERE frame=300")
            with self.assertRaises(ValueError):
                b.start(game,saved)
            b.start(game, None)
            b.commit(600, 2**64-1, data)
            self.assertEqual(b.start(game, saved), (data, 2**64-1))

    def test_catchup_preserves_previously_verified_fallback(self):
        with TemporaryDirectory() as root:
            saves = online.Saves(Path(root), ('Alice', 'Bob'), 0)
            game = 'abcd'*4
            data = bytes(900*saves.stride)
            saves.start(game, None)
            saves.commit(300, 10, data[:300*saves.stride])
            first = (game, 300, saves.head)
            saves.commit(600, 20, data[:600*saves.stride])
            fallback = (game, 600, saves.head)
            saves.start(game, first)
            saves.commit(900, 30, data)
            self.assertIn(fallback[2], saves.catalog())
            self.assertEqual(saves.start(game, fallback), (data[:600*saves.stride], 20))

    def test_return_requires_fresh_input(self):
        relay = sys.modules[Relay.__module__]
        room = relay.Room('ABCDEF', relay.GAME_VERSION)
        room.players = {0: dict(status='online'), 1: dict(status='online'),
                        2: dict(status='sync', cursor=900)}
        room.turn = 900
        room.pending = {900: {0: 12}, 901: {0: 13, 2: 99}}
        room.record = struct.Struct('<B3Q')
        room.history = {}
        with patch.object(relay, 'send'):
            room.drain()
            room.admit()
            room.pending[900][1] = 15
            room.drain()
            self.assertEqual(room.turn, 900)
            self.assertNotIn(2, room.pending[901])
            room.pending[900][2] = 17
            room.drain()
            self.assertEqual(room.turn, 901)
            self.assertEqual(room.inputs(900), ([12, 15, 17], 0))

    def test_jitter(self):
        if __package__:
            from .playout import Playout
        else:
            from playout import Playout
        for rtt in (.050,.100,.150):
            buffer = Playout(3)
            for _ in range(150):
                buffer.observe(rtt)
            before = buffer.depth
            buffer.underrun(rtt+.18)
            for _ in range(25):
                buffer.observe(rtt+.18)
            self.assertGreater(buffer.depth,before)
            for _ in range(1800):
                buffer.observe(rtt)
            self.assertLessEqual(buffer.depth,before+1)
            self.assertEqual(buffer.stalls,1)

    def test_snapshot_vote(self):
        relay = sys.modules[Relay.__module__]
        room = relay.Room('ABCDEF',relay.GAME_VERSION)
        room.playing = True
        room.check = room.turn = 600
        room.recovering = False
        for seat in range(4):
            room.players[seat] = dict(status='online',digest=None)
        with patch.object(relay,'send') as send:
            for i in range(4):
                room.handle(i,'check',[600,77 if i!=1 else 12,'f'*512])
            send.assert_called_once_with(1,'repair',600,77,'f'*512)
            room.handle(1,'check',[600,77])
            self.assertEqual(room.check,900)
            self.assertFalse(room.recovering)

    def test_native_version(self):
        with TemporaryDirectory() as root:
            binary = Path(root)/'game'
            binary.write_bytes(b'SSPAD %u %llu')
            self.assertIsNone(online.game_version(binary))
            binary.write_bytes(b'prefix\x00SSPAD USA-5.0 %u %llu %llu\n')
            self.assertEqual(online.game_version(binary),'USA-5.0')

    def test_five_minute_history(self):
        relay = sys.modules[Relay.__module__]
        room = relay.Room('ABCDEF',relay.GAME_VERSION)
        room.playing = True
        room.recovering = False
        room.check = room.turn = relay.RETURN_WINDOW*60
        room.record = struct.Struct('<B4Q')
        record = room.record.pack(8,*([relay.NEUTRAL]*4))
        room.history = dict.fromkeys(range(room.turn),record)
        seat = dict(status='cpu',token='test-token',nick='P4',ping=None,ready=True,
                    expires=time.monotonic()-1)
        room.players['old'] = seat
        self.assertFalse(room.resume('new','test-token',0))
        seat['expires'] = time.monotonic()+1
        self.assertFalse(room.resume('new','wrong-token',0))
        with patch.object(relay,'send') as send:
            self.assertTrue(room.resume('new','test-token',0))
            count = 0
            while seat['cursor'] < room.turn:
                room.handle('new','more',[])
                count += 1
                self.assertLess(count,80)
            frames = 0
            for call in send.call_args_list:
                if call.args[1] == 'history':
                    self.assertLess(len(json.dumps(call.args[1:],separators=(',',':'))),4096)
                    self.assertEqual(call.args[2], frames)
                    frames += len(call.args[3])
            self.assertEqual(frames,room.turn)

    def test_repeat_desync_stops(self):
        if __package__:
            from .relay import Room
        else:
            from relay import Room
        room = Room('ABCDEF','USA-5.0')
        room.playing = True
        room.check = room.turn = 300
        room.recovering = False
        for seat in range(2):
            room.players[seat] = dict(nick=str(seat),ping=1,status='online',digest=None)
        with patch.object(sys.modules[Room.__module__],'send') as send:
            for attempt in range(2):
                for seat in range(2):
                    room.handle(seat,'check',[300,seat])
                self.assertEqual(room.playing,attempt==0)
            self.assertEqual(sum(call.args[1]=='replay' for call in send.call_args_list),2)
            self.assertEqual(sum(call.args[1]=='end' for call in send.call_args_list),2)


class OnlineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(sys.argv)
        cls.app.setStyle('Fusion')

    def wait(self,condition,timeout=5):
        until = time.monotonic()+timeout
        while not condition():
            self.app.processEvents()
            if time.monotonic()>until:
                self.fail(str([(w.online.status.text(),w.online.code,w.image_ready,
                                w.online.match and w.online.match.frame) for w in self.windows]))
            time.sleep(.001)

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.windows = []
        self.paths = patch.object(launcher,'data_dir',return_value=self.root)
        self.paths.start()
        self.prefs = patch.object(online,'QSettings',side_effect=lambda *a: QSettings(
            str(self.root/'test.ini'),QSettings.Format.IniFormat))
        self.prefs.start()
        self.relay = Relay(port=0)
        if not os.getenv('ONLINE_GAME'):
            self.enterContext(patch.object(online,'game_version',return_value='USA-5.0'))
            self.enterContext(patch.object(launcher,'workspace',return_value=None))
        self.url = 'ws://127.0.0.1:'+str(self.relay.server.serverPort())

    def tearDown(self):
        for w in self.windows:
            if w.process:
                w._stop_game()
                w.process.wait(timeout=10)
                w._poll_process()
            w.online.disconnect_room('')
            w.close()
        self.relay.stop()
        self.app.processEvents()
        self.prefs.stop()
        self.paths.stop()
        self.temp.cleanup()

    def player(self,nick):
        w = launcher.LauncherWindow()
        self.windows.append(w)
        w.show()
        o = w.online
        w.tabs.setCurrentWidget(o.page)
        o.nick.setText(nick)
        if self.url:
            o.advanced.setChecked(True)
            o.server.setText(self.url)
        self.wait(lambda:w.prepare_thread is None)
        if not os.getenv('ONLINE_GAME'):
            w.image_ready = True
        return o

    def snapshot(self,o,name):
        if os.getenv('ONLINE_PREVIEW'):
            self.app.processEvents()
            o.window.grab().save(str(Path(os.environ['ONLINE_PREVIEW'])/(name+'.png')))

    def test_slow_boot_keeps_gameplay_timeout(self):
        with patch.object(online.Match, "attach"):
            match = online.Match(None, 2, 0, None, self.root, None)
        match.timer.stop()
        errors = []
        match.failed.connect(errors.append)
        match.last = time.monotonic() - 70
        match.step()
        self.assertFalse(errors)
        match.last -= 120
        match.step()
        self.assertEqual(len(errors), 1)
        match.running = True
        match.last = time.monotonic() - 70
        match.step()
        self.assertEqual(len(errors), 2)

    def test_stop_with_connected_players(self):
        self.pair()
        room = next(iter(self.relay.rooms.values()))
        with patch.object(room, 'update') as update:
            self.relay.stop()
            self.app.processEvents()
            update.assert_not_called()
        self.assertFalse(self.relay.rooms)
        self.assertFalse(self.relay.connections)

    def pair(self):
        a,b = self.player('Sonic'),self.player('Наклз')
        self.snapshot(a,'entry')
        a.create.click()
        self.wait(lambda:bool(a.code))
        self.assertFalse(a.start.isEnabled())
        self.assertFalse(a.ready.isEnabled())
        b.key.setText('000000')
        b.join.click()
        self.wait(lambda:b.sock is None)
        self.assertIn('not found',b.status.text())
        b.key.setText(a.code.lower())
        b.join.click()
        self.wait(lambda:len(a.rows)==len(b.rows)==2 and all(r[1]!=None for r in a.rows))
        self.assertEqual(a.rows[1][0],'Наклз')
        self.assertFalse(b.start.isVisible())
        a.ready.click()
        self.wait(lambda:a.rows[0][2])
        self.assertFalse(a.start.isEnabled())
        b.ready.click()
        self.wait(lambda:a.start.isEnabled() and b.rows[1][2])
        b.ready.click()
        self.wait(lambda:not a.start.isEnabled() and not b.rows[1][2])
        b.ready.click()
        self.wait(lambda:a.start.isEnabled())
        self.snapshot(a,'room')
        return a,b

    def test_embedded(self):
        host = self.player('Alpha')
        self.relay.server.close()
        host.create.click()
        self.wait(lambda:bool(host.code))
        self.assertIsNotNone(host.relay)
        members = []
        for name in ['ALPHA','Beta','Gamma','Delta','Extra']:
            user = self.player(name)
            user.key.setText(host.code)
            user.join.click()
            if name in ('ALPHA','Extra'):
                self.wait(lambda:user.sock is None)
                self.assertIn('taken' if name=='ALPHA' else 'full',user.status.text())
            else:
                self.wait(lambda:bool(user.code))
                members.append(user)
        self.wait(lambda: all(len(user.rows) == 4 for user in [host, *members]))
        for user in [host,*members]:
            user.ready.click()
        self.wait(lambda:host.start.isEnabled() and all(all(row[2] for row in o.rows)
                                                        for o in members))
        self.assertTrue(all(o.consent for o in [host,*members]))
        host.leave.click()
        self.wait(lambda:all(len(user.rows)==3 for user in members))
        self.assertTrue(members[0].start.isVisible())
        self.assertTrue(all(not row[2] for row in members[0].rows))

    def test_host_transfer(self):
        a,b = self.pair()
        original = a.code
        a.leave.click()
        self.wait(lambda:len(b.rows)==1 and b.host==b.index)
        self.assertEqual(b.code,original)
        self.assertFalse(b.rows[0][2])
        self.assertTrue(b.start.isVisible())

    def test_room(self):
        a,b = self.pair()
        departed = b.sock
        disconnected = []
        departed.disconnected.connect(lambda: disconnected.append(True))
        b.leave.click()
        self.wait(lambda:len(a.rows)==1)
        self.assertIsNone(b.sock)
        self.assertFalse(disconnected)
        self.assertFalse(a.rows[0][2])
        self.assertFalse(a.start.isEnabled())

    def test_incompatible(self):
        host = self.player('Host')
        host.create.click()
        self.wait(lambda:bool(host.code))
        guest = self.player('Guest')
        guest.key.setText(host.code)
        with patch.object(online,'game_version',return_value='USA-99'), patch.object(online,'GAME_VERSION','USA-99'):
            guest.join.click()
            self.wait(lambda:guest.sock is None)
        self.assertIn('Incompatible game',guest.status.text())
        self.assertEqual(len(host.rows),1)

    def test_station_build_checked_on_join_and_resume(self):
        client = self.enterContext(patch.object(launcher.LauncherModel, 'station_client'))
        key = 'SS30-v1-' + 'a'*64
        client.return_value.lan_key.return_value = key
        process = self.fake_process([])
        for lan, hint in ((True, 'requires the same Station Square'), (False, 'Disable Station Square')):
            with self.subTest(station_host=lan):
                host, guest = self.player('Host'), self.player('Guest')
                host.station_lan.setChecked(lan)
                guest.station_lan.setChecked(not lan)
                host.create.click()
                self.wait(lambda: bool(host.code))
                room = self.relay.rooms[host.code]
                guest.key.setText(host.code)
                guest.join.click()
                self.wait(lambda: guest.sock is None)
                self.assertIn(hint, guest.status.text())
                self.assertEqual(len(room.players), 1)

                guest.station_lan.setChecked(lan)
                guest.join.click()
                self.wait(lambda: len(host.rows) == len(guest.rows) == 2)
                for user in (host, guest):
                    user.window.launch_online = lambda count,ping,u=user: u.begin(process(u,None),count,ping)
                    user.ready.click()
                self.wait(host.start.isEnabled)
                host.start.click()
                self.wait(lambda: guest.match and guest.match.frame>5)
                guest.sock.abort()
                self.wait(lambda: host.match.paused)
                guest.retry.stop()
                # Use the actual ticket of the absent player. Stock clients send no build field.
                probe = self.player('Probe')
                request = ('resume', online.PROTOCOL, host.code, guest.ticket, guest.match.received)
                wrong = () if lan else (online.GAME_VERSION + '-' + key,)
                probe.open_socket(online.QUrl(self.url), request + wrong)
                self.wait(lambda: probe.sock is None)
                self.assertIn(hint, probe.status.text())
                self.assertTrue(host.match.paused)
                if lan:
                    changed = online.GAME_VERSION + '-SS30-v1-' + 'b'*64
                    probe.open_socket(online.QUrl(self.url), request + (changed,))
                    self.wait(lambda: probe.sock is None)
                    self.assertIn(hint, probe.status.text())
                with patch.object(guest, 'open_socket', wraps=guest.open_socket) as connect:
                    guest.reconnect()
                    expected = (online.GAME_VERSION + '-' + key,) if lan else ()
                    self.assertEqual(connect.call_args.args[1], request + expected)
                self.wait(lambda: not guest.match.offline and not host.match.paused)
                self.assertEqual(guest.index, 1)
                self.assertEqual(len(room.players), 2)
                host.end(True)
                self.wait(lambda: guest.match is None)

    def test_player_hud(self):
        from PyQt6.QtGui import QImage
        hud = online.OnlineHud(self.app)
        players = [['Max'],['Игрок с длинным именем'],['Jet'],['Blue']]
        states = [[45,'online'],[110,'online'],[220,'online'],[None,'online']]
        def publish(waiting=0,offline=False):
            self.assertTrue(hud.update(self.root,players,states,waiting,0,offline))
            image = QImage(str(hud.path))
            self.assertEqual((image.width(),image.height()),(960,420))
            return image
        image = publish()
        self.assertFalse(hud.events)
        self.assertFalse(image.pixelColor(480,270).alpha())
        for i in range(4):
            self.assertTrue(image.pixelColor(30,60*i+30).alpha())
        for state,text in [('away','disconnected'),('cpu','controlled by CPU'),
                           ('sync','reconnected'),('online','returns next turn')]:
            states[3] = [None,state]
            image = publish(8 if state=='online' else 0)
            self.assertTrue(image.pixelColor(480,270).alpha())
            self.assertIn(text,hud.events[-1][1])
        publish()
        self.assertIn('back in control',hud.events[-1][1])
        states[0][0] = 77
        before = hud.events[:]
        publish()
        self.assertEqual(hud.events,before)
        publish(offline=True)
        self.assertIn('Max disconnected',hud.events[-1][1])
        hud.events = [(0,'Expired','white')]
        self.assertFalse(publish(offline=True).pixelColor(480,270).alpha())
        hud.reset()

    def fake_process(self, records):
        # A fake pipe echoes the next controller request after each input.
        # This test never opens the game, even on a developer machine.
        from io import BytesIO
        from unittest.mock import Mock
        from PyQt6.QtCore import QTimer
        def process(user, corrupt_at):
            stream = Mock(stderr=BytesIO(),poll=lambda:None)
            history = []
            records.append(history)
            stream.history = history
            def request(frame):
                if user.match and user.match.process is stream:
                    digest = int(frame == corrupt_at)
                    user.match.sample(frame, 100 + user.index, digest)
            def write(data):
                frame,cpu_ports,*pads = map(int,data.split())
                history.append((frame,pads,cpu_ports))
                QTimer.singleShot(0,lambda:request(frame+1))
            stream.stdin.write.side_effect = write
            QTimer.singleShot(0,lambda:request(0))
            return stream

        return process

    def test_save_continue_and_rematch(self):
        records = []
        process = self.fake_process(records)
        def attach(pair):
            for user in pair:
                user.window.launch_online = lambda count,ping,u=user:u.begin(process(u,None),count,ping)

        a,b = self.pair()
        attach((a,b))
        code = a.code
        a.start.click()
        self.wait(lambda:all(u.match and u.match.frame>305 for u in (a,b)),10)
        before = bytes(a.match.journal[:300*a.match.record.size])
        self.assertTrue(a.saves.path.exists())
        a.end(True)
        self.wait(lambda:all(not u.match and u.mode.count()==2 for u in (a,b)))
        self.assertEqual(a.start.text(),'Rematch')
        self.assertEqual(a.code,code)
        a.start.click()
        # Both sockets need to observe the vote before the cancellation;
        # the peer's old False can otherwise satisfy the next wait early.
        self.wait(lambda:a.start.text()=='Cancel Rematch' and b.rows[0][2])
        self.assertIsNone(b.match)
        a.start.click()
        self.wait(lambda:all(not u.rows[0][2] for u in (a,b)))
        for u in (a,b):
            u.start.click()
        self.wait(lambda:all(u.match and u.match.frame>5 for u in (a,b)))
        self.assertEqual(a.code,code)
        self.assertEqual(a.match.process.history[0][0],0)
        self.assertEqual(self.relay.rooms[code].floor,0)
        a.end(True)
        self.wait(lambda:all(not u.match and u.mode.count()==2 for u in (a,b)))
        for u in (a,b):
            u.leave.click()
        self.wait(lambda:code not in self.relay.rooms)
        # New windows, empty relay and a new code. Only the local files survive.
        c,d = self.pair()
        attach((c,d))
        self.wait(lambda:all(u.mode.count()==2 for u in (c,d)))
        c.mode.activated.emit(1)
        self.wait(lambda:all(u.selection and not u.consent for u in (c,d)))
        self.assertFalse(c.start.isEnabled())
        self.assertFalse(d.mode.isEnabled())
        self.assertEqual(c.start.text(),'Continue')
        for u in (c,d):
            u.ready.click()
        self.wait(c.start.isEnabled)
        c.start.click()
        self.wait(lambda:all(u.match and u.match.frame>605 for u in (c,d)),12)
        self.assertEqual(self.relay.rooms[c.code].floor,300)
        for u in (c,d):
            self.assertEqual(u.match.journal[:len(before)],before)
            self.assertEqual(u.match.process.history[:300],records[0][:300])
            self.assertEqual(u.saves.frame,600)
        c.end(True)
        self.wait(lambda:all(not u.match and u.mode.count()==2 for u in (c,d)))

    def test_recovery(self):
        if __package__:
            from .relay import NEUTRAL
        else:
            from relay import NEUTRAL
        records = []
        process = self.fake_process(records)
        users = [self.player(name) for name in ('Blue','Red','Yellow','Pink')]
        host = users[0]
        for user in users:
            user.separate_hand.setChecked(user is host)
        host.create.click()
        self.wait(lambda:bool(host.code))
        for user in users[1:]:
            user.key.setText(host.code)
            user.join.click()
            self.wait(lambda:bool(user.code))
        self.wait(lambda:all(len(u.rows)==4 and all(r[1]!=None for r in u.rows) for u in users))
        for user in users:
            user.window.launch_online = lambda count,ping,u=user:u.begin(process(u,300 if u is host else None),count,ping)
            user.window.restart_online = lambda count,u=user:process(u,600 if u is host and room.check==300 else None)
            user.ready.click()
        self.wait(host.start.isEnabled)
        host.start.click()
        self.wait(lambda:all(u.match and u.match.frame>=8 for u in users))
        room = self.relay.rooms[host.code]
        host.sock.abort()
        self.wait(lambda:users[1].match.paused)
        self.assertFalse(room.resume(None,'invalid',0))
        self.wait(lambda:host.sock and not host.match.offline and not users[1].match.paused)
        self.assertEqual(host.index,0)
        self.assertTrue(all(u.host==1 for u in users))
        users[1].match.cards.emit('234')
        host.match.cards.emit('176')
        self.assertEqual(host.hand.cards,'176')
        self.assertTrue(all(not u.hand.cards for u in users[1:]))
        host.hand.toggle.click()
        self.assertTrue(host.hand.private)
        self.wait(lambda:all(u.match and u.match.frame>420 for u in users),10)
        self.assertEqual(len(records),8)
        self.assertTrue(all(h[:300]==records[0][:300] for h in records))
        self.assertEqual(room.check,600)
        users[3].sock.abort()
        self.wait(lambda:host.match.paused)
        users[3].retry.stop()
        list(room.players.values())[3]['deadline'] = time.monotonic()-1
        takeover = room.turn
        self.relay.pulse()
        self.wait(lambda:'CPU · Normal' in host.overlay.text() and
                  all(u.match.frame > takeover + 8 for u in users[:3]))
        for user in users[:3]:
            h = user.match.process.history
            self.assertEqual(h[takeover-1][2],0)
            self.assertEqual(h[takeover],(takeover,[100,101,102,NEUTRAL],8))
            self.assertEqual(h[takeover+8][2],8)
        # Force another mismatch after the handoff and compare full replay logs.
        self.wait(lambda:room.check==900,8)
        self.assertEqual(len(records),11)
        for user in users[:3]:
            self.assertEqual(user.match.process.history[:600],records[-1][:600])
            self.assertEqual(user.match.process.history[takeover][2],8)
        # Return after a checkpoint and more than the old 160-frame backlog.
        returning = users[3]
        self.wait(lambda:room.turn-returning.match.received>160)
        returning.reconnect()
        self.wait(lambda: any(p['status']=='sync' for p in room.players.values()))
        self.wait(lambda:all(u.match and u.match.frame>930 for u in users),10)
        self.assertEqual(returning.index,3)
        self.assertEqual(room.check,1200)
        self.assertEqual(returning.match.process.history[:930],host.match.process.history[:930])
        self.assertEqual(returning.match.process.history[929][2],0)
        returning.match.awaiting_turn.emit(8)
        self.assertIn('Next turn',returning.overlay.text())
        returning.match.awaiting_turn.emit(0)
        self.assertNotIn('Next turn',returning.overlay.text())
        host.end(True)
        self.wait(lambda:all(not u.match for u in users) and len(host.rows)==4)
        self.assertFalse(host.overlay.isVisible())
        self.assertFalse(host.hand.isVisible())
        self.assertEqual(host.host,1)
        self.assertTrue(users[1].start.isVisible())

    @unittest.skipUnless(os.getenv('ONLINE_GAME'),'requires the game and USA image')
    def test_native(self):
        if disc := os.getenv("ONLINE_DISC"):
            launcher.settings_file().write_text(json.dumps({
                "disc": str(Path(disc).resolve()), "scale": 1, "volume": 0, "msaa": 1
            }))
        real = launcher.subprocess.Popen
        def launch(cmd,**kwargs):
            if '--window' in cmd:
                path = Path(os.environ['ONLINE_PREVIEW'])/str(len(processes))
                path.mkdir()
                kwargs['cwd'] = path
                if os.getenv("ONLINE_HIDDEN") == "1":
                    cmd += ["--hide-until-frame", "50000", "--unthrottled-until-frame", "1550", "--no-audio"]
                cmd += ['--screenshot-at','270,550,750,1280,2600']
                processes.append(cmd)
            return real(cmd,**kwargs)
        processes = []
        real_send = online.Online.send
        def bot_send(room,op,*args):
            if op=='pad':
                f,pad = args
                if room.index==0:
                    button = 4 if (any(n<=f<n+8 for n in (440,560,650,740))
                                   or (f>=950 and (f-950)%65<8)) else 0
                else:
                    button = 128 if 445<=f<453 else 4 if 520<=f<528 else 0
                args = (f, (pad|65535) & ~button)
            real_send(room,op,*args)
        self.enterContext(patch.object(online.Online,'send',bot_send))
        with patch.object(launcher.LauncherModel,'executable',return_value=Path(os.environ['ONLINE_GAME'])), \
                patch.object(launcher.subprocess,'Popen',side_effect=launch):
            a,b = self.pair()
            a.start.click()
            def reached_capture():
                if len(processes) == 2:
                    for player in (a, b):
                        if player.window.process is None:
                            self.fail(f"Game stopped during capture: {player.status.text()}")
                return all(o.match and o.match.frame >= 2630 for o in (a, b))

            self.wait(reached_capture, timeout=int(os.getenv("ONLINE_TIMEOUT", "95")))
            print('Frames',a.match.frame,b.match.frame,flush=True)
            for i in range(5):
                name = f'screenshot-{i:03}.ppm'
                root = Path(os.environ['ONLINE_PREVIEW'])
                self.assertEqual((root/'0'/name).read_bytes(),(root/'1'/name).read_bytes())
            a.window._stop_game()
            self.wait(lambda:all(w.process is None for w in self.windows),10)
            self.assertTrue(all(not r[2] for r in a.rows))


if __name__ == '__main__':
    unittest.main()
