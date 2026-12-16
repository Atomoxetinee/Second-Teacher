"""QA for the packaged optional 2× sprite frames and unmodified layout."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtCore import QPointF
from PySide6.QtGui import QImage, QColor
from PySide6.QtWidgets import QApplication

from chomik import STATES
from qt_chomik import Avatar, HQ_DIR


class SpriteHQ(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_asset_geometry_lru_and_fallback(self):
        avatar = Avatar()
        avatar.resize(400, 420)
        avatar.show()
        for state in STATES:
            avatar.gesture(state)
            self.assertFalse(avatar._pixmap.isNull(), state)
            self.assertEqual(avatar._sample_scale, 2, state)
            self.assertLessEqual(avatar.player.cache_bytes+avatar.player._hq_cache_bytes, 20*1024*1024)
        avatar.gesture("idle")
        hit = next(QPointF(x,y) for y in range(10,420,6) for x in range(10,400,6)
                   if avatar.hit(QPointF(x,y)))
        size = avatar._pixmap.size()
        with TemporaryDirectory() as missing,patch("qt_chomik.HQ_DIR",Path(missing)):
            legacy_path, cols, count, ms, repeat, original = avatar.player.emotions["idle"]
            legacy_path = Path(missing) / "fixture.png"
            legacy_sheet = QImage(cols * (size.width() // 2), 128 * ((count + cols - 1) // cols),
                                  QImage.Format.Format_ARGB32)
            legacy_sheet.fill(QColor("orange"))
            self.assertTrue(legacy_sheet.save(str(legacy_path)))
            avatar.player.emotions["idle"] = legacy_path, cols, count, ms, repeat, original
            avatar.player._hq_layouts.clear()
            avatar.player.hq_frames.clear()
            avatar.player._hq_cache_bytes = 0
            avatar.gesture("idle")
            self.assertEqual(avatar._sample_scale,1)
            self.assertEqual(avatar._pixmap.width()*2,size.width())
            self.assertEqual(avatar._pixmap.height()*2,size.height())
            self.assertTrue(avatar.hit(hit))
        avatar.close()
        avatar.stop()

    def test_every_timing_index_has_prepared_asset(self):
        from chomik import NEW_ASSETS, read_emotion_manifest
        for state, (_,cols,count,ms,repeat,original) in read_emotion_manifest(NEW_ASSETS).items():
            for i in range(count):
                frame = QImage(str(HQ_DIR / state / f"{i:03}.webp"))
                self.assertIn(frame.width(), (256, 288), (state, i))
                self.assertEqual(frame.height(), 256, (state, i))
                self.assertTrue(frame.hasAlphaChannel(), (state, i))


if __name__=="__main__":
    unittest.main()
