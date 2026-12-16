"""Integration tests of real Qt controls, without opening a native Windows desktop."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

try:
    from PySide6.QtCore import Qt, QPoint, QEvent
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    from trainer_qt import Desktop, DATA, init_font, load_dataset, load_voice
except ImportError:
    QApplication = None

from lesson_feedback import answer_feedback
from trainer_core import Quiz


@unittest.skipUnless(QApplication, "PySide6-Essentials отсутствует")
class QtShellTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        init_font()

    def setUp(self):
        self.window = Desktop(load_dataset(DATA),load_voice(DATA/"chomik_phrases.json"))
        self.window.resize(1536,960)
        self.window.show()
        self.page = self.window.studio
        QTest.qWait(20)

    def tearDown(self):
        self.page.show_home()
        self.window.close()
        self.window.deleteLater()
        QTest.qWait(10)

    def click(self,key):
        widget = self.page.controls[key]
        QTest.mouseClick(widget,Qt.MouseButton.LeftButton, pos=QPoint(widget.width()//2,widget.height()//2))
        QTest.qWait(10)

    def release(self):
        QTest.qWait(20)
        self.page.finish_feedback(self.page.generation)

    def test_all_ten_clickable_cards_progress_and_examples(self):
        for i,module in enumerate(self.page.book.modules):
            self.click(f"unit{i}")
            self.assertIs(self.page.module,module)
            self.click("mode0")
            self.assertEqual(self.page.stage,"study")
            self.assertEqual(self.page.speech,module.cards[0].example)
            self.assertEqual(self.page.speech_second,module.cards[0].example_ru)
            self.assertTrue(module.cards[0].part_of_speech)
            motion = self.page.avatar.player.generation
            self.click("next")
            self.assertEqual(self.page.avatar.player.generation,motion)
            self.assertEqual(self.page.speech,module.cards[1].example)
            self.click("home")

    def test_real_enter_and_buttons_partial_score(self):
        self.click("unit0")
        self.click("mode1")
        self.assertEqual(self.page.quiz.total,6)
        answer = self.page.controls["answer"]
        self.assertTrue(answer.hasFocus())
        self.assertFalse(self.page.controls["finish"].isEnabled())
        answer.setText(self.page.quiz.current.en)
        QTest.keyClick(answer,Qt.Key.Key_Return)
        QApplication.sendEvent(answer,QKeyEvent(QEvent.Type.KeyPress,Qt.Key.Key_Return,
                                                  Qt.KeyboardModifier.NoModifier,"",True,1))
        self.assertEqual(self.page.quiz.processed,1)
        self.assertFalse(self.page.controls["skip"].isEnabled())
        answer.setText("можно печатать")
        self.assertTrue(answer.hasFocus())
        self.release()
        self.click("skip")
        self.assertEqual(answer_feedback(self.page.quiz.results[-1]),"answer_skipped")
        self.release()
        self.click("finish")
        self.assertEqual(self.page.stage,"results")
        self.assertTrue(self.page.quiz.ended_early)
        self.assertEqual((self.page.quiz.correct_count,self.page.quiz.processed,self.page.quiz.total),(1,2,6))
        self.assertEqual(self.page.avatar.player.state,"confused")
        self.assertEqual(self.page.controls["table"].model().rowCount(),2)
        self.click("retry")
        self.assertEqual((self.page.quiz.total,self.page.quiz.processed),(1,0))
        self.assertIn(self.page.quiz.current.en, {r.card.en for r in self.page.session[0] if not r.correct})

    def test_partial_finish_does_not_add_pending_answer_twice(self):
        module = self.page.book.modules[0]
        self.page.show_module(module)
        self.page.start_quiz(Quiz(module.cards[:4]))
        self.page.finish_partial()
        self.assertEqual(self.page.quiz.processed, 0)
        self.page.controls["answer"].setText(self.page.quiz.current.en)
        self.click("send")
        self.release()
        self.page.controls["answer"].setText(self.page.quiz.current.en)
        self.page.finish_partial()
        self.page.finish_partial()
        self.assertEqual(len(self.page.session), 1)
        self.assertEqual(self.page.quiz.processed, 1)
        self.assertTrue(self.page.quiz.ended_early)

    def test_skip_is_distinct_alternates_and_keeps_next_question_usable(self):
        self.click("unit0")
        self.page.start_quiz(Quiz(self.page.module.cards[:4]))
        avatar = self.page.avatar
        answer = self.page.controls["answer"]
        self.click("skip")
        first_line = self.page.speech
        first_variant = avatar._skip_variant
        self.assertIn(first_line, self.page.voice.events["answer_skipped"])
        self.assertEqual(self.page.quiz.processed, 1)
        self.assertEqual(answer_feedback(self.page.quiz.results[-1]), "answer_skipped")
        self.assertIsNotNone(avatar._skip_started)
        self.assertTrue(answer.hasFocus())
        self.assertTrue(self.page.controls["send"].isEnabled())
        self.assertTrue(self.page.controls["skip"].isEnabled())
        self.click("skip")
        self.assertEqual(self.page.quiz.processed, 2)
        self.assertNotEqual(first_line, self.page.speech)
        self.assertNotEqual(first_variant, avatar._skip_variant)
        QTest.qWait(1060)
        self.assertIsNotNone(avatar._skip_started)
        for _ in range(60):
            if avatar._skip_started is None:
                break
            QTest.qWait(35)
        self.assertIsNone(avatar._skip_started)
        self.assertIn(avatar.player.state, {"idle", "calm_turn"})
        self.assertEqual(self.page.quiz.processed, 2)

    def test_next_answer_interrupts_skip_and_last_skip_reaches_results(self):
        self.click("unit0")
        self.page.start_quiz(Quiz(self.page.module.cards[:3]))
        avatar = self.page.avatar
        self.click("skip")
        answer = self.page.controls["answer"]
        answer.setText(self.page.quiz.current.en)
        QTest.keyClick(answer,Qt.Key.Key_Return)
        self.assertIsNone(avatar._skip_started)
        self.assertEqual(avatar.player.state, "happy")
        self.assertEqual(self.page.quiz.processed, 2)
        self.assertTrue(self.page.reacting)
        self.release()
        self.click("skip")
        self.assertEqual(self.page.stage, "quiz")
        self.assertTrue(self.page.reacting)
        self.assertEqual(self.page.quiz.processed, 3)
        self.assertIsNotNone(avatar._skip_started)
        for _ in range(100):
            if self.page.stage == "results":
                break
            QTest.qWait(35)
        self.assertEqual(self.page.stage, "results")
        self.assertIsNone(avatar._skip_started)
        self.assertEqual(self.page.controls["table"].model().rowCount(), 3)
        self.assertEqual(self.page.quiz.correct_count, 1)

    def test_live_full_reaction_returns_to_idle_and_then_results(self):
        self.click("unit0")
        self.page.start_quiz(Quiz(self.page.module.cards[:1]))
        self.page.controls["answer"].setText(self.page.quiz.current.en)
        self.click("send")
        self.assertEqual(self.page.stage,"quiz")
        self.assertTrue(self.page.reacting)
        QTest.qWait(850)
        self.assertEqual(self.page.stage,"quiz")
        until = 0
        while self.page.stage != "results" and until < 4000:
            QTest.qWait(40)
            until += 40
        self.assertEqual(self.page.stage,"results")
        self.assertEqual(self.page.result_event,"all_correct")
        self.assertFalse(self.page.controls["retry"].isEnabled())
        self.assertTrue(self.page.finale.timer.isActive())
        self.assertFalse(self.page.avatar._pixmap.isNull())
        self.click("result_home")
        self.assertFalse(self.page.finale.timer.isActive())
        self.assertEqual(self.page.avatar.player.mode,"home")

    def test_narrow_home_grid_and_full_wide_home(self):
        self.assertEqual(self.page.ncols,5)
        self.assertEqual(self.window.horizontalScrollBar().maximum(),0)
        self.assertEqual(self.window.verticalScrollBar().maximum(),0)
        self.window.resize(920,640)
        QTest.qWait(130)
        self.assertEqual(self.page.ncols,3)
        self.assertEqual(self.window.horizontalScrollBar().maximum(),0)
        self.assertGreater(self.window.verticalScrollBar().maximum(),0)
