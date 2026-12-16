"""Inspect Windows ICO contents in Qt; no native Windows claims."""
import unittest
from test_qt_shell import QApplication
from windows_brand import ICON

if QApplication:
    from PySide6.QtGui import QIcon
    from trainer_qt import Desktop, DATA, load_dataset, load_voice


@unittest.skipUnless(QApplication, "PySide6-Essentials отсутствует")
class BrandTests(unittest.TestCase):
    def test_icon_embeds_all_requested_sizes_and_transparency(self):
        app = QApplication.instance() or QApplication([])
        icon = QIcon(str(ICON))
        self.assertEqual({(s.width(), s.height()) for s in icon.availableSizes()},
                         {(n, n) for n in (16, 24, 32, 48, 64, 128, 256)})
        logo = icon.pixmap(256, 256).toImage()
        self.assertEqual((logo.width(), logo.height()), (256, 256))
        self.assertTrue(logo.hasAlphaChannel())
        self.assertEqual(logo.pixelColor(0, 0).alpha(), 0)
        self.assertEqual(logo.pixelColor(128, 128).alpha(), 0)
        window = Desktop(load_dataset(DATA), load_voice(DATA / "chomik_phrases.json"))
        self.assertEqual(window.windowIcon().availableSizes(), icon.availableSizes())
        window.close()
