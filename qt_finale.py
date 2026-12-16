"""One results-only Chomik reveal. Qt paint transforms keep the source artwork intact."""
from functools import lru_cache
from math import pi, sin
from pathlib import Path
from random import Random
from time import monotonic

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap, QRadialGradient
from PySide6.QtWidgets import QWidget


SOURCE = Path(__file__).parent / "assets/chomik_finale/chomik_final_form.png"
PALETTE = ("#F4C36D", "#97C7E9", "#426B98", "#FFFFFF", "#B37B4E")
REVEAL_AT = 1.17


def scene_reward(correct, processed, retry=False, early=False):
    """Match the exact score, not the percentage rounded for display."""
    if not processed or correct * 10 < processed * 7:
        return None
    if correct != processed:
        return "high"
    # A partial retry can be perfect so far but has not fixed every error.
    return "corrections" if retry and not early else "perfect"


@lru_cache(maxsize=1)
def cutout():
    """Load the pre-cut transparency and crop empty display padding."""
    src = QImage(str(SOURCE))
    if src.isNull() or not src.hasAlphaChannel():
        return QImage()
    # The source raster stays unchanged; preserve padding around the silhouette.
    return src.copy(102, 39, 1183, 1071)


class Finale(QWidget):
    """A non-interactive widget over the right-hand results hero only."""
    def __init__(self, parent, reveal, release, motion, *, clock=monotonic):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.clock = clock
        self.reveal = reveal
        self.release = release
        self.motion = motion
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.pixmap = QPixmap()
        self.started = None
        self.kind = None
        self.pre_delay = 0.0
        self.revealed = False
        self.particles = []
        self.hide()

    def prepare(self):
        if self.pixmap.isNull():
            self.pixmap = QPixmap.fromImage(cutout())
        return not self.pixmap.isNull()

    def start(self, kind, early):
        if not self.prepare():
            return False
        self.kind = kind
        self.pre_delay = 0.9 if early else 0.0
        self.started = self.clock()
        rng = Random(31)
        count = {"high": 38, "corrections": 49, "perfect": 60}[kind]
        self.particles = [(rng.uniform(-1, 1), rng.uniform(-0.88, 0.76),
                           rng.uniform(0, pi*2), rng.uniform(0.65, 1.2),
                           QColor(PALETTE[i % len(PALETTE)])) for i in range(count)]
        self.timer.start(32)
        self.show()
        self.raise_()
        return True

    def stop(self):
        self.timer.stop()
        self.hide()
        self.started = None
        self.kind = None
        self.revealed = False
        self.particles = []
        self.update()

    def settled(self, kind):
        if not self.prepare():
            return False
        self.kind = kind
        self.pre_delay = 0.0
        self.started = self.clock() - REVEAL_AT - self.confetti_seconds
        self.revealed = True
        self.reveal()
        self.release()
        self.timer.start(48)
        self.show()
        self.raise_()
        return True

    @property
    def confetti_seconds(self):
        return {"high": 4.2, "corrections": 4.8, "perfect": 5.3}.get(self.kind, 0)

    @property
    def elapsed(self):
        return self.clock() - self.started - self.pre_delay if self.started is not None else -1

    def tick(self):
        if self.started is None:
            return
        elapsed = self.elapsed
        if not self.revealed:
            if elapsed >= REVEAL_AT:
                self.revealed = True
                self.reveal()
            elif elapsed > 0:
                self.motion(elapsed)
        if self.particles and elapsed >= REVEAL_AT + self.confetti_seconds:
            self.particles.clear()
            self.release()
            self.timer.setInterval(48)
        self.update()

    def paintEvent(self, _event):
        elapsed = self.elapsed
        if self.started is None or elapsed < 0:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        bounds = QRectF(self.rect())
        w, h = bounds.width(), bounds.height()
        painter.setClipRect(bounds)
        frame = elapsed - REVEAL_AT
        pulse = max(0.0, 1.0 - abs(elapsed - REVEAL_AT) / .64)
        if pulse:
            painter.setPen(Qt.PenStyle.NoPen)
            sun = QRadialGradient(QPointF(w*.53, h*.52), min(w,h)*.54)
            sun.setColorAt(0, QColor(255, 213, 124, round(186*pulse)))
            sun.setColorAt(.74, QColor(248, 202, 115, round(85*pulse)))
            sun.setColorAt(1, QColor(248, 202, 115, 0))
            painter.setBrush(sun)
            painter.drawEllipse(bounds)
        if frame < 0:
            return
        if self.particles:
            fade = max(0, min(1, (self.confetti_seconds-frame)/.7, frame*7))
            painter.setPen(Qt.PenStyle.NoPen)
            for x, y, angle, scale, colour in self.particles:
                vx = x * (.31 + min(frame, 2.4)*.065)
                yy = y * (.25 + min(frame,1.6)*.12) + (.13 * frame - .19)
                # The center stays clean so even the wide mascot reads clearly.
                if abs(vx) < .24 and -.18 < yy < .40:
                    continue
                painter.save()
                painter.setOpacity(fade)
                painter.translate(w*(.5+vx), h*(.42+yy))
                painter.rotate(angle*56+frame*90)
                painter.setBrush(colour)
                s = max(1.0,w/320)*scale
                painter.drawRoundedRect(QRectF(-3*s,-1.7*s,6*s,3.4*s), s, s)
                painter.restore()

        energy = max(0, 1 - frame/2.7)
        strength = {"high": .64, "perfect": 1.0, "corrections": .82}[self.kind]
        # Small, recurring happy steps after the one-off transformation.
        # Squared sine lands softly and joins seamlessly when the cycle repeats.
        step = sin(frame * (1.55 if self.kind == "high" else 2.45))**2
        jump = h * strength * (energy * abs(sin(frame * 4.6)) * .105 + (1-energy)*step*.037)
        breath = 1 + .014*sin(frame*2.7) + .038*energy*sin(frame*6.4)
        scale = min(w*.87/self.pixmap.width(), h*.88/self.pixmap.height())*breath
        iw, ih = self.pixmap.width()*scale, self.pixmap.height()*scale
        tilt = (1.45 + 1.35*strength*(1-energy))*sin(frame*1.7) + (5*strength)*energy*sin(frame*6)
        fade_in = min(1, .32 + frame*3.6)
        painter.setOpacity(fade_in)
        painter.translate(w*.5 + w*.016*sin(frame*1.65), h*.96-jump-ih*.5)
        painter.rotate(tilt)
        painter.drawPixmap(QRectF(-iw/2,-ih*.5,iw,ih), self.pixmap, QRectF(self.pixmap.rect()))
