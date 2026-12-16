"""Mascot behaviors driven through Qt without a real-minute wait."""
import unittest
from test_qt_shell import QApplication
if QApplication:
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from trainer_qt import Desktop, DATA, init_font, load_dataset, load_voice


@unittest.skipUnless(QApplication, "PySide6-Essentials отсутствует")
class PersonalityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        init_font()

    def setUp(self):
        self.w = Desktop(load_dataset(DATA), load_voice(DATA/"chomik_phrases.json"))
        self.w.resize(1536,960)
        self.w.show()
        self.p = self.w.studio
        self.p.show_module(self.p.book.modules[0])
        self.person = self.p.personality
        self.now = 0
        self.person.clock = lambda: self.now
        self.person.reset()

    def tearDown(self):
        self.p.show_home()
        self.w.close()
        self.w.deleteLater()
        QTest.qWait(20)

    def test_idle_quiz_wakes_on_key_and_preserves_input(self):
        self.p.new_quiz()
        self.person.reset()
        answer = self.p.controls["answer"]
        answer.setText("test")
        self.now = 31
        self.person.check()
        self.assertIn(self.p.speech, self.p.voice.events["idle_bored"])
        self.now = 53
        self.person.check()
        self.assertIn(self.p.speech, self.p.voice.events["idle_sleep"])
        self.assertNotEqual(self.p.avatar.player.state,"sleep_enter")
        self.now = 58.2
        self.person.check()
        self.assertNotEqual(self.p.avatar.player.state,"sleep_enter")
        self.now = 58.3
        self.person.check()
        self.assertEqual(self.p.avatar.player.state,"sleep_enter")
        self.assertEqual(self.person.opacity,1.0)
        self.person.start_sleep_loop()
        self.assertEqual(self.p.avatar.player.state,"sleep_loop")
        self.person.fade.setCurrentTime(400)
        self.assertTrue(0 < self.person.opacity < 1)
        self.person.fade.setCurrentTime(self.person.fade.duration())
        self.assertAlmostEqual(self.person.opacity, 0.0)
        self.assertEqual(answer.text(),"test")
        QTest.keyClicks(answer,"ing")
        self.assertEqual(self.p.avatar.player.state,"wake")
        self.assertAlmostEqual(self.person.opacity,0.0)
        self.person.wake_finished()
        self.person.fade.setCurrentTime(self.person.fade.duration())
        self.assertIn(self.p.speech, self.p.voice.events["idle_wake"])
        self.assertEqual(self.person.opacity,1.0)
        self.assertEqual(answer.text(),"testing")
        self.assertEqual(self.p.quiz.processed,0)

    def test_click_throttle_study_current_example_and_no_priority_override(self):
        self.p.show_study(0)
        self.p.avatar.player._calm()
        initial = self.p.speech
        avatar = self.p.avatar
        target = next(QPoint(x,y) for y in range(10,avatar.height(),12)
                      for x in range(10,avatar.width(),12) if avatar.hit(QPoint(x,y)))
        QTest.mouseClick(avatar,Qt.MouseButton.LeftButton,pos=target)
        self.assertIn(self.p.speech,self.p.voice.events["mascot_press"])
        self.assertEqual(self.person.original[0],initial)
        old = self.person.last_motion
        self.person.press()
        self.assertEqual(self.person.last_motion,old)
        self.p.move_study(1)
        self.person.restore()
        self.assertEqual(self.p.speech,self.p.module.cards[1].example)
        self.p.new_quiz()
        self.p.controls["answer"].setText(self.p.quiz.current.en)
        self.p.submit()
        self.now = 3
        self.person.press()
        self.assertTrue(self.p.reacting)
        self.assertEqual(self.person.last_motion,old)

    def test_streak_milestones_no_finale_and_reset(self):
        self.p.new_quiz()
        for i in range(1,11):
            self.p.controls["answer"].setText(self.p.quiz.current.en)
            self.p.submit()
            if i in (3,5,10):
                self.assertIn(self.p.speech,self.p.voice.events[f"streak_{i}"])
                self.assertGreater(self.p.avatar._stars,0)
                self.assertIsNone(self.p.finale.started)
            self.p.finish_feedback(self.p.generation)
        self.p.submit("")
        self.assertEqual(self.p.streak,0)
        self.assertEqual(self.p.avatar._stars,0)
