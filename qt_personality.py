"""Small, window-scoped coordinator for optional mascot reactions."""
from random import choice
from time import monotonic

from PySide6.QtCore import QEasingCurve, QEvent, QObject, Qt, QTimer, QVariantAnimation
from PySide6.QtWidgets import QApplication, QWidget


class Personality(QObject):
    def __init__(self, studio, *, clock=monotonic):
        super().__init__(studio)
        self.page, self.clock = studio, clock
        self.last_activity, self.last_press = clock(), float("-inf")
        self.last_motion, self.original, self.bored = None, None, False
        self.pressed_avatar = False
        self.pending_sleep = None
        self.wake_note = False
        self.opacity = 1.0
        self.fade = QVariantAnimation(self)
        self.fade.setEasingCurve(QEasingCurve.Type.InOutSine)
        self.fade.valueChanged.connect(self._opacity)
        self.timer = QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self.check)
        self.line_timer = QTimer(self)
        self.line_timer.setSingleShot(True)
        self.line_timer.timeout.connect(self.restore)
        QApplication.instance().installEventFilter(self)

    def start(self):
        self.timer.start()

    def stop(self):
        self.fade.stop()
        self.pending_sleep = None
        self.timer.stop()
        self.line_timer.stop()
        self.original = None

    def reset(self):
        self.restore()
        self.pending_sleep = None
        self.wake_note = False
        self.fade.stop()
        self._opacity(1.0)
        self.last_activity, self.bored = self.clock(), False
        self.pressed_avatar = False

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind not in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease,
                        QEvent.Type.MouseMove, QEvent.Type.HoverMove, QEvent.Type.Wheel,
                        QEvent.Type.KeyPress):
            return False
        if not isinstance(obj, QWidget) or obj.window() is not self.page.desktop:
            return False
        avatar = self.page.avatar
        asleep = avatar.player.state in {"sleep_enter", "sleep_loop"}
        self.reset_activity()
        if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self.pressed_avatar = obj is avatar and not asleep and avatar.hit(event.position())
            return self.pressed_avatar
        if kind == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            armed, self.pressed_avatar = self.pressed_avatar, False
            if armed and obj is avatar:
                if avatar.hit(event.position()):
                    self.press()
                return True
        return False

    def _opacity(self, value):
        self.opacity = float(value)
        self.page.update()

    def fade_to(self, value, duration=570):
        self.fade.stop()
        self.fade.setDuration(duration)
        self.fade.setStartValue(self.opacity)
        self.fade.setEndValue(value)
        self.fade.start()

    def bubble_changed(self):
        if self.page.stage == "study" and "say_example" in self.page.controls:
            self.page.place_speakers()
        self.page.update()

    def lesson_visible(self):
        """A new exercise takes priority over an unfinished wake-up line."""
        self.wake_note = False
        self.fade.stop()
        self._opacity(1.0)

    def start_sleep_loop(self):
        avatar = self.page.avatar
        avatar.player.play("sleep_loop", repeat=True, restart=True)
        self.fade_to(0.0, 730)

    def wake_finished(self):
        self.page.avatar.player._calm()
        if self.wake_note:
            self.wake_note = False
            self.show("idle_wake", 2500)
            self.fade_to(1.0, 340)

    def reset_activity(self):
        self.last_activity, self.bored = self.clock(), False
        player = self.page.avatar.player
        if player.state in {"sleep_enter", "sleep_loop"}:
            self.fade.stop()
            self._opacity(0.0)
            self.wake_note = True
            player.play("wake", repeat=False, restart=True, on_finish=self.wake_finished)
        else:
            if self.pending_sleep is not None:
                self.restore()
            self.page.avatar.touch()
        self.pending_sleep = None

    def available(self):
        return (self.page.stage in {"home", "modules", "module", "study", "quiz"}
                and not self.page.dialog_open and not self.page.reacting
                and self.page.avatar._skip_started is None
                and self.page.avatar.player.state not in {"talking", "wake", "sleep_enter", "sleep_loop"})

    def restore(self):
        self.line_timer.stop()
        if self.original is not None:
            self.page.speech, self.page.speech_second = self.original
            self.original = None
            self.bubble_changed()

    def show(self, event, milliseconds):
        self.restore()
        self.original = (self.page.speech, self.page.speech_second)
        self.page.speech = self.page.voice.choose(event)
        self.page.speech_second = None
        if milliseconds:
            self.line_timer.start(milliseconds)
        self.bubble_changed()

    def check(self):
        if not self.page.desktop.isVisible() or not self.available():
            return
        idle = self.clock() - self.last_activity
        avatar = self.page.avatar
        if self.pending_sleep is not None and self.clock() < self.pending_sleep:
            return
        if self.pending_sleep is not None:
            self.pending_sleep = None
            avatar.player.play("sleep_enter", repeat=False, restart=True,
                               on_finish=self.start_sleep_loop)
        elif idle >= 51 and {"sleep_enter", "sleep_loop"} <= avatar.player.emotions.keys():
            self.pending_sleep = self.clock() + 5.25
            self.show("idle_sleep", None)
        elif idle >= 30 and not self.bored:
            self.bored = True
            avatar.gesture("calm_turn", 1800)
            self.show("idle_bored", 1800)

    def press(self):
        now = self.clock()
        if not self.available() or now-self.last_press < 1.65:
            return
        self.last_press = now
        motions = ("confused", "greeting", "calm_turn", "happy")
        self.last_motion = choice([m for m in motions if m != self.last_motion])
        self.page.avatar.gesture(self.last_motion, 1450)
        self.show("mascot_press", 1450)
