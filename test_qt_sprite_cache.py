"""Rendering cache is bounded while original timing stays in SpritePlayer."""
import unittest
from test_qt_shell import QApplication

if QApplication:
    from chomik import STATES
    from qt_chomik import Avatar


@unittest.skipUnless(QApplication, "PySide6-Essentials отсутствует")
class SpriteCacheTests(unittest.TestCase):
    def test_limit_with_every_state_and_recent_reuse(self):
        app = QApplication.instance() or QApplication([])
        avatar = Avatar()
        for state in STATES:
            avatar.gesture(state)
            self.assertFalse(avatar._pixmap.isNull(), state)
            self.assertLessEqual(avatar.player.cache_bytes, avatar.player.CACHE_BYTES)
        avatar.gesture("idle")
        if avatar._sample_scale == 2:
            recent = ("idle", 0)
            pixmap = avatar.player.hq_frames[recent]
            self.assertLessEqual(avatar.player._hq_cache_bytes, avatar.player.HQ_CACHE_BYTES)
            avatar.gesture("idle")
            self.assertIs(avatar.player.hq_frames[recent], pixmap)
        else:
            recent = next(reversed(avatar.player.sheets))
            pixmap = avatar.player.sheets[recent]
            avatar.gesture("idle")
            self.assertIs(avatar.player.sheets[recent], pixmap)
        avatar.stop()
