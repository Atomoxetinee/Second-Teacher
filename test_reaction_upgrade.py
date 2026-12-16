"""Regression tests for full-cycle feedback and timer cancellation."""
from unittest.mock import Mock, patch
import unittest

from chomik import SpritePlayer
from lesson_feedback import answer_reaction, result_reaction
from test_live_animation import Clock


class ReactionUpgradeTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.image = Mock()
        self.image.width.return_value = self.image.height.return_value = 4096
        patcher = patch("chomik.tk.PhotoImage", return_value=self.image)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.player = SpritePlayer(self.clock, clock=lambda: self.clock.now/1000)
        spec = (None, 3, 10, 110, True, False)
        for key in ("crying", "wrong", "skipped", "happy", "celebration", "greeting",
                    "thinking", "confused", "calm_turn"):
            self.player.emotions[key] = (key,) + spec[1:]

    def test_regular_feedback_duration_and_variation(self):
        plans = [answer_reaction("answer_correct", i) for i in range(1, 7)]
        self.assertTrue(all(1500 <= ms <= 2500 for _, ms in plans))
        self.assertTrue(all(a != b for a,b in zip(plans, plans[1:])))
        self.assertNotEqual(answer_reaction("answer_wrong", 0)[0],
                            answer_reaction("answer_skipped", 0)[0])
        self.assertGreater(result_reaction("all_correct")[1], max(ms for _, ms in plans))

    def test_low_result_plays_all_frames_then_returns_to_idle(self):
        self.player.set_mode("results")
        clips, duration = result_reaction("low")
        finish = Mock()
        before = self.image.tk.call.call_count
        self.player.gesture(clips, duration, on_finish=finish)
        self.clock.run(1000)
        self.assertEqual(self.player.state, "crying")
        finish.assert_not_called()
        self.clock.run(duration-1001)
        self.assertEqual(self.image.tk.call.call_count - before, 30)
        self.clock.run(1)
        finish.assert_called_once_with()
        self.assertEqual(self.player.state, "idle")
        self.assertEqual(self.clock.max_pending, 1)

    def test_navigation_cancels_pending_completion_and_remaining_clips(self):
        self.player.set_mode("quiz")
        clips, duration = answer_reaction("answer_correct", 4)
        finish = Mock()
        self.player.gesture(clips, duration, on_finish=finish)
        self.clock.run(400)
        self.player.set_mode("module")
        self.clock.run(duration)
        finish.assert_not_called()
        self.assertEqual(self.player.state, "idle")
        self.assertEqual(self.clock.max_pending, 1)
