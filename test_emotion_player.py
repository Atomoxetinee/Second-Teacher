"""Timer and sheet tests without opening a native window."""
from unittest.mock import Mock, patch
import unittest

from chomik import SpritePlayer


class EmotionPlayerTests(unittest.TestCase):
    def test_cancelled_callback_does_not_render_old_frame(self):
        class Label(Mock):
            sequence = 0
            jobs = {}
            def after(self, interval, callback, *args):
                self.sequence += 1
                self.jobs[self.sequence] = callback, args
                return self.sequence
            def after_cancel(self, job):
                self.jobs.pop(job, None)

        image = Mock()
        image.width.return_value = 4096
        image.height.return_value = 4096
        with patch('chomik.tk.PhotoImage', return_value=image):
            label = Label()
            player = SpritePlayer(label)
            player.play('happy', repeat=True)
            saved_job = player.job
            old_callback, args = label.jobs[saved_job]
            player.play('thinking', repeat=True)
            current = player.job
            self.assertNotEqual(saved_job, current)
            self.assertNotIn(saved_job, label.jobs)
            before = image.tk.call.call_count
            old_callback(*args)
            self.assertEqual(image.tk.call.call_count, before)
            self.assertEqual(player.job, current)
            player.stop()
            self.assertFalse(label.jobs)
            self.assertIsNone(player.job)
