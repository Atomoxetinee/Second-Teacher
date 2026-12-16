"""Exercise study, exam, settings and results with fake audible endpoints."""
from unittest.mock import Mock
import unittest
from test_qt_shell import QApplication
from trainer_core import Quiz

if QApplication:
    from PySide6.QtCore import QObject, QTimer, Signal
    from PySide6.QtTest import QTest
    from trainer_qt import Desktop, DATA, init_font, load_dataset, load_voice
    from qt_settings import SettingsDialog

    class VoiceSpy(QObject):
        speaking_changed = Signal(bool)
        status_changed = Signal(str)
        state = "ready"

        def __init__(self):
            super().__init__()
            self.say = Mock()
            self.prepare = Mock()
            self.set_volume = Mock()
            self.close = Mock()
            self.stop = Mock()


@unittest.skipUnless(QApplication, "PySide6-Essentials отсутствует")
class AudioGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        init_font()

    def setUp(self):
        self.voice, self.sound = VoiceSpy(), Mock()
        self.w = Desktop(load_dataset(DATA), load_voice(DATA / "chomik_phrases.json"),
                         speech=self.voice, sound=self.sound)
        self.w.resize(1536, 960)
        self.w.show()
        self.page = self.w.studio
        self.page.show_module(self.page.book.modules[0])
        QTest.qWait(25)

    def tearDown(self):
        self.page.show_home()
        self.w.close()
        self.w.deleteLater()
        QTest.qWait(15)

    def test_only_study_speaks_word_and_example_auto_off_then_on(self):
        self.page.show_study(0)
        first = self.page.module.cards[0]
        self.voice.say.assert_not_called()
        self.page.controls["say_word"].click()
        self.voice.say.assert_called_once_with(first.en)
        self.page.controls["say_example"].click()
        self.voice.say.assert_called_with(first.example)
        self.w.settings.update("autoplay", True)
        self.page.controls["next"].click()
        self.voice.say.assert_called_with(self.page.module.cards[1].en)
        self.voice.say.reset_mock()
        stops = self.voice.stop.call_count
        self.page.controls["dict"].click()
        self.assertGreater(self.voice.stop.call_count,stops)
        self.assertEqual(self.page.stage,"quiz")
        self.voice.say.assert_not_called()
        self.page.speak_word()
        self.page.speak_example()
        self.voice.say.assert_not_called()

    def test_modal_preserves_input_controls_typing_and_fullscreen(self):
        self.page.new_quiz()
        answer = self.page.controls["answer"]
        QTest.keyClicks(answer, "test")
        self.sound.play.assert_any_call("type")
        modal = []

        def setup():
            dlg = self.app.activeModalWidget()
            modal.append(isinstance(dlg, SettingsDialog))
            dlg.widgets["typing_enabled"].setChecked(False)
            dlg.widgets["music_enabled"].setChecked(False)
            dlg.widgets["voice_volume"].setValue(43)
            dlg.widgets["fullscreen"].setChecked(True)
            dlg.accept()

        QTimer.singleShot(60, setup)
        self.w.settings_button.click()
        self.assertEqual(modal,[True])
        self.assertTrue(self.w.isFullScreen())
        self.assertEqual(answer.text(),"test")
        self.assertEqual(self.page.quiz.processed,0)
        self.voice.set_volume.assert_called_with(43)
        self.sound.set_volume.assert_any_call("music",0)
        self.sound.play.reset_mock()
        QTest.keyClicks(answer,"ing")
        self.sound.play.assert_not_called()

    def test_feedback_and_fanfare_align_to_published_result(self):
        self.page.start_quiz(Quiz(self.page.module.cards[:1]))
        self.page.controls["answer"].setText(self.page.quiz.current.en)
        self.page.controls["send"].click()
        self.sound.play.assert_any_call("correct")
        self.page.finish_feedback(self.page.generation)
        self.assertEqual(self.page.stage,"results")
        self.sound.play.assert_any_call("finish")
        self.assertFalse(any(c.args==("finale",) for c in self.sound.play.call_args_list))
        self.page.finale.started -= 2
        self.page.finale.tick()
        self.sound.play.assert_any_call("finale",hold=self.page.finale.confetti_seconds)
        self.page.show_results()
        self.assertEqual(sum(c.args==("finale",) for c in self.sound.play.call_args_list),1)
        self.page.show_home()
        self.sound.cancel_finale.assert_called()
