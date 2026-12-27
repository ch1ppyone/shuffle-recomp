"""Drive the native game's pad pipe from a clock independent of rendering."""
import math
import re
import struct
import sqlite3
import threading
import time

from PyQt6.QtCore import QObject, QTimer, Qt, pyqtSignal

if __package__:
    from .relay import CHECK_INTERVAL, HISTORY, NEUTRAL, PAGE
    from .playout import Playout
else:
    from relay import CHECK_INTERVAL, HISTORY, NEUTRAL, PAGE
    from playout import Playout


class Match(QObject):
    request = pyqtSignal(int,object,object)
    failed = pyqtSignal(str)
    awaiting_turn = pyqtSignal(int)
    cards = pyqtSignal(str)
    atlas = pyqtSignal(bytes)
    base = pyqtSignal(str)
    fixed = pyqtSignal(int,object)

    def __init__(self, process, count, ping, send, path, parent, restore=None):
        super().__init__(parent)
        self.process, self.count, self.send = process, count, send
        self.clock = Playout(min(40,math.ceil(ping*0.06)+2))
        self.frame = self.seq = self.received = 0
        self.waiting = self.running = self.closed = False
        self.pad = NEUTRAL
        self.inputs = {}
        self.outgoing = {}
        # CPU handoffs belong to the agreed frame, never to a presence update.
        self.cpu_ports = 0
        self.catch_target = None
        self.record = struct.Struct('<B' + 'Q'*count)
        self.journal = bytearray()
        self.offline = self.paused = False
        self.digest = self.replay_cursor = None
        self.restoring = False
        self.saves = None
        if restore:
            self.saves, self.journal, self.expected = restore
            if self.expected is not None:
                self.restoring = True
                self.frame = self.seq = self.received = self.saves.frame
                self.replay_cursor = 0
        self.repaired = False
        self.path = path
        self.last = time.monotonic()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.step)
        self.page_mask = ''
        self.fixing = False
        self.stalled = False
        self.base.connect(self.set_base)
        self.fixed.connect(self.after_fix)
        self.request.connect(self.sample)
        self.timer.start(3)
        self.attach(process)

    def attach(self, process):
        self.process = process
        threading.Thread(target=self.read, args=(process,), daemon=True).start()

    def read(self, process):
        with process.stderr as pipe, self.path.open('ab',buffering=0) as log:
            for line in pipe:
                if self.closed or process is not self.process:
                    return
                if line.startswith(b'SSFACES '):
                    if len(line.strip())==8+480*72*4:
                        self.atlas.emit(bytes.fromhex(line[8:].decode('ascii')))
                elif line.startswith(b'SSHAND '):
                    self.cards.emit(line[7:].strip().decode('ascii'))
                elif line.startswith(b'SSBASE '):
                    self.base.emit(line[7:].strip().decode('ascii'))
                elif line.startswith(b'SSFIX '):
                    _,frame,digest = line.split()
                    self.fixed.emit(int(frame),int(digest))
                elif line.startswith(b'SSWAIT '):
                    self.awaiting_turn.emit(int(line.split()[1]))
                elif line.startswith(b'SSPAD '):
                    if self.closed or process is not self.process:
                        return
                    try:
                        frame, bits, digest = map(int, line.split()[2:])
                    except ValueError:
                        self.failed.emit('Incompatible game executable. Rebuild the online game.')
                        return
                    self.request.emit(frame, bits, digest)
                else:
                    log.write(line)

    def set_base(self, mask):
        self.page_mask = mask if re.fullmatch('[a-f0-9]{512}',mask) else ''

    def report(self):
        if not self.offline and not self.fixing:
            extra = [self.page_mask] if self.page_mask else []
            self.send('check',self.frame,self.digest,*extra)

    def repair(self, frame, target, mask):
        if (self.digest is None or self.fixing or frame!=self.frame or self.repaired
                or type(target) is not int or not 0<=target<2**64 or not isinstance(mask,str)
                or not re.fullmatch('[a-f0-9]{512}',mask)):
            raise ValueError
        self.fixing = True
        self.write(0xffffffff,(frame,target,mask))

    def after_fix(self, frame, digest):
        if self.closed or not self.fixing or frame!=self.frame:
            return
        self.fixing = False
        self.digest = digest
        self.page_mask = ''
        self.report()

    def write(self, frame, pads):
        try:
            self.process.stdin.write((' '.join(map(str, (frame,*pads)))+'\n').encode())
            self.process.stdin.flush()
            return True
        except (OSError,ValueError):
            self.failed.emit('The game closed.')
            return False

    def replay(self):
        if self.digest is None or self.repaired:
            raise ValueError
        self.repaired = True
        self.replay_cursor = 0
        self.waiting = False
        self.digest = None
        self.last = time.monotonic()

    def verified(self, frame):
        if frame != self.frame or self.digest is None:
            raise ValueError
        if self.saves:
            try:
                self.saves.commit(frame,self.digest,self.journal)
            except (sqlite3.Error,OSError,ValueError) as exc:
                self.parent().save_error(exc)
        self.digest = None
        self.repaired = False
        self.rebase()

    def rebase(self):
        self.last = time.monotonic()
        self.clock.reset_timing()
        self.stalled = False
        if self.running:
            self.start = self.last - (self.frame + self.clock.depth)/60

    def sample(self, frame, bits, digest):
        if self.closed:
            return
        if self.replay_cursor is not None:
            if frame != self.replay_cursor:
                self.failed.emit('Replay frame out of order.')
                return
            if frame < self.frame:
                self.replay_cursor += 1
                self.last = time.monotonic()
                self.write(frame, self.record.unpack_from(self.journal, frame*self.record.size))
                return
            self.replay_cursor = None
        if self.waiting or frame != self.frame:
            self.failed.emit('Game input order changed.')
            return
        self.waiting, self.pad = True, bits
        if self.restoring:
            if digest!=self.expected:
                self.failed.emit('Saved state did not match the replay. The original save is intact.')
                return
            self.send('loaded',digest)
        elif frame == 0:
            self.send('loaded')
        elif frame % CHECK_INTERVAL == 0 and (not self.catch_target or frame == self.catch_target):
            self.digest = digest
            if not self.offline:
                self.report()
        self.step()

    def go(self):
        if not self.waiting or self.running:
            raise ValueError
        self.running = True
        self.restoring = False
        self.last = time.monotonic()
        self.start = self.last - self.frame/60
        self.step()

    def catch_up(self, target):
        if (not self.offline or not self.running or type(target) is not int or
                target % CHECK_INTERVAL or not self.frame <= target <= self.frame + HISTORY + 600):
            raise ValueError
        self.catch_target = target
        self.offline = False
        self.outgoing.clear()
        self.seq = self.received
        self.repaired = False
        self.rebase()
        if self.digest is not None and target == self.frame:
            self.report()
        else:
            self.digest = None
            self.step()

    def history(self, start, rows, more):
        if (not self.catch_target or start != self.received or not isinstance(rows,list) or type(more)!=bool
                or not 1 <= len(rows) <= PAGE or start+len(rows) > self.catch_target+91):
            raise ValueError
        for pads,mask in rows:
            self.store(pads,mask)
        self.seq = self.received
        if more and self.received < self.catch_target:
            self.send('more')
        self.step()

    def caught(self, seq):
        if (self.catch_target != self.frame or self.digest is None or
                self.received != seq or self.seq != seq):
            raise ValueError
        self.catch_target = None
        self.rebase()

    def store(self,pads,cpu_ports):
        if (type(cpu_ports) is not int or not 0 <= cpu_ports < (1 << self.count) - 1
                or not isinstance(pads,list) or len(pads)!=self.count
                or any(type(v) is not int or not 0<=v<2**64 or
                       (cpu_ports & (1 << i) and v != NEUTRAL) for i,v in enumerate(pads))):
            raise ValueError
        self.cpu_ports = cpu_ports
        self.inputs[self.received] = (cpu_ports,*pads)
        self.received += 1

    def receive(self, f, pads, cpu_ports):
        if (not self.running or self.catch_target or type(f) is not int or f != self.received
                or f >= self.seq or type(cpu_ports) is not int or cpu_ports & (1 << self.parent().index)):
            raise ValueError
        self.store(pads,cpu_ports)
        self.outgoing.pop(f, None)
        delay = time.monotonic()-self.start-f/60
        if self.stalled and f==self.frame:
            self.clock.underrun(delay)
            self.stalled = False
        self.clock.observe(delay)
        self.step()

    def step(self):
        if self.closed:
            return
        now = time.monotonic()
        if self.offline or self.paused:
            return
        # No pad traffic arrives during disc boot. Start the shorter stall timer at go().
        timeout = 60 if self.running else 180
        if self.repaired or self.restoring:
            timeout = 600
        if now - self.last > timeout:
            self.failed.emit('Timed out waiting for the game or another player.')
            return
        if not self.running or self.digest is not None or self.replay_cursor is not None:
            return
        tick = (now-self.start)*60
        if not self.catch_target and self.waiting and self.frame not in self.inputs and tick >= self.frame+self.clock.depth:
            self.stalled = True
        # A long transport stall must not turn into a burst of synthetic input.
        if not self.catch_target and tick > self.seq+8:
            self.start = now-self.seq/60
            tick = self.seq
        while not self.catch_target and self.seq <= tick and self.seq-self.frame < 64:
            self.outgoing[self.seq] = self.pad
            self.send('pad',self.seq,self.pad)
            self.seq += 1
        if self.waiting and self.frame in self.inputs and (self.catch_target or tick >= self.frame+self.clock.depth):
            pads = self.inputs.pop(self.frame)
            if not self.write(self.frame, pads):
                return
            self.journal.extend(self.record.pack(*pads))
            self.last = now
            self.waiting = False
            self.frame += 1

    def stop(self):
        self.closed = True
        self.timer.stop()
        try:
            self.process.stdin.close()
        except OSError:
            pass
