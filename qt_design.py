"""Shared visual tokens and interactive design components for the Qt shell."""
from pathlib import Path
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QAbstractButton

MILK, WHITE, ICE, SKY = "#FAF8F3", "#FFFFFF", "#E0EDF6", "#B6D1E6"
BLUE, INK, HONEY, COFFEE = "#355D87", "#263F60", "#F4C36D", "#3D2B29"
DEEP, MUTED, LINE, GOLD, WAVE = "#102E51", "#536C83", "#DAE5ED", "#FFD989", "#C9E5F5"
UI = Path(__file__).parent / "assets" / "ui"
ICONS = ("family", "map", "bus", "calendar", "cloche", "football",
         "hourglass", "house", "apple", "umbrella")
STATUSES = {
    "answer_correct": ("Верно", "#DCEBDD", "#315C40", "check"),
    "answer_wrong": ("Ошибка", "#F5DEDA", "#913F36", "x"),
    "answer_typo": ("Опечатка?", "#FFF4CC", "#73521D", "exclamation"),
    "answer_skipped": ("Пропуск", "#E7ECF2", "#495F74", "dash"),
}
_ALIGN = Qt.AlignmentFlag
LEFT = _ALIGN.AlignLeft | _ALIGN.AlignVCenter
CENTER = _ALIGN.AlignCenter
TOP = _ALIGN.AlignLeft | _ALIGN.AlignTop
WRAP = Qt.TextFlag.TextWordWrap
FONT_FAMILY = "Nunito"
_renderers = {}


def init_font():
    global FONT_FAMILY
    i = QFontDatabase.addApplicationFont(str(UI / "fonts/Nunito.ttf"))
    families = QFontDatabase.applicationFontFamilies(i)
    FONT_FAMILY = families[0] if families else "Segoe UI"


def colour(value):
    return QColor(value)


def solid(p, fill):
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(colour(fill))


def font(size, weight=700):
    f = QFont(FONT_FAMILY)
    f.setPixelSize(max(1, round(size)))
    f.setWeight(QFont.Weight(weight))
    if hasattr(f, "setVariableAxis") and hasattr(QFont, "Tag"):
        f.setVariableAxis(QFont.Tag.fromString("wght"), float(weight))
    return f


def text(p, value, rect, size=23, weight=700, ink=DEEP, align=LEFT, wrap=False):
    p.setFont(font(size, weight))
    p.setPen(colour(ink))
    p.drawText(rect, int(align) | (int(WRAP) if wrap else 0), str(value))


def round_box(p, r, radius, fill, *, outline=None, shadow=False, gradient=None):
    if shadow:
        for i, alpha in ((9, 8), (6, 8), (3, 10)):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(48, 77, 102, alpha))
            p.drawRoundedRect(r.adjusted(-i/2, i/2, i/2, i), radius+i/2, radius+i/2)
    if gradient:
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, colour(fill))
        g.setColorAt(1, colour(gradient))
        p.setBrush(g)
    else:
        p.setBrush(colour(fill))
    p.setPen(QPen(colour(outline), 1.3) if outline else Qt.PenStyle.NoPen)
    p.drawRoundedRect(r, radius, radius)


def svg(p, name, r):
    if name is None:
        return
    if name not in _renderers:
        _renderers[name] = QSvgRenderer(str(UI / "icons" / f"{name}.svg"))
        if _renderers[name].isValid():
            _renderers[name].setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
    if _renderers[name].isValid():
        _renderers[name].render(p, r)


def text_fit(p, value, rect, size, weight=700, ink=DEEP, align=LEFT, minimum=15):
    flags = int(WRAP) | int(LEFT)
    for logical_size in range(round(size), minimum-1, -1):
        m = QFontMetrics(font(logical_size, weight))
        used = m.boundingRect(rect.toRect(), flags, str(value))
        if used.height() <= rect.height() and used.width() <= rect.width()+1:
            break
    text(p, value, rect, logical_size, weight, ink, align, True)


def chip(p, value, r, *, tint=GOLD, ink=DEEP, size=22):
    round_box(p, r, r.height()/2, tint)
    text(p, value, r.adjusted(6, 0, -6, 0), size, 800, ink, CENTER)


