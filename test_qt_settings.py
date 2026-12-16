"""Preferences persistence and actual Qt control behaviour."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    from qt_settings import DEFAULTS, Settings, SettingsDialog
except ImportError:
    QApplication = None


@unittest.skipUnless(QApplication, "PySide6-Essentials отсутствует")
class SettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_bad_values_and_atomic_roundtrip(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "settings.json"
            path.write_text('{"music_volume":77,"voice_volume":101,"fullscreen":0,"other":2}')
            model = Settings.load(path)
            self.assertEqual(model.data, dict(DEFAULTS, music_volume=77))
            self.assertTrue(model.update("autoplay", True))
            self.assertTrue(Settings.load(path).data["autoplay"])
            self.assertTrue(model.reset())
            self.assertEqual(Settings.load(path).data, DEFAULTS)

    def test_dialog_controls_keyboard_defaults_escape(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "config" / "settings.json"
            model = Settings.load(path)
            events = []
            dialog = SettingsDialog(None, model, lambda *pair: events.append(pair))
            dialog.show()
            QTest.qWait(20)
            self.assertTrue(dialog.isModal())
            self.assertTrue(dialog.windowFlags() & Qt.WindowType.FramelessWindowHint)
            QTest.keyClick(dialog.widgets["music_volume"], Qt.Key.Key_Right)
            QTest.keyClick(dialog.widgets["autoplay"], Qt.Key.Key_Space)
            self.assertIn(("music_volume", 25), events)
            self.assertIn(("autoplay", True), events)
            dialog._reset()
            self.assertEqual(model.data, DEFAULTS)
            self.assertEqual(Settings.load(path).data, DEFAULTS)
            QTest.keyClick(dialog, Qt.Key.Key_Escape)
            self.assertFalse(dialog.isVisible())
