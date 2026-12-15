"""Delay inputs enough to absorb jitter without predicting or skipping commands."""
from collections import deque
from math import ceil

HZ = 60


class Playout:
    def __init__(self, ticks):
        self.window = deque(maxlen=120)
        self.target = ticks
        self.depth = float(ticks)
        self.stable = 0
        self.jitter = 0.0
        self.previous = None
        self.hold = 0
        self.stalls = 0

    def reset_timing(self):
        self.previous = None
        self.window.clear()
        self.stable = 0
        self.jitter = 0.0

    def underrun(self, seconds):
        # Reliable WebSockets retransmit lost data. Increase the margin on
        # the first late input instead of waiting for a full sample window.
        self.stalls += 1
        self.hold = 90
        self.target = min(45, max(self.target+2, ceil(seconds*HZ)+1))
        self.depth = min(self.target, self.depth+2)

    def observe(self, seconds):
        ticks = max(0.,min(45.,seconds*HZ))
        if self.previous is not None:
            self.jitter += (abs(ticks-self.previous)-self.jitter)/16
        self.previous = ticks
        self.window.append(ticks)
        high = sorted(self.window)[-max(1,len(self.window)//50)]
        needed = min(45,max(2,ceil(high+min(5.,2*self.jitter)+0.4)))
        if self.hold:
            self.hold -= 1
        if needed > self.target:
            self.target = needed
            self.stable = 0
        elif needed < self.target and not self.hold and len(self.window)>=60:
            self.stable += 1
            if self.stable >= 60:
                self.target -= 1
                self.stable = 0
        else:
            self.stable = 0
        self.depth += max(-0.02,min(0.35,self.target-self.depth))
