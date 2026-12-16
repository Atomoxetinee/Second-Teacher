"""One short, non-blocking screen fade without capturing or copying the frame."""
from PySide6.QtCore import QEasingCurve, QVariantAnimation, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget
from qt_design import MILK


class ScreenFade(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tint = QColor(MILK)
        self.motion = QVariantAnimation(self)
        self.motion.setStartValue(82)
        self.motion.setEndValue(0)
        self.motion.setDuration(160)
        self.motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.motion.valueChanged.connect(self._step)
        self.motion.finished.connect(self.hide)
        self.hide()

    def begin(self):
        self.motion.stop()
        self._step(82)
        self.show()
        self.raise_()
        self.motion.start()

    def finish(self):
        self.motion.stop()
        self.hide()

    def _step(self, alpha):
        self.tint.setAlpha(int(alpha))
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.tint)
