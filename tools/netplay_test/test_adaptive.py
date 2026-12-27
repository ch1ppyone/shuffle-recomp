import unittest
from adaptive import Playout


class PlayoutTest(unittest.TestCase):
    def feed(self, seconds, count):
        for _ in range(count):
            old = self.pad.depth
            self.pad.observe(seconds)
            # Changing delay must never invert two consecutive deadlines.
            self.assertTrue(-0.02001 <= self.pad.depth-old <= 0.10001)

    def test_jitter_and_recovery(self):
        self.pad = Playout(5)
        self.feed(.054,240)
        self.assertEqual(self.pad.depth,4)
        self.feed(.180,1)
        self.assertEqual(self.pad.depth,4)
        self.feed(.154,150)
        self.assertEqual(self.pad.depth,10)
        self.feed(.054,100)
        self.assertEqual(self.pad.depth,10)
        self.feed(.054,850)
        self.assertEqual(self.pad.depth,4)

    def test_bound(self):
        self.pad = Playout(2)
        self.feed(2,600)
        self.assertEqual(self.pad.depth,45)
