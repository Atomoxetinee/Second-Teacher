"""Qt renderer for the already tested original sprite scheduler."""
from collections import OrderedDict
from math import pi, sin
from pathlib import Path
import random
from time import monotonic

from PySide6.QtCore import QPointF, QRectF, QTimer, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from chomik import ASSETS, NEW_ASSETS, SpritePlayer, SpriteIOError, read_emotion_manifest

HQ_DIR = ASSETS.parent / "chomik_hq"
HQ_SCALE = 2


class _HqLayout:
    """Expose the compact grid geometry without opening a duplicated atlas."""
    def __init__(self, path, width):
        self.legacy_path = path
        self.grid_width = width

    def width(self):
        return self.grid_width

    def copy(self, x, y, w, h):
        # A full source checkout retains the original compact illustrations.
        # If a slim portable copy is damaged, the rest of the GUI still runs.
        return QPixmap(str(self.legacy_path)).copy(x, y, w, h)


class _Player(SpritePlayer):
    external_sleep = True  # One Qt coordinator owns the inactivity threshold.
    CACHE_BYTES = 14 * 1024 * 1024
    HQ_CACHE_BYTES = 6 * 1024 * 1024

    def __init__(self, avatar):
        self.label = avatar
        self.directory = Path(ASSETS)
        self.emotions = read_emotion_manifest(NEW_ASSETS)
        self.job = self.state = self.repeat = self.mode = self.last_background = None
        self.generation = 0
        self.sheets = OrderedDict()
        self.hq_frames = OrderedDict()
        self._hq_cache_bytes = 0
        self._hq_layouts = {}
        self._compact_source = False
        self.clock = monotonic
        self.activity_at = self.clock()
        self.rng = random.Random()
        self.scale = 1
        self.frame = _Frame(avatar)

    def _sheet(self, path, cols, count, original):
        if not original:
            if self.state not in self._hq_layouts:
                folder = HQ_DIR / self.state
                first = QPixmap(str(folder / "000.webp"))
                if (first.width() in (128 * HQ_SCALE, 144 * HQ_SCALE)
                        and first.height() == 128 * HQ_SCALE
                        and (folder / f"{count-1:03}.webp").is_file()):
                    self._hq_layouts[self.state] = _HqLayout(path, cols * (first.width() // HQ_SCALE))
                    self._cache_hq((self.state, 0), first)
                else:
                    self._hq_layouts[self.state] = None
            layout = self._hq_layouts[self.state]
            if layout is not None:
                self._compact_source = True
                return layout
        if path in self.sheets:
            self._compact_source = not original
            self.sheets.move_to_end(path)
            return self.sheets[path]
        image = QPixmap(str(path))
        width = 144 if not original and image.width() == cols * 144 else 128
        _, _, end_x, _ = self.coordinates(min(cols, count) - 1, cols, original, width)
        _, _, _, end_y = self.coordinates(count - 1, cols, original, width)
        if image.isNull() or image.width() < end_x or image.height() < end_y:
            raise SpriteIOError("Некорректный лист анимации")
        cost = self._sheet_cost(image)
        if cost <= self.CACHE_BYTES:
            while self.cache_bytes + cost > self.CACHE_BYTES:
                self.sheets.popitem(last=False)
            self.sheets[path] = image
        self._compact_source = not original
        return image

    def hq_frame(self, x, y, width, height, sheet):
        """Load a single pre-rendered 2× frame; use the original if unavailable."""
        if not self._compact_source:
            return None
        cols = sheet.width() // width
        number = (y // height) * cols + x // width
        key = self.state, number
        if key in self.hq_frames:
            self.hq_frames.move_to_end(key)
            return self.hq_frames[key]
        candidate = QPixmap(str(HQ_DIR / self.state / f"{number:03}.webp"))
        if candidate.isNull() or (candidate.width(), candidate.height()) != (width * HQ_SCALE, height * HQ_SCALE):
            return None
        self._cache_hq(key, candidate)
        return candidate

    def _cache_hq(self, key, candidate):
        prior = self.hq_frames.pop(key, None)
        if prior is not None:
            self._hq_cache_bytes -= self._sheet_cost(prior)
        cost = self._sheet_cost(candidate)
        while self.hq_frames and self._hq_cache_bytes + cost > self.HQ_CACHE_BYTES:
            _, previous = self.hq_frames.popitem(last=False)
            self._hq_cache_bytes -= self._sheet_cost(previous)
        if cost <= self.HQ_CACHE_BYTES:
            self.hq_frames[key] = candidate
            self._hq_cache_bytes += cost

    @staticmethod
    def _sheet_cost(image):
        return image.width() * image.height() * image.depth() // 8

    @property
    def cache_bytes(self):
        return sum(self._sheet_cost(image) for image in self.sheets.values())


class _Frame:
    def __init__(self, widget):
        self.widget = widget
        self.tk = self  # Match only the copy operation used by SpritePlayer.

    def blank(self):
        self.widget._pixmap = QPixmap()

    def call(self, _frame, _op, sheet, _from, x, y, x1, y1, _to, to_x, to_y, *_zoom):
        width, height = x1-x, y1-y
        hq = self.widget.player.hq_frame(x, y, width, height, sheet)
        self.widget._pixmap = hq if hq is not None else sheet.copy(x, y, width, height)
        self.widget._sample_scale = HQ_SCALE if hq is not None else 1
        self.widget._offset = to_x, to_y


class Avatar(QWidget):
    """Original Chomik with a stable 144:134 logical sprite viewport."""
    SKIP_MS = 1760
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self._stars = 0
        self._pixmap = QPixmap()
        self._offset = (0, 0)
        self._sample_scale = 1
        self._skip_variant = -1
        self._skip_started = self._result_nod_at = None
        self._call = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._tick)
        self.player = _Player(self)

    def sizeHint(self):
        return QSize(240, 224)

    def _tick(self):
        call, self._call = self._call, None
        if call is not None:
            callback, args = call
            callback(*args)

    def after(self, ms, callback, *args):
        self._call = callback, args
        self._timer.start(max(1, ms))
        return self._timer

    def after_cancel(self, _job):
        self._timer.stop()
        self._call = None

    def config(self, *, image, text):
        if not image:
            self._pixmap = QPixmap()
        self.update()

    def set_mode(self, mode):
        self._skip_started = self._result_nod_at = None
        self._stars = 0
        self.player.set_mode(mode)

    def gesture(self, state, duration_ms=None, on_finish=None):
        self._skip_started = None
        self._stars = 0
        self.player.gesture(state, duration_ms, on_finish)

    def hold_result(self, pose, opening=(), duration_ms=None):
        """Keep the result emotion on the existing sprite timer until navigation."""
        def hold():
            if self.player.mode == "results":
                self._result_nod_at = monotonic() if pose == "happy" else None
                self.player.play(pose, repeat=True, restart=True, ping_pong=pose != "happy")

        if opening:
            self.player.gesture(opening, duration_ms, hold, return_to_idle=False)
        else:
            hold()

    def react_to_skip(self, on_finish):
        """Alternate a recoil and an exaggerated lean, keeping the original sprite."""
        self._skip_variant = (self._skip_variant+1) % 2
        self._skip_started = monotonic()

        def calm():
            self._skip_started = None
            self.update()
            on_finish()

        # Two copies give 20 redraws through the existing single-shot timer.
        self.player.gesture(("idle", "idle"), self.SKIP_MS, calm)

    def touch(self):
        self.player.touch()

    def stop(self):
        self._skip_started = self._result_nod_at = None
        self._stars = 0
        self.player.stop()

    def hit(self, point):
        if self._pixmap.isNull():
            return False
        scale = min(self.width()/144, self.height()/134)
        if scale <= 0:
            return False
        dx, dy = self._offset
        x = int(((point.x()-(self.width()-144*scale)/2)/scale-dx) * self._sample_scale)
        y = int(((point.y()-(self.height()-134*scale)/2)/scale-dy) * self._sample_scale)
        return (0 <= x < self._pixmap.width() and 0 <= y < self._pixmap.height()
                and self._pixmap.toImage().pixelColor(x, y).alpha() >= 128)

    def streak_stars(self, count):
        self._stars = count
        self.update()

    def paintEvent(self, _event):
        if self._pixmap.isNull():
            return
        scale = min(self.width()/144, self.height()/134)
        ox = (self.width()-144*scale)/2
        oy = (self.height()-134*scale)/2
        dx, dy = self._offset
        sample = scale / self._sample_scale
        dst = QRectF(ox+dx*scale, oy+dy*scale, self._pixmap.width()*sample,
                     self._pixmap.height()*sample)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._skip_started is None:
            if self._result_nod_at is not None:
                phase = (monotonic()-self._result_nod_at) % 4
                if phase > 3.2:
                    nod = sin(pi*(phase-3.2)/.8)**2
                    pivot = QPointF(ox+79*scale, oy+112*scale)
                    painter.translate(pivot)
                    painter.rotate(3*nod)
                    painter.translate(-pivot)
            painter.drawPixmap(dst, self._pixmap, QRectF(self._pixmap.rect()))
            if self._stars:
                from qt_design import sparkle
                for i in range(self._stars):
                    x = (24, 126, 16, 130, 113)[i]
                    y = (32, 29, 65, 63, 13)[i]
                    sparkle(painter, ox+x*scale, oy+y*scale, (5+i%2)*scale, "#E4A747", 1.3*scale)
            return

        t = min(1.0, max(0.0, (monotonic()-self._skip_started)*1000/self.SKIP_MS))
        # Fast onset, held pose, and a soft return. Anchor under the feet.
        rise = min(1.0, t/.13)
        settle = min(1.0, (1-t)/.37)
        strength = sin(pi*rise/2)**2 * sin(pi*settle/2)**2
        recoil = self._skip_variant == 0
        dx = (0 if recoil else -4)*strength
        dy = (-8 if recoil else -2)*strength
        angle = (5 if recoil else -9)*strength
        painter.save()
        pivot = QPointF(ox+79*scale, oy+116*scale)
        painter.translate(pivot+QPointF(dx*scale, dy*scale))
        painter.rotate(angle)
        painter.scale(1-.05*strength, 1+.08*strength)
        painter.translate(-pivot)
        painter.drawPixmap(dst, self._pixmap, QRectF(self._pixmap.rect()))
        painter.restore()
        # A compact graphic cue reads at small DPI and separates surprise
        # from the bare confused gaze or paw-to-face error reaction.
        ink = QColor("#B47624")
        ink.setAlpha(round(250*strength))
        pen = QPen(ink, 2.8*scale, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)

        def point(x, y):
            return QPointF(ox+x*scale, oy+y*scale)

        if recoil:
            for a, b in (((36, 34),(24, 26)), ((46, 26),(41, 13)), ((30, 45),(17, 43))):
                painter.drawLine(point(*a), point(*b))
        else:
            # Hand-drawn question mark, no dependency on a font glyph.
            mark = QPainterPath(point(114, 18))
            mark.cubicTo(point(114, 10), point(131, 10), point(130, 19))
            mark.cubicTo(point(130, 25), point(122, 25), point(122, 31))
            painter.drawPath(mark)
            painter.drawPoint(point(122, 38))
