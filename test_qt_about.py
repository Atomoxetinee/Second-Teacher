"""The credit dialog is custom, keyboard reachable and isolated to the home screen."""
import unittest
from test_qt_shell import QApplication
if QApplication:
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QLabel
    from trainer_qt import Desktop, DATA, init_font, load_dataset, load_voice
    from qt_about import AboutDialog, APP_VERSION


@unittest.skipUnless(QApplication, "PySide6-Essentials отсутствует")
class AboutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        init_font()

    def test_credit_visible_and_keyboard_modal_does_not_change_home(self):
        w = Desktop(load_dataset(DATA),load_voice(DATA/"chomik_phrases.json"))
        w.resize(1536,960)
        w.show()
        QTest.qWait(20)
        page = w.studio
        link = page.controls["about"]
        self.assertTrue(link.isVisible())
        self.assertEqual(w.verticalScrollBar().maximum(),0)
        self.assertGreater(link.y(),page.controls["unit9"].geometry().bottom())
        before = page.generation
        inspected = []

        def close():
            box = self.app.activeModalWidget()
            ok = isinstance(box, AboutDialog) and box.isModal() and bool(
                box.windowFlags() & Qt.WindowType.FramelessWindowHint)
            if box:
                words = " ".join(child.text() for child in box.findChildren(QLabel))
                ok = ok and all(value in words for value in (
                    "Терентьева Аглая Михайловна", "Иркитова Элина Эркеновна",
                    "Студентки группы ИПМбд01-23", "Инженерная академия РУДН",
                    "Второй учитель", "программированию на Python", "Москва · 2026", APP_VERSION,
                ))
                QTest.keyClick(box, Qt.Key.Key_Escape)
            inspected.append(ok)

        QTimer.singleShot(60,close)
        link.setFocus()
        QTest.keyClick(link,Qt.Key.Key_Return)
        self.assertEqual(inspected,[True])
        self.assertEqual(page.stage,"home")
        self.assertEqual(page.generation,before)
        self.assertFalse(page.dialog_open)
        w.close()
        w.deleteLater()
        QTest.qWait(20)