def sparkle(p, x, y, radius=22, ink=WHITE, stroke=3.0):
    path = QPainterPath(QPointF(x, y-radius))
    path.quadTo(x+radius*.17, y-radius*.12, x+radius, y)
    path.quadTo(x+radius*.12, y+radius*.17, x, y+radius)
    path.quadTo(x-radius*.17, y+radius*.12, x-radius, y)
    path.quadTo(x-radius*.12, y-radius*.17, x, y-radius)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(colour(ink), stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawPath(path)


def rays(p, x, y, size=32, ink=HONEY):
    p.setPen(QPen(colour(ink), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    for angle, length in ((-1.10, .7), (-.70, .91), (-.27, .73)):
        p.drawLine(QPointF(x+math.cos(angle)*9, y+math.sin(angle)*9),
                   QPointF(x+math.cos(angle)*size*length, y+math.sin(angle)*size*length))


def scene_bg(p, r):
    round_box(p, r, 44, "#D5EBF8", gradient="#BBDFF2")
    path = QPainterPath()
    path.addRoundedRect(r, 44, 44)
    p.save()
    p.setClipPath(path)
    solid(p, "#C6E3F3")
    p.drawEllipse(QRectF(r.x()+r.width()*.22, r.y()-r.height()*.48,
                        r.width()*.35, r.height()*.75))
    solid(p, "#AFD7ED")
    p.drawEllipse(QRectF(r.x()-r.width()*.25, r.bottom()-r.height()*.60,
                        r.width()*.46, r.height()*.72))
    p.drawEllipse(QRectF(r.right()-r.width()*.22, r.bottom()-r.height()*.44,
                        r.width()*.45, r.height()*.90))
    p.restore()


def bubble_bounds(limits, line, second=None, size=29, footer=0):
    """Fit the copy within the screen allocation, keeping the tail near the mascot."""
    flags = int(WRAP) | int(LEFT)
    parts = [(line, size, 900 if second else 700)]
    if second:
        parts.append((second, size-2, 600))
    width = min(limits.width(), max(145, 58+max(
        QFontMetrics(font(px, weight)).horizontalAdvance(value)
        for value, px, weight in parts)))
    width = min(width, limits.width())
    needed = 32 + footer + (20 if second else 0)
    for value, px, weight in parts:
        metrics = QFontMetrics(font(px, weight))
        used = metrics.boundingRect(QRectF(0, 0, width-52, 4096).toRect(), flags, value)
        needed += used.height()+4
    height = min(limits.height(), max(61, needed))
    return QRectF(limits.right()-width, limits.top(), width, height)


def bubble(p, rect, line, second=None, size=29, footer=0, opacity=1.0, tail_offset=None):
    if not line or opacity <= 0:
        return
    rect = bubble_bounds(rect, line, second, size, footer)
    p.save()
    p.setOpacity(p.opacity()*opacity)
    # Anchor the tail to the side facing the character, inside the bubble's vertical span.
    y = rect.top() + min(rect.height()-13, tail_offset or rect.height()*.63)
    tail = QPainterPath(QPointF(rect.right()-15, y-14))
    tail.quadTo(rect.right()+1, y+5, rect.right()+25, y+7)
    tail.quadTo(rect.right()+5, y+19, rect.right()-18, y+16)
    tail.closeSubpath()
    solid(p, WHITE)
    p.drawPath(tail)
    round_box(p, rect, min(52, rect.height()*.32), WHITE)
    room = rect.adjusted(26, 16, -26, -16-footer)
    if second is None:
        text_fit(p, line, room, size, 700, COFFEE)
    else:
        metrics = QFontMetrics(font(size, 900))
        use = metrics.boundingRect(room.toRect(), int(WRAP)|int(LEFT), line).height()
        first_h = min(room.height()*.61, max(room.height()*.38, use+1))
        first = QRectF(room.x(), room.y(), room.width(), first_h)
        last = QRectF(room.x(), first.bottom()+16, room.width(), room.height()-first_h-16)
        text_fit(p, line, first, size, 900, COFFEE)
        p.setPen(QPen(colour(SKY), 2))
        p.drawLine(QPointF(room.x(), first.bottom()+8), QPointF(room.right(), first.bottom()+8))
        text_fit(p, second, last, size-2, 600, COFFEE)
    p.restore()


def progress(p, rect, done, total, dots=False):
    if dots:
        round_box(p, rect, rect.height()/2, "#F3F9FD")
        gap = rect.width() / (total+1)
        for i in range(total):
            solid(p, HONEY if i < done else SKY)
            d = min(13.5, gap*.54)
            p.drawEllipse(QPointF(rect.x()+gap*(i+1), rect.center().y()), d/2, d/2)
        return
    round_box(p, rect, rect.height()/2, SKY)
    if done:
        w = min(rect.width(), rect.width()*done/max(1,total))
        round_box(p, QRectF(rect.x(), rect.y(), w, rect.height()), rect.height()/2, GOLD)


class Action(QAbstractButton):
    """A complete button/interactive card painted as a single control."""
    def __init__(self, parent, title, action, *, icon=None, tone="white", detail="", number=0, special=None):
        super().__init__(parent)
        self.setText(title)
        self.setAccessibleName(title)
        if detail:
            self.setAccessibleDescription(detail)
        self.clicked.connect(lambda _checked=False: action())
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.icon, self.tone, self.detail, self.number, self.special = icon, tone, detail, number, special
        self.unit_scale = 1

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if not event.isAutoRepeat():
                self.click()
            event.accept()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        sc = self.unit_scale
        p.scale(sc, sc)
        w, h = self.width()/sc, self.height()/sc
        r = QRectF(4, 3, w-8, h-9)
        hovering = self.underMouse() and self.isEnabled()
        if self.special == "textlink":
            if self.hasFocus():
                round_box(p, r, 9, ICE, outline=SKY)
            face = font(17, 800)
            face.setUnderline(hovering or self.hasFocus())
            p.setFont(face)
            p.setPen(colour(BLUE if hovering else MUTED))
            p.drawText(r, int(CENTER), self.text())
            return
        fill, end = {
            "white": (WHITE, "#FCFCFA"), "blue": ("#E7F5FC", "#CEE7F6"),
            "honey": ("#FFE8AE", "#F7C975"), "muted": ("#EAF1F7", "#D5E4F0"),
        }[self.tone]
        if not self.isEnabled():
            fill, end = "#EEF1F2", "#EAEEF0"
        if hovering:
            fill, end = end, colour(end).darker(103).name()
        if self.isDown():
            fill, end = end, colour(end).darker(108).name()
        label_ink = DEEP if self.isEnabled() else "#63788B"
        round_box(p, r, 31 if self.special else min(33, h*.44), fill,
                  outline=BLUE if self.hasFocus() and self.isEnabled() else "#E6EBEE",
                  shadow=self.isEnabled() and h >= 53, gradient=end)
        if self.special == "glyph":
            side = min(w,h) * .54
            p.setOpacity(1 if self.isEnabled() else .5)
            svg(p, self.icon, QRectF(r.center().x()-side/2, r.center().y()-side/2, side, side))
        elif self.special == "grade":
            round_box(p, QRectF(24, 21, 86, h-49), 21, ICE)
            svg(p, self.icon, QRectF(42, (h-50)/2, 50, 50))
            text_fit(p, self.text(), QRectF(132, 23, w-157, 57), 38, 900, label_ink)
            text_fit(p, self.detail, QRectF(135, 82, w-160, 37), 25, 750, COFFEE)
        elif self.special == "module":
            chip(p, f"{self.number:02d}", QRectF(25, 21, 64, 43), tint=GOLD if self.tone=="blue" else "#C6E5F6",
                 size=25)
            svg(p, self.icon, QRectF(w-104, 13, 75, 75))
            text_fit(p, self.text(), QRectF(28, 79, w-52, h-94),
                     29 if h>145 else 25, 900, label_ink, TOP)
        elif self.special == "mode":
            round_box(p, QRectF(24, 17, 107, h-40), 23, ICE)
            svg(p, self.icon, QRectF(44, (h-64)/2, 64, 64))
            text(p, self.text(), QRectF(158, 19, w-255, 48), 37, 900, label_ink)
            text(p, self.detail, QRectF(160, 63, w-258, h-75), 22, 700, COFFEE, TOP, True)
            round_box(p, QRectF(w-86, (h-56)/2, 56, 49), 23, GOLD)
            svg(p, "arrow-right", QRectF(w-72, (h-34)/2, 30, 30))
        else:
            size = 25 if h >= 70 and w > 235 else 21
            label_area = r.adjusted(15, 0, -15, 0)
            if self.icon:
                width = QFontMetrics(font(size, 850)).horizontalAdvance(self.text())
                span = min(label_area.width(), width+39)
                x = r.center().x() - span/2
                svg(p, self.icon, QRectF(x, r.center().y()-14, 28, 28))
                label_area = QRectF(x+37, r.y(), max(5, span-37), r.height())
                text(p, self.text(), label_area, size, 850, label_ink, LEFT)
            else:
                text(p, self.text(), label_area, size, 850, label_ink, CENTER)
