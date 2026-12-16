"""Regression: a result family stays active, individual answers still settle."""
import unittest
from test_qt_shell import QApplication
from trainer_core import Quiz

if QApplication:
    from PySide6.QtTest import QTest
    from trainer_qt import Desktop, DATA, init_font, load_dataset, load_voice


@unittest.skipUnless(QApplication, "PySide6-Essentials отсутствует")
class ResultEmotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        init_font()

    def setUp(self):
        self.window = Desktop(load_dataset(DATA), load_voice(DATA / "chomik_phrases.json"))
        self.window.resize(1536, 960)
        self.window.show()
        self.page = self.window.studio
        self.avatar = self.page.avatar
        self.page.show_module(self.page.book.modules[0])

    def tearDown(self):
        self.page.show_home()
        self.window.close()
        self.window.deleteLater()
        QTest.qWait(20)

    def publish(self, correct, total, fallback=False, early=False):
        self.page.start_quiz(Quiz(self.page.module.cards[:total]))
        if fallback:
            # Exercise the normal high/excellent sprite fallback independently
            # from the real final-form path covered in test_qt_finale.
            self.page.finale.prepare = lambda: False
        for i in range(total - int(early)):
            quiz = self.page.quiz
            quiz.submit(quiz.current.en if i < correct else "-")
        if early:
            self.page.quiz.finish_early()
        self.page.publish_results()

    def monitor(self):
        transitions = []
        play = self.avatar.player.play

        def log(name, *args, **kw):
            transitions.append(name)
            return play(name, *args, **kw)

        self.avatar.player.play = log
        after = self.avatar.after
        # The real Qt events and frames still run; accelerate the time budget
        # to cross multiple animation cycles in each regression test.
        self.avatar.after = lambda _ms, callback, *args: after(2, callback, *args)
        return transitions

    def wait(self, predicate):
        for _ in range(150):
            if predicate():
                return
            QTest.qWait(12)
        self.fail("Result animation did not reach the expected loop")

    def test_poor_opens_crying_and_never_plays_neutral_again(self):
        transitions = self.monitor()
        self.publish(1, 6)
        start = transitions.index("crying")
        QTest.qWait(250)
        self.assertEqual(set(transitions[start:]), {"crying"})
        self.assertTrue(self.avatar.player.repeat)
        self.assertTrue(self.avatar._timer.isActive())
        self.page.controls["retry"].click()
        self.assertEqual(self.page.stage, "quiz")
        cut = len(transitions)
        QTest.qWait(60)
        self.assertFalse({"crying", "sad"}.intersection(transitions[cut:]))

    def test_medium_thinks_on_repeat_and_no_stale_result_after_navigation(self):
        motions = self.monitor()
        self.publish(3, 5)
        self.wait(lambda: self.avatar.player.state == "thinking" and self.avatar.player.repeat is True)
        start = motions.index("thinking")
        self.assertEqual(set(motions[start:]), {"thinking"})
        frame = self.avatar.grab().toImage()
        self.wait(lambda: frame != self.avatar.grab().toImage())
        self.page.controls["home"].click()
        self.assertEqual(self.avatar.player.mode, "home")

    def test_good_and_perfect_fallback_keep_positive_family(self):
        motions = self.monitor()
        for correct, total in ((4, 5), (5, 5)):
            self.page.show_module(self.page.book.modules[0])
            self.publish(correct, total, fallback=True)
            pose = "happy" if correct < total else "celebration"
            start = len(motions)-1
            QTest.qWait(120)
            self.assertEqual(set(motions[start:]), {pose})
            self.assertTrue(self.avatar.player.repeat)
            self.assertEqual(self.avatar._result_nod_at is not None, pose == "happy")
        self.page.controls["new"].click()
        self.assertEqual(self.avatar.player.mode, "quiz")

    def test_early_notice_is_temporary_but_thoughtfulness_stays(self):
        motions = self.monitor()
        self.publish(3, 6, early=True)
        self.assertEqual(self.page.result_event, "medium")
        start = motions.index("confused")
        self.wait(lambda: self.avatar.player.repeat is True)
        self.assertEqual(motions[start], "confused")
        self.assertEqual(set(motions[start + 1:]), {"thinking"})
        self.assertEqual(self.page.quiz.processed, 5)

    def test_per_answer_feedback_still_returns_to_background(self):
        transitions = self.monitor()
        self.page.start_quiz(Quiz(self.page.module.cards[:4]))
        self.page.controls["answer"].setText("not-an-accepted-word")
        self.page.controls["send"].click()
        mark = transitions.index("wrong")
        self.wait(lambda: not self.page.reacting)
        self.assertIn("idle", transitions[mark + 1:])
        self.assertEqual(self.page.stage, "quiz")
