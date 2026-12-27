"""Frame-indexed input delay for the two-player loopback harness."""
from queue import Queue
from statistics import median, quantiles
from threading import Thread
from time import perf_counter as now, sleep


def wait_until(deadline):
    remaining = deadline - now()
    if remaining > 0:
        sleep(remaining)


class BufferedPad:
    def __init__(self, sock, player, frames, delay, rtt, read):
        self.sock, self.player, self.read = sock, player, read
        self.frames, self.delay = frames, delay
        self.half = rtt / 2000
        self.outgoing = Queue(delay + 2)
        self.incoming = Queue(delay + 2)
        self.sent = {}
        self.rows = []
        self.sender = Thread(target=self.transmit, daemon=True)
        self.receiver = Thread(target=self.receive, daemon=True)

    def transmit(self):
        for _ in range(self.delay, self.frames):
            deadline, packet = self.outgoing.get()
            wait_until(deadline)
            self.sock.emit('buttons', packet)

    def receive(self):
        for expected in range(self.delay, self.frames):
            event, data = self.sock.receive(timeout=15)
            if event != 'inputs' or data[0] != expected:
                self.incoming.put((0, None))
                return
            # Delivery time includes the simulated return path. Allow further
            # messages to arrive while this one is still in flight.
            self.incoming.put((now() + self.half, data))

    def exchange(self, frame):
        if frame == 0:
            self.sender.start()
            self.receiver.start()
            self.start = now()
        wait_until(self.start + frame / 60)
        sampled = now()
        target = frame + self.delay
        if target < self.frames:
            self.sent[target] = sampled
            self.outgoing.put((sampled + self.half, [target, self.read(self.player,frame)]), timeout=10)
        if frame < self.delay:
            self.rows.append((frame,sampled,0,0,0))
            return [0,0]
        ready, packet = self.incoming.get(timeout=12)
        if not packet or packet[0] != frame:
            raise RuntimeError(('out of order',frame,packet))
        wait_until(ready)
        applied = now()
        sent = self.sent.pop(frame)
        self.rows.append((frame,applied,(ready-sent)*1000,(applied-sent)*1000,
                          max(0,ready-sampled)*1000))
        pair = packet[1:]
        if pair != [self.read(i,frame-self.delay) for i in range(2)]:
            raise RuntimeError(('input mismatch',frame,pair))
        return pair

    def finish(self, work):
        self.sender.join(5)
        self.receiver.join(5)
        if self.sent or self.sender.is_alive() or self.receiver.is_alive():
            raise RuntimeError('incomplete exchange')
        with (work/'timing.tsv').open('w') as stream:
            print('tick','applied_s','exchange_ms','input_ms','late_ms',sep='\t',file=stream)
            for row in self.rows:
                print(*row,sep='\t',file=stream)
        rows = self.rows[1550:]
        def stats(index):
            values = [r[index] for r in rows]
            return [round(median(values),2),round(quantiles(values,n=100,method='inclusive')[94],2)]
        return dict(ticks=len(rows),hz=round((len(rows)-1)/(rows[-1][1]-rows[0][1]),3),
                    exchange_ms=stats(2),input_ms=stats(3),
                    late=sum(r[4]>0 for r in rows),late_over_1ms=sum(r[4]>1 for r in rows),
                    worst_late_ms=round(max(r[4] for r in rows),2))
