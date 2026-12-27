"""Independent input sampling and adaptive playout for two local clients."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"launcher"))
from playout import Playout
from queue import Queue
from threading import Barrier, Thread
from time import perf_counter as now

from buffered import BufferedPad, wait_until

HZ = 60
STEP = 1 / HZ


class SessionClock:
    def __init__(self):
        self.ready = Barrier(2, action=self.begin, timeout=15)

    def begin(self):
        self.epoch = now() + 0.05


class AdaptivePad(BufferedPad):
    def __init__(self, *args, clock):
        super().__init__(*args)
        self.clock = clock
        # A render stall must not stop timestamping arrivals and inflate the estimate.
        self.incoming = Queue(64)
        self.playout = Playout(self.delay)
        self.depths = []
        self.sampler = Thread(target=self.sample, daemon=True)

    def sample(self):
        for target in range(self.delay, self.frames):
            source = target - self.delay
            wait_until(self.clock.epoch + source * STEP)
            sampled = now()
            self.sent[target] = sampled
            self.outgoing.put((sampled + self.half, [target, self.read(self.player,source)]),
                              timeout=10)

    def exchange(self, frame):
        if frame == 0:
            self.sender.start()
            self.receiver.start()
            self.clock.ready.wait()
            self.sampler.start()
        source = frame - self.delay
        depth = self.playout.depth
        self.depths.append(depth)
        deadline = self.clock.epoch + (source + depth) * STEP
        wait_until(deadline)
        requested = now()
        if source < 0:
            self.rows.append((frame,requested,0,0,0))
            return [0,0]
        ready, packet = self.incoming.get(timeout=12)
        if not packet or packet[0] != frame:
            raise RuntimeError(('out of order',frame,packet))
        wait_until(ready)
        applied = now()
        sent = self.sent.pop(frame)
        self.rows.append((frame,applied,(ready-sent)*1000,(applied-sent)*1000,
                          max(0,ready-requested)*1000))
        self.playout.observe(ready - (self.clock.epoch + source*STEP))
        if packet[1:] != [self.read(i,source) for i in range(2)]:
            raise RuntimeError(('input mismatch',frame,packet))
        return packet[1:]

    def finish(self, work):
        self.sampler.join(5)
        if self.sampler.is_alive():
            raise RuntimeError('sampler did not finish')
        result = super().finish(work)
        with (work/'depth.tsv').open('w') as stream:
            for frame,depth in enumerate(self.depths):
                print(frame,round(depth,3),sep='\t',file=stream)
        visible = self.depths[1550:]
        result.update(depth_range=[min(visible),max(visible)],final_depth=visible[-1])
        return result
