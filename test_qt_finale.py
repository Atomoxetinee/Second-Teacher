"""Full Qt results reveal lifecycle, including a real paint and timer smoke test."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    from trainer_qt import Desktop, DATA, init_font, load_dataset, load_voice
    from qt_finale import REVEAL_AT, cutout, scene_reward
except ImportError:
    QApplication = None

from trainer_core import Quiz


@unittest.skipUnless(QApplication, "PySide6-Essentials отсутствует")
class FinaleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        init_font()

    def setUp(self):
        self.events = load_voice(DATA/"chomik_phrases.json")
        self.window = Desktop(load_dataset(DATA), self.events)
        self.window.resize(1536, 960)
        self.window.show()
        self.page = self.window.studio
        self.page.show_module(self.page.book.modules[0])
        self.now = 10.0
        self.page.finale.clock = lambda: self.now
        QTest.qWait(20)

    def tearDown(self):
        self.page.show_home()
        self.window.close()
        self.window.deleteLater()
        QTest.qWait(10)

    def deliver(self, total, processed, correct, retry=False):
        self.page.start_quiz(Quiz(self.page.module.cards[:total]))
        if retry:
            self.page.session.append(())
        for i in range(processed):
            q = self.page.quiz
            q.submit(q.current.en if i < correct else "-")
        if processed < total:
            self.page.quiz.finish_early()
        self.page.publish_results()

    def advance(self, seconds):
        self.now += seconds
        QTest.qWait(85)  # exercise Qt's real timer and paint pipeline

    def test_exact_threshold_even_when_display_could_round_to_70(self):
        self.assertIsNone(scene_reward(69, 100))
        self.assertIsNone(scene_reward(699, 1000))
        self.assertIsNone(scene_reward(0, 0))
        self.assertEqual(scene_reward(7, 10), "high")
        self.deliver(10, 10, 7)
        self.assertEqual(self.page.result_event, "medium")
        self.assertEqual(self.page.finale.kind, "high")
        self.assertEqual(self.page.avatar.player.state, "happy")
        self.advance(REVEAL_AT + .05)
        formatted = [line.format(correct=7, remaining=3) for line in self.events["medium"]]
        self.assertIn(self.page.speech, formatted)
        self.page.new_quiz()
        self.deliver(6, 6, 4)
        self.assertEqual(self.page.result_event, "medium")
        self.assertFalse(self.page.finale.timer.isActive())
        self.page.new_quiz()
        self.deliver(5, 5, 2)
        self.assertEqual(self.page.result_event, "low")
        self.assertFalse(self.page.finale.timer.isActive())

    def test_original_cutout_and_visible_motion(self):
        q = cutout()
        self.assertEqual(q.pixelColor(0, 0).alpha(), 0)
        self.assertGreater(q.pixelColor(q.width() // 2, q.height() // 2).alpha(), 240)
        self.deliver(4, 4, 4)
        finale = self.page.finale
        self.assertFalse(finale.revealed)
        self.assertTrue(self.page.avatar.isVisible())
        self.assertTrue(finale.timer.isActive())
        self.advance(REVEAL_AT + .27)
        self.assertTrue(finale.revealed)
        self.assertFalse(self.page.avatar.isVisible())
        self.assertGreaterEqual(finale.confetti_seconds, 4)
        self.assertLessEqual(finale.confetti_seconds, 6)
        self.assertTrue(finale.particles)
        self.assertIn(self.page.speech, self.events["all_correct"])
        a = finale.grab().toImage()
        self.advance(.35)
        self.assertNotEqual(a, finale.grab().toImage())
        self.advance(finale.confetti_seconds)
        self.assertFalse(finale.particles)
        still_live = finale.grab().toImage()
        self.advance(.8)
        self.assertNotEqual(still_live, finale.grab().toImage())
        self.assertTrue(self.page.controls["new"].isEnabled())

    def test_early_partial_score_stays_partial_and_starts_with_confusion(self):
        self.deliver(7, 3, 3, retry=True)
        self.assertEqual(self.page.result_event, "all_correct")
        self.assertTrue(self.page.quiz.ended_early)
        self.assertEqual((self.page.quiz.correct_count, self.page.quiz.total), (3, 7))
        self.assertEqual(self.page.controls["table"].model().rowCount(), 3)
        self.assertEqual(self.page.avatar.player.state, "confused")
        self.assertIn(self.page.speech, self.events["dictation_ended_early"])
        self.advance(REVEAL_AT + .05)
        self.assertFalse(self.page.finale.revealed)
        self.advance(.9)
        self.assertTrue(self.page.finale.revealed)
        self.assertIn(self.page.speech, self.events["all_correct"])

    def test_retry_revisit_cancel_and_new_quiz(self):
        self.deliver(3, 3, 3, retry=True)
        finale = self.page.finale
        self.assertEqual(finale.kind, "corrections")
        self.advance(REVEAL_AT + .15)
        self.assertIn(self.page.speech, self.events["corrections_success"])
        self.page.show_results()
        self.assertTrue(finale.revealed)
        self.assertFalse(finale.particles)
        self.page.new_quiz()
        self.assertFalse(finale.isVisible())
        self.assertFalse(finale.timer.isActive())
        self.assertIsNone(finale.started)
        self.assertTrue(self.page.avatar.isVisible())
        self.assertEqual(self.page.quiz.processed, 0)
        self.advance(10)
        self.assertTrue(self.page.avatar.isVisible())
        self.assertEqual(self.page.stage, "quiz")
