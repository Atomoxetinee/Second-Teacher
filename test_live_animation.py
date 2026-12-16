"""Simulate minutes of Tk animation without a real display or sleeps."""
import heapq
import random
import unittest
from unittest.mock import Mock, patch

from chomik import SpritePlayer


class Clock:
    def __init__(self):
        self.now = self.seq = 0
        self.queue = []
        self.pending = {}
        self.max_pending = 0

    def after(self, delay, cb, *args):
        self.seq += 1
        self.pending[self.seq] = cb, args
        self.max_pending = max(self.max_pending, len(self.pending))
        heapq.heappush(self.queue, (self.now + delay, self.seq))
        return self.seq

    def after_cancel(self, job):
        self.pending.pop(job, None)

    def run(self, ms):
        end = self.now + ms
        while self.queue and self.queue[0][0] <= end:
            self.now, job = heapq.heappop(self.queue)
            if job in self.pending:
                cb, args = self.pending.pop(job)
                cb(*args)
        self.now = end

    def config(self, **_kw):
        pass


class LiveAnimationTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        image = Mock()
        image.width.return_value = image.height.return_value = 4096
        patcher = patch("chomik.tk.PhotoImage", return_value=image)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.player = SpritePlayer(self.clock, rng=random.Random(44),
                                   clock=lambda: self.clock.now / 1000)
        self.image = image
        # The fake image allows the state machine to be exercised independently
        # of the resource-verification test and the live Tk test.
        spec = (None, 3, 3, 100, False, False)
        for k in ("calm_turn", "thinking", "sleep_enter", "sleep_loop", "wake",
                  "read_enter", "read_loop", "read_exit", "wrong", "skipped"):
            self.player.emotions[k] = (k,) + spec[1:]

    def test_idle_for_four_minutes_and_no_repeats(self):
        p = self.player
        chosen = []
        start = p.play
        def log(state, *args, **kw):
            if state in ("calm_turn", "thinking"):
                chosen.append(state)
            return start(state, *args, **kw)
        p.play = log
        p.set_mode("home")
        self.clock.run(240_000)
        self.assertGreater(self.image.tk.call.call_count, 100)
        self.assertGreater(len(chosen), 4)
        self.assertTrue(all(x != y for x, y in zip(chosen, chosen[1:])))
        self.assertEqual(self.clock.max_pending, 1)

    def test_card_refresh_sleep_and_wake(self):
        p = self.player
        p.set_mode("study")
        job = p.job
        p.set_mode("study")
        p.touch()
        self.assertEqual(p.job, job)
        self.clock.run(72_000)
        self.assertEqual(p.state, "sleep_loop")
        p.set_mode("quiz")
        self.assertEqual(p.state, "wake")
        self.clock.run(1_000)
        self.assertEqual(p.state, "idle")
        before = self.image.tk.call.call_count
        self.clock.run(100_000)
        self.assertGreater(self.image.tk.call.call_count - before, 100)
        self.assertIn(p.state, {"idle", "thinking", "calm_turn"})
        self.assertEqual(self.clock.max_pending, 1)

    def test_gesture_cancel_and_return(self):
        p = self.player
        p.set_mode("quiz")
        p.gesture("wrong", 900)
        self.assertEqual(p.state, "wrong")
        self.clock.run(900)
        self.assertEqual(p.state, "idle")
        p.gesture("skipped", 900)
        job = p.job
        self.assertEqual(p.state, "skipped")
        p.set_mode("module")
        self.assertNotIn(job, self.clock.pending)
        p.stop()
        self.clock.run(2000)
        self.assertEqual(self.clock.pending, {})
