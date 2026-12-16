"""Qt window states and actual closing dialogs; host taskbar needs Windows."""
import unittest
from test_qt_shell import QApplication

if QApplication:
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QDialog, QPushButton
    from trainer_qt import Desktop, DATA, init_font, load_dataset, load_voice


@unittest.skipUnless(QApplication, "PySide6-Essentials отсутствует")
class FullscreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        init_font()

    def setUp(self):
        self.window = Desktop(load_dataset(DATA), load_voice(DATA / "chomik_phrases.json"))
        self.page = self.window.studio

    def tearDown(self):
        self.page.show_home()
        self.window.close()
        self.window.deleteLater()
        QTest.qWait(20)

    def test_default_f11_restore_and_windowed_override(self):
        self.window.open()
        QTest.qWait(40)
        self.assertTrue(self.window.isFullScreen())
        self.assertEqual(self.window.geometry(), self.window.screen().geometry())
        self.assertTrue(self.window.exit_button.isVisible())
        self.assertTrue(self.page.controls["unit0"].hasFocus())
        self.window.activateWindow()
        QTest.keyClick(self.window, Qt.Key.Key_F11)
        QTest.qWait(50)
        self.assertFalse(self.window.isFullScreen())
        self.assertFalse(self.window.isMaximized())
        QTest.keyClick(self.window, Qt.Key.Key_F11)
        QTest.qWait(50)
        self.assertTrue(self.window.isFullScreen())
        self.window.close()
        self.window.open(windowed=True)
        QTest.qWait(30)
        self.assertFalse(self.window.isFullScreen())

    def test_fullscreen_geometry_keeps_navigation_and_exit_visible(self):
        self.window.open()
        if self.window.width() < 1250 or self.window.height() < 770:
            self.skipTest("Для проверки 16:10 нужен стенд с большим экраном.")
        module = self.page.book.modules[0]
        actions = (self.page.show_home, lambda: self.page.show_module(module),
                   lambda: self.page.show_study(0), lambda: self.page.new_quiz())
        for transition in actions:
            transition()
            QTest.qWait(20)
            viewport = self.window.viewport()
            self.assertTrue(viewport.rect().contains(self.window.exit_button.geometry()))
            self.assertEqual(self.window.horizontalScrollBar().maximum(), 0)
            self.assertEqual(self.window.verticalScrollBar().maximum(), 0)
        answer = self.page.controls["answer"]
        answer.setText("test")
        QTest.keyClick(answer, Qt.Key.Key_F11)
        QTest.qWait(40)
        self.assertFalse(self.window.isFullScreen())
        self.assertEqual(answer.text(), "test")
        QTest.keyClick(answer, Qt.Key.Key_F11)
        QTest.qWait(40)
        self.assertTrue(self.window.isFullScreen())
        self.assertEqual(answer.text(), "test")

    def test_quiz_close_cancel_then_confirm(self):
        self.window.open()
        QTest.qWait(15)
        self.page.show_module(self.page.book.modules[0])
        self.page.new_quiz()
        answer = self.page.controls["answer"]
        answer.setText("test")
        checked = []

        def answer_dialog(label):
            dialog = self.app.activeModalWidget()
            checked.append(isinstance(dialog, QDialog) and
                           bool(dialog.windowFlags() & Qt.WindowType.FramelessWindowHint))
            if dialog is not None:
                for button in dialog.findChildren(QPushButton):
                    if button.text() == label:
                        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
                        return
                dialog.reject()

        QTimer.singleShot(40, lambda: answer_dialog("Продолжить занятие"))
        self.window.exit_button.click()
        QTest.qWait(30)
        self.assertTrue(self.window.isVisible())
        self.assertEqual(self.page.quiz.processed, 0)
        self.assertEqual(answer.text(), "test")
        self.assertTrue(answer.hasFocus())
        QTimer.singleShot(40, lambda: answer_dialog("Закрыть приложение"))
        self.assertTrue(self.window.close())  # Also the native close path.
        self.assertFalse(self.window.isVisible())
        self.assertEqual(checked, [True, True])
