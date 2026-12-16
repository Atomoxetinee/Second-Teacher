"""Qt desktop shell for the existing 'Второй учитель' educational model."""
import argparse
import math
from pathlib import Path
from random import Random, sample
import sys
from time import monotonic

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QFontMetrics, QIcon, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import QApplication, QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget

from chomik import PhraseBook
from lesson_feedback import answer_feedback, answer_reaction, result_feedback, result_pose
from qt_chomik import Avatar
from qt_about import AboutDialog, AUTHOR_CREDIT, PROJECT_CREDIT, APP_VERSION
from qt_finale import Finale, scene_reward
from qt_result import ResultTable
from qt_personality import Personality
from qt_settings import Settings, SettingsDialog
from qt_recorded_speech import RecordedSpeech
from qt_transition import ScreenFade
from soundscape import AudioMixer
from qt_design import (MILK, WHITE, ICE, SKY, BLUE, HONEY, COFFEE, DEEP, MUTED,
                       ICONS, CENTER, TOP, LEFT, Action, bubble, bubble_bounds, chip, colour, font, init_font,
                       progress, rays, round_box, scene_bg, solid, sparkle, svg, text, text_fit)
from trainer_cli import load_voice
from trainer_core import Quiz, load_catalog, load_dataset
from windows_brand import ICON, set_windows_identity

DATA = Path(__file__).parent / "data"
BASE_W = 1536
QUICK_SIZE = 6


def R(x, y, w, h):
    return QRectF(x, y, w, h)


def speech_rect(x, y, w, h):
    """Raise the complete bubble without changing its size or wrapping."""
    return R(x, y - 20, w, h)


def study_speech_rect():
    # Keep the bubble and its playback button anchored to the same bounds.
    return speech_rect(802, 317, 349, 275)


class AnswerInput(QLineEdit):
    def __init__(self, parent, submit, type_sound=lambda: None):
        super().__init__(parent)
        self.setAccessibleName("Ответ на английском")
        self.setPlaceholderText("Введи слово")
        self.setMaxLength(200)
        self._submit = submit
        self._type_sound = type_sound

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if not event.isAutoRepeat():
                self._submit()
            event.accept()
        else:
            previous = self.text()
            super().keyPressEvent(event)
            if event.text().isprintable() and len(event.text()) == 1 and self.text() != previous:
                self._type_sound()


class Desktop(QScrollArea):
    def __init__(self, book, events, settings=None, *, sound=None, speech=None, catalog=None):
        super().__init__()
        # The app entry point supplies persistent preferences. Embedded tests can
        # create an in-memory model and use a fake audio endpoint.
        self.settings = settings if settings is not None else Settings(None, {})
        self.sound = sound if sound is not None else AudioMixer()
        self.speech = speech if speech is not None else RecordedSpeech(self.sound, self)
        self.speech.speaking_changed.connect(self.sound.set_speaking)
        self.apply_audio_settings()
        self.setWindowTitle("Второй учитель")
        self.setWindowIcon(QIcon(str(ICON)))
        self.setMinimumSize(820, 560)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWidgetResizable(False)
        self.setStyleSheet(f"""
            QScrollArea, QWidget#qt_scrollarea_viewport {{background:{MILK};border:0;}}
            QScrollBar:vertical {{background:transparent; width:12px; margin:4px 2px;}}
            QScrollBar::handle:vertical {{background:{SKY}; min-height:28px; border-radius:4px;}}
            QScrollBar::handle:vertical:hover {{background:{BLUE};}}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{background:transparent;height:0px;}}
        """)
        self.studio = Studio(self, book, events, catalog)
        self.viewport().setMouseTracking(True)
        self.setWidget(self.studio)
        self.fade = ScreenFade(self.viewport())
        # A viewport child stays available even if a compact screen scrolls.
        self.exit_button = Action(self.viewport(), "Выйти", self.close, icon="x")
        self.exit_button.setAccessibleName("Выйти из приложения")
        self.exit_button.setToolTip("Выйти из приложения")
        self.settings_button = Action(self.viewport(), "Настройки", self.open_settings,
                                      icon="settings", special="glyph")
        self.settings_button.setToolTip("Настройки")
        self.switch_mode = QShortcut(QKeySequence(Qt.Key.Key_F11), self)
        self.switch_mode.setAutoRepeat(False)
        self.switch_mode.activated.connect(self.toggle_fullscreen)
        self.escape = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self.escape.activated.connect(lambda: self.studio.request_exit("home"))
        self.studio.show_home()

    def open(self, windowed=False):
        # Store a sensible normal size before entering fullscreen for the first time.
        available = self.screen().availableGeometry()
        width = min(1380, round(available.width() * .94))
        height = min(880, round(available.height() * .91))
        self.resize(width, height)
        self.move(available.center() - self.rect().center())
        self._set_fullscreen(not windowed and self.settings.data["fullscreen"])
        self.sound.start()
        self.studio.personality.start()

    def _set_fullscreen(self, on):
        if on:
            self.showFullScreen()
        else:
            self.showNormal()
        self.studio.refresh()

    def toggle_fullscreen(self):
        if not self.studio.dialog_open:
            full = not self.isFullScreen()
            self.settings.update("fullscreen", full)
            self._set_fullscreen(full)

    def apply_audio_settings(self):
        opts = self.settings.data
        self.sound.set_volume("music", opts["music_volume"]/100 if opts["music_enabled"] else 0)
        self.sound.set_volume("effects", opts["effects_volume"]/100 if opts["effects_enabled"] else 0)
        self.sound.set_volume("voice", opts["voice_volume"]/100)
        self.speech.set_volume(opts["voice_volume"])

    def open_settings(self):
        page = self.studio
        if page.dialog_open:
            return
        preferred = None
        focus = self.focusWidget()

        def apply(key, value):
            nonlocal preferred
            if key == "fullscreen":
                preferred = value
            elif key != "autoplay":
                self.apply_audio_settings()

        self.speech.stop()
        self.sound.play("button")
        dialog = SettingsDialog(self, self.settings, apply)
        full = dialog.widgets["fullscreen"]
        old = full.blockSignals(True)
        full.setChecked(self.isFullScreen())
        full.blockSignals(old)
        dialog.adjustSize()
        dialog.move(self.geometry().center()-dialog.rect().center())
        page.dialog_open = True
        try:
            dialog.exec()
        finally:
            page.dialog_open = False
            dialog.deleteLater()
        if preferred is not None and preferred != self.isFullScreen():
            self._set_fullscreen(preferred)
        self.activateWindow()
        if page.stage == "quiz":
            if page.feedback_complete:
                page.finish_feedback(page.generation)
            if page.stage == "quiz" and page.quiz.current is not None:
                page.controls["answer"].setFocus()
        elif focus is not None:
            focus.setFocus()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "settings_button"):
            self.sync_size()

    def sync_size(self):
        size = self.viewport().size()
        self.studio.fit(size.width(), size.height())
        # Qt reports logical pixels (including on Windows with high-DPI scaling).
        sc = max(.82, min(self.studio.sc, 1.28))
        width, height, margin = round(152*sc), round(40*sc), round(27*sc)
        self.exit_button.unit_scale = sc
        self.exit_button.setGeometry(size.width()-width-margin, round(7*sc), width, height)
        self.exit_button.raise_()
        self.exit_button.show()
        self.exit_button.update()
        gap, gear = round(6*sc), round(54*sc)
        self.settings_button.unit_scale = sc
        self.settings_button.setGeometry(size.width()-width-margin-gap-gear, round(7*sc), gear, height)
        self.settings_button.raise_()
        self.settings_button.show()
        self.settings_button.update()
        self.fade.setGeometry(self.viewport().rect())

    def animate_transition(self):
        if self.isVisible():
            self.fade.setGeometry(self.viewport().rect())
            self.fade.begin()
            self.exit_button.raise_()
            self.settings_button.raise_()

    def closeEvent(self, event):
        if self.studio.dialog_open or (
            self.studio.stage == "quiz" and not self.studio.confirm_exit("app")
        ):
            event.ignore()
            return
        self.studio.generation += 1
        self.fade.finish()
        self.studio.stop_animations()
        self.speech.close()
        self.sound.close()
        super().closeEvent(event)


class Studio(QWidget):
    def __init__(self, desktop, book, events, catalog=None):
        super().__init__()
        self.desktop, self.book = desktop, book
        self.catalog = catalog or {}
        self.voice = PhraseBook(events)
        self.avatar = Avatar(self)
        self.setMouseTracking(True)
        self.personality = Personality(self)
        self.stage, self.dialog_open = "", False
        self.module = self.quiz = None
        self.session = []
        self.correction_chain_complete = True
        self.study_index = 0
        self.quick = self.reacting = False
        self.generation, self.streak = 0, 0
        self.result_event = ""
        self.speech, self.speech_second = "", None
        self.blank_warning = "Введи ответ или выбери «Пропустить слово»."
        self.sc, self.ox, self.h, self.ncols = 1, 0, 960, 5
        self.controls = {}
        self.first_home = True
        self.finale = Finale(self, self.reveal_finale, self.update, self.place_results_avatar)
        self.published_quiz = None
        self.finale.prepare()
        self.effect_at = None
        self.particles = []
        self.effect_timer = QTimer(self)
        self.effect_timer.setInterval(32)
        self.effect_timer.timeout.connect(self.animate_effect)
        self.desktop.speech.status_changed.connect(self.speech_status)

    def title(self):
        return self.module.title.split(" — ", 1)[-1]

    def number(self):
        return self.book.modules.index(self.module) + 1

    def module_icon(self, index):
        # The original illustrations correspond to the themes of Spotlight 6.
        if self.book.grade in {None, 6} and index < len(ICONS):
            return ICONS[index]
        return "book"

    def fit(self, width, height):
        width, height = max(1, width), max(1, height)
        if self.catalog and self.stage == "home":
            self.ncols = 2 if width < 940 else 4
        else:
            self.ncols = 3 if width < 1040 else 5
        self.sc = min(width/BASE_W, height/825)  # preserve balance in wider-than-16:10 windows
        self.ox = (width-BASE_W*self.sc)/2
        minimum = self.home_grid_bottom()+82 if self.stage in {"home", "modules"} else 895
        ideal = height/self.sc
        self.h = max(minimum, min(990, ideal))
        self.oy = max(0, (height-self.h*self.sc)/2)
        self.resize(width, max(height, math.ceil(self.h*self.sc)))
        self.layout_controls()
        self.update()

    def place(self, widget, x, y, w, h):
        sc = self.sc
        widget.setGeometry(round(self.ox+x*sc), round(self.oy+y*sc), max(1,round(w*sc)), max(1,round(h*sc)))
        if isinstance(widget, Action):
            widget.unit_scale = sc
        widget.show()

    def action(self, key, title, action, **opts):
        def clicked():
            self.desktop.sound.play("button")
            action()
        self.controls[key] = Action(self, title, clicked, **opts)
        return self.controls[key]

    def step_into(self, name):
        changed = bool(self.stage and self.stage != name)
        self.generation += 1
        self.personality.reset()
        self.stage = name
        self.desktop.speech.stop()
        self.desktop.sound.cancel_finale()
        self.finale.stop()
        self.effect_timer.stop()
        self.effect_at = None
        self.avatar.set_mode("home" if name == "modules" else name)
        self.desktop.verticalScrollBar().setValue(0)
        for widget in self.controls.values():
            widget.hide()
            widget.deleteLater()
        self.controls.clear()
        if name != "home":
            label = "Выбор класса" if name == "modules" else "Главное меню"
            self.action("home", label, lambda: self.request_exit("home"), icon="home")
        if name == "module" and self.catalog:
            self.action("modules", "Модули класса", lambda: self.request_exit("modules"), icon="book")
        if name in ("study", "quiz", "results"):
            self.action("module", "Меню модуля", lambda: self.request_exit("module"), icon="clipboard")
        if changed:
            self.desktop.animate_transition()

    def stop_animations(self):
        self.personality.stop()
        self.finale.stop()
        self.effect_timer.stop()
        self.avatar.stop()

    def refresh(self):
        self.desktop.sync_size()
        QTimer.singleShot(0, self.desktop.sync_size)

    def say(self, event, **values):
        self.personality.restore()
        self.personality.lesson_visible()
        self.speech = self.voice.choose(event, **values)
        self.speech_second = None
        self.update()

    def home_grid_bottom(self):
        picker = bool(self.catalog and self.stage == "home")
        count = len(self.catalog) if picker else len(self.book.modules)
        rows = math.ceil(count / self.ncols)
        step, height = (154, 147) if picker else (184, 181)
        return 511 + (rows-1)*step + height

    def show_about(self):
        if self.stage != "home" or self.dialog_open:
            return
        dialog = AboutDialog(self.desktop)
        dialog.adjustSize()
        dialog.move(self.desktop.geometry().center()-dialog.rect().center())
        self.dialog_open = True
        try:
            dialog.exec()
        finally:
            self.dialog_open = False
            dialog.deleteLater()
        self.desktop.activateWindow()
        self.controls["about"].setFocus()

    def _reset_lesson(self):
        self.reacting = False
        self.quiz = self.module = None
        self.published_quiz = None
        self.session.clear()
        self.correction_chain_complete = True
        self.streak = 0

    def show_home(self):
        if not self.catalog:
            self.show_modules()
            return
        self._reset_lesson()
        self.book = None
        self.step_into("home")
        for i, (grade, book) in enumerate(self.catalog.items()):
            self.action(f"grade{grade}", f"{grade} класс", lambda b=book: self.show_modules(b),
                        icon="book", tone="white" if i % 2 == 0 else "blue",
                        detail=f"Spotlight {grade}", special="grade")
        self.action("about", "О проекте", self.show_about, special="textlink")
        if self.first_home:
            self.avatar.gesture("greeting")
        self.say("greeting")
        self.first_home = False
        self.refresh()
        self.controls[f"grade{next(iter(self.catalog))}"].setFocus()

    def show_modules(self, book=None):
        self._reset_lesson()
        if book is not None:
            self.book = book
        self.step_into("modules" if self.catalog else "home")
        for i, module in enumerate(self.book.modules):
            self.action(f"unit{i}", module.title.split(" — ", 1)[-1],
                        lambda m=module: self.show_module(m), icon=self.module_icon(i),
                        tone="white" if i % 2 == 0 else "blue", number=i+1, special="module")
        if self.first_home:
            self.avatar.gesture("greeting")
            self.say("greeting")
        else:
            self.say("module_select")
        if not self.catalog:
            self.action("about", "О проекте", self.show_about, special="textlink")
        self.first_home = False
        self.refresh()
        self.controls["unit0"].setFocus()

    def bars(self):
        if "home" in self.controls:
            self.place(self.controls["home"], 27, 16, 236, 55)
        if "module" in self.controls:
            self.place(self.controls["module"], 277, 16, 225, 55)
        if "modules" in self.controls:
            self.place(self.controls["modules"], 277, 16, 225, 55)

    def layout_controls(self):
        if not self.controls:
            return
        self.bars()
        if self.stage in {"home", "modules"}:
            self.place(self.avatar, 1065, 6, 465, 477)
            span = (BASE_W-46-(self.ncols-1)*12)/self.ncols
            picker = bool(self.catalog and self.stage == "home")
            keys = [f"grade{grade}" for grade in self.catalog] if picker else [
                f"unit{i}" for i in range(len(self.book.modules))]
            step, height = (154, 147) if picker else (184, 181)
            for i, key in enumerate(keys):
                self.place(self.controls[key], 23+(i%self.ncols)*(span+12),
                           511+(i//self.ncols)*step, span, height)
            if "about" in self.controls:
                self.place(self.controls["about"], 696, self.home_grid_bottom()+51, 144, 30)

        elif self.stage == "module":
            self.place(self.avatar, 832, 316, 664, self.h-276)
            for i in range(3):
                y = 420 + i*((self.h-443)/3)
                self.place(self.controls[f"mode{i}"], 53, y, 790, (self.h-460)/3)
        elif self.stage == "study":
            self.place(self.avatar, 1026, 335, 505, self.h-402)
            self.place_speakers()
            for i,key in enumerate(("prev","next","dict","done")):
                self.place(self.controls[key], 25+i*373, self.h-110, 367, 87)
        elif self.stage == "quiz":
            self.place(self.avatar, 995, 333, 551, self.h-305)
            entry_y = self.h-299
            entry = self.controls["answer"]
            self.place(entry, 79, entry_y, 943, 99)
            entry.setVisible(self.quiz.current is not None)
            entry.setStyleSheet(f"""
                QLineEdit {{ background:{WHITE};color:{DEEP};border:{max(1,round(2*self.sc))}px solid {SKY};
                    border-radius:{round(23*self.sc)}px;padding:0 {round(27*self.sc)}px;
                    selection-background-color:{SKY}; selection-color:{DEEP}; }}
                QLineEdit:focus {{border-color:#76ADD6;}}
            """)
            entry.setFont(font(37*self.sc, 650))
            for key,x,w in (("send",66,314),("skip",389,306),("finish",702,328)):
                self.place(self.controls[key], x, self.h-166, w, 91)
        elif self.stage == "results":
            self.place_results_avatar(self.finale.elapsed)
            if self.finale.started is not None:
                self.place(self.finale, 1138, 83, 370, self.result_hero_bottom()-91)
                self.finale.raise_()
                if self.finale.revealed:
                    self.avatar.hide()
            table_y, table_h, actions_y = self.results_geometry()
            self.place(self.controls["table"], 54, table_y, 1428, table_h)
            self.controls["table"].fit_fonts(self.sc)
            for i,key in enumerate(("retry", "new", "result_home")):
                self.place(self.controls[key], 91+i*470, actions_y, 428, 83)

    def show_module(self, module):
        self.module = module
        self.quiz = None
        self.session.clear()
        self.correction_chain_complete = True
        self.reacting = False
        self.step_into("module")
        self.say("module_select", module=self.title())
        qty = min(QUICK_SIZE, len(module.cards))
        for i, (title, hint, icon, action) in enumerate((
            ("Изучить слова", "Слово, перевод и пример от Хомика.", "book", lambda: self.show_study(0)),
            ("Быстрый диктант", f"{qty} случайных слов из модуля.", "pencil", lambda: self.new_quiz(True)),
            ("Полный диктант", "Все слова этого модуля.", "clipboard", self.new_quiz),
        )):
            self.action(f"mode{i}", title, action, icon=icon, detail=hint, special="mode")
        self.refresh()

    def module_paint(self, p):
        panel = R(871, 105, 616, self.h-123)
        scene_bg(p, panel)
        self.coach_ground(p, R(958, self.h-108, 475, 35))
        sparkle(p, 1419, 203, 30)
        sparkle(p, 1455, 253, 17)
        bubble(p, speech_rect(920, 173, 345, 214), self.speech, size=34, opacity=self.personality.opacity, tail_offset=152)
        chip(p, f"МОДУЛЬ {self.number():02d}  /  {len(self.module.cards)} СЛОВ",
             R(62, 165, 354, 53), size=24)
        rays(p, 437, 193, 47)
        size = 84 if len(self.title())<18 else 65
        text_fit(p, self.title(), R(59, 227, 795, 118), size, 950, DEEP, LEFT)
        text(p, "Выбирай, как будем тренироваться.", R(66, 350, 788, 63), 29, 650, COFFEE)

    def show_study(self, index):
        self.step_into("study")
        self.study_index = index
        self.action("prev", "Предыдущее слово", lambda: self.move_study(-1), icon="arrow-left", tone="blue")
        self.action("next", "Следующее слово", lambda: self.move_study(1), icon="arrow-right", tone="honey")
        self.action("dict", "Начать диктант", self.new_quiz, icon="pencil", tone="blue")
        self.action("done", "Закончить изучение", lambda: self.show_module(self.module), icon="check")
        self.action("say_word", "Прослушать слово", self.speak_word, icon="speaker", tone="blue", special="glyph")
        self.action("say_example", "Прослушать пример", self.speak_example, icon="speaker", tone="blue", special="glyph")
        self.desktop.speech.prepare()
        self.speech_status(self.desktop.speech.state)
        self.sync_study()
        self.avatar.gesture("talking")
        self.refresh()

    def sync_study(self):
        self.personality.restore()
        self.personality.lesson_visible()
        card = self.module.cards[self.study_index]
        self.speech, self.speech_second = card.example, card.example_ru
        self.controls["prev"].setEnabled(self.study_index > 0)
        self.controls["next"].setEnabled(self.study_index+1 < len(self.module.cards))
        self.desktop.speech.stop()
        if self.desktop.settings.data["autoplay"]:
            self.speak_word()
        self.place_speakers()
        self.update()

    def study_word_size(self):
        word = self.module.cards[self.study_index].en
        size = 99 if len(word)<11 else 74
        while size > 36 and QFontMetrics(font(size, 950)).horizontalAdvance(word) > 558:
            size -= 2
        return size

    def place_speakers(self):
        word = self.module.cards[self.study_index].en
        end = QFontMetrics(font(self.study_word_size(), 950)).horizontalAdvance(word)
        self.place(self.controls["say_word"], min(661, 95+end), 354, 72, 61)
        limits = study_speech_rect()
        area = bubble_bounds(limits, self.speech, self.speech_second, 29, 48)
        self.place(self.controls["say_example"], area.right()-69, area.bottom()-51, 55, 47)
        self.controls["say_example"].setVisible(bool(self.speech_second))
        self.controls["say_word"].raise_()
        self.controls["say_example"].raise_()

    def speech_status(self, state):
        if self.stage != "study" or "say_word" not in self.controls:
            return
        for key in ("say_word", "say_example"):
            button = self.controls[key]
            usable = state not in {"unavailable", "no_voice", "closed"}
            button.setEnabled(usable)
            button.setToolTip(button.text() if usable else "Локальное озвучивание недоступно")
        self.update()

    def speak_word(self):
        if self.stage == "study" and not self.dialog_open:
            self.desktop.speech.say(self.module.cards[self.study_index].en)

    def speak_example(self):
        if self.stage == "study" and not self.dialog_open:
            self.desktop.speech.say(self.module.cards[self.study_index].example)

    def move_study(self, step):
        target = self.study_index+step
        if not 0 <= target < len(self.module.cards):
            return
        self.study_index = target
        self.desktop.sound.play("card")
        self.avatar.touch()
        self.sync_study()

    def study_paint(self, p):
        scene_bg(p, R(25, 86, 1484, 154))
        text(p, f"МОДУЛЬ {self.number():02d}  /  {len(self.module.cards)} СЛОВ",
             R(83, 106, 580, 40), 23, 850)
        text_fit(p, self.title(), R(84, 150, 718, 76), 63 if len(self.title()) < 18 else 50, 950)
        round_box(p, R(818, 133, 644, 60), 30, WHITE)
        text(p, f"Слово {self.study_index+1} из {len(self.module.cards)}", R(854, 140, 212, 45),
             25, 850, COFFEE)
        progress(p, R(1064, 157, 368, 20), self.study_index+1, len(self.module.cards))
        panel_h = self.h-405
        round_box(p, R(27, 269, 740, panel_h), 51, WHITE, shadow=True)
        scene_bg(p, R(783, 269, 727, panel_h))
        self.coach_ground(p, R(1080, self.h-204, 373, 27))
        sparkle(p, 1449, 326, 26)
        sparkle(p, 1484, 380, 15)
        card = self.module.cards[self.study_index]
        bubble(p, study_speech_rect(), self.speech, self.speech_second, size=29, footer=48 if self.speech_second else 0, opacity=self.personality.opacity, tail_offset=126)
        text(p, card.en, R(75, 314, 570, 116), self.study_word_size(), 950)
        notice = {
            "unavailable": "Устройство вывода звука недоступно",
            "no_voice": "Не найден локальный пакет озвучивания",
            "no_clip": "Нет записи для этой карточки",
        }.get(self.desktop.speech.state)
        if self.desktop.settings.data["voice_volume"] == 0:
            notice = "Озвучивание отключено в настройках"
        if notice:
            text(p, notice, R(530, 22, 570, 44), 18, 750, MUTED)
        chip_x = 78
        if card.ipa:
            text(p, card.ipa, R(80, 442, 246, 57), 35, 650, COFFEE)
            chip_x = 335
        if card.part_of_speech:
            parts = {"существительное":"noun","глагол":"verb","прилагательное":"adjective",
                     "наречие":"adverb","числительное":"number"}
            pill = parts.get(card.part_of_speech, card.part_of_speech)
            pill_width = max(148, QFontMetrics(font(22, 800)).horizontalAdvance(pill) + 34)
            chip(p, pill, R(chip_x, 447, pill_width, 48), tint="#FFF0C9", size=22)
        hint = card.translation or card.ru
        text_fit(p, hint, R(76, 528, 487, panel_h-280),
                 64 if len(hint)<12 else 43, 950, DEEP, TOP, 26)
        if len(hint) < 14:
            round_box(p, R(578, 522, 123, 123), 46, ICE)
            svg(p, self.module_icon(self.number()-1), R(600, 544, 79, 79))

    def new_quiz(self, quick=False):
        self.quick = quick
        self.session.clear()
        self.correction_chain_complete = True
        cards = self.module.cards
        self.start_quiz(Quiz(sample(list(cards), min(QUICK_SIZE,len(cards))) if quick else cards))

    def start_quiz(self, quiz):
        self.published_quiz = None
        self.quiz = quiz
        self.streak = 0
        self.reacting = self.feedback_complete = False
        self.step_into("quiz")
        self.say("corrections_start" if self.session else "dictation_start",
                 module=self.title(), remaining=self.quiz.total)
        self.controls["answer"] = AnswerInput(self, self.submit, self.play_typing)
        self.action("send", "Ответить", self.submit, icon="arrow-right", tone="honey")
        self.action("skip", "Пропустить слово", lambda: self.submit(""), tone="white")
        self.action("finish", "Завершить диктант", self.finish_partial, tone="muted")
        self.sync_quiz_buttons()
        self.refresh()
        self.controls["answer"].setFocus()

    def play_typing(self):
        if self.desktop.settings.data["typing_enabled"] and self.stage == "quiz" and not self.dialog_open:
            self.desktop.sound.play("type")

    def sync_quiz_buttons(self):
        has_question = self.quiz.current is not None
        allowed = has_question and not self.reacting
        self.controls["send"].setEnabled(allowed)
        self.controls["skip"].setEnabled(allowed)
        self.controls["finish"].setEnabled(allowed and self.quiz.processed > 0)
        self.controls["answer"].setVisible(has_question)

    def quiz_paint(self,p):
        scene_bg(p, R(23, 90, 1489, self.h-117))
        kind = "РАБОТА НАД ОШИБКАМИ" if self.session else "ДИКТАНТ"
        text(p, f"{kind}  /  МОДУЛЬ {self.number():02d}", R(81, 113, 760, 53), 25, 900)
        text_fit(p, self.title(), R(78, 162, 749, 100),
                 69 if len(self.title()) < 19 else 53, 950)
        asked = min(self.quiz.processed+1, self.quiz.total)
        chip(p,f"Вопрос {asked} из {self.quiz.total}",R(80,267,238,49),size=24)
        progress(p, R(338, 268, 462, 46), asked, self.quiz.total, dots=True)
        card = self.quiz.current
        self.coach_ground(p, R(1102, self.h-151, 378, 34))
        sparkle(p, 1439, 263, 29)
        sparkle(p, 1480, 315, 17)
        round_box(p, R(42, 334, 1003, self.h-393), 44, WHITE, shadow=True)
        bubble(p, speech_rect(896, 216, 354, 118), self.speech, size=28, opacity=self.personality.opacity, tail_offset=150)
        round_box(p, R(82, 370, 75, 63), 19, "#FFF0C9")
        svg(p,"pencil", R(99, 382, 43, 43))
        text(p, "Напиши по-английски", R(178, 365, 784, 68), 36, 900)
        if card is None:
            text(p, "Последний ответ принят.", R(82, 446, 927, 140), 41, 950)
        else:
            hint = card.ru
            size = 86 if len(hint)<18 else (68 if len(hint)<33 else 50)
            text_fit(p, hint, R(82, 447, 923, self.h-754), size, 950, DEEP, LEFT, 29)

    def submit(self, forced=None):
        if self.stage != "quiz" or self.reacting or self.dialog_open or self.quiz.current is None:
            return
        answer = self.controls["answer"]
        value = answer.text() if forced is None else forced
        if forced is None and not value.strip():
            self.speech = self.blank_warning
            self.update()
            return
        result = self.quiz.submit(value)
        event = answer_feedback(result)
        self.desktop.sound.play({"answer_correct":"correct", "answer_wrong":"wrong",
                                 "answer_typo":"typo", "answer_skipped":"skip"}[event])
        self.streak = self.streak+1 if result.correct else 0
        # A skip may play over the next question without disabling its controls.
        # On the last word keep the reaction visible before opening results.
        self.reacting = event != "answer_skipped" or self.quiz.current is None
        self.feedback_complete = False
        answer.clear()
        self.sync_quiz_buttons()
        if self.quiz.current is not None:
            answer.setFocus()
        milestone = self.streak if self.streak in (3, 5, 10) else 0
        self.say(f"streak_{milestone}" if milestone else event)
        generation = self.generation
        if event == "answer_skipped":
            self.avatar.react_to_skip(lambda: self.finish_feedback(generation))
        else:
            motion, ms = answer_reaction(event, self.streak)
            self.avatar.gesture(motion, ms, lambda: self.finish_feedback(generation))
            self.avatar.streak_stars({3:2, 5:3, 10:5}.get(milestone, 0))

    def finish_feedback(self, generation):
        if generation != self.generation or self.stage != "quiz":
            return
        if self.dialog_open:
            self.feedback_complete = True
            return
        self.reacting = self.feedback_complete = False
        self.avatar.streak_stars(0)
        if self.quiz.current is None:
            self.publish_results()
        else:
            self.sync_quiz_buttons()
            event = "dictation_progress" if self.quiz.processed % 4 == 0 else "waiting_for_answer"
            self.say(event, remaining=self.quiz.total-self.quiz.processed)

    def confirm_exit(self, destination):
        if self.dialog_open:
            return False
        dialog = QDialog(self.desktop)
        title = "Закрыть приложение?" if destination == "app" else "Выйти из диктанта?"
        dialog.setWindowTitle(title)
        if self.desktop.isFullScreen():
            dialog.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        dialog.setStyleSheet(f"QDialog{{background:{MILK};}} QLabel{{color:{DEEP};}} QPushButton{{color:{DEEP};background:{ICE}; padding:11px 15px;border-radius:12px;}} QPushButton:focus{{border:1px solid {BLUE};}}")
        box = QVBoxLayout(dialog)
        box.setContentsMargins(23,21,23,21)
        heading = QLabel(title)
        heading.setFont(font(23, 850))
        box.addWidget(heading)
        prompt = QLabel("Незавершённая попытка не будет засчитана.")
        prompt.setFont(font(18,800))
        box.addWidget(prompt)
        row = QHBoxLayout()
        box.addLayout(row)
        back = QPushButton("Продолжить занятие")
        leave = QPushButton({
            "app": "Закрыть приложение",
            "module": "Выйти в меню модуля",
            "home": "Выйти в главное меню",
        }[destination])
        back.clicked.connect(dialog.reject)
        leave.clicked.connect(dialog.accept)
        for button in (back,leave):
            button.setFont(font(15,800))
            button.setAutoDefault(False)
            row.addWidget(button)
        back.setFocus()
        self.dialog_open = True
        try:
            yes = dialog.exec() == QDialog.DialogCode.Accepted
        finally:
            self.dialog_open = False
            dialog.deleteLater()
        if not yes and self.stage=="quiz":
            self.desktop.activateWindow()
            if self.quiz.current is not None:
                self.controls["answer"].setFocus()
            if self.feedback_complete:
                self.finish_feedback(self.generation)
        return yes

    def request_exit(self,destination):
        if self.stage == "home":
            return
        if self.stage == "quiz" and self.quiz.current is not None:
            if not self.confirm_exit(destination):
                return
        if destination == "module":
            self.show_module(self.module)
        elif destination == "modules" and self.catalog:
            self.show_modules()
        else:
            self.show_home()

    def finish_partial(self):
        if self.stage != "quiz" or self.reacting or self.dialog_open or self.quiz.current is None or not self.quiz.processed:
            return
        self.quiz.finish_early()
        self.publish_results()

    def publish_results(self):
        if self.published_quiz is self.quiz:
            return
        self.published_quiz = self.quiz
        if self.session and self.quiz.ended_early:
            self.correction_chain_complete = False
        self.session.append(self.quiz.results)
        self.show_results(celebrate=True)

    def place_results_avatar(self, elapsed):
        bottom = self.result_hero_bottom()
        launch = max(0, min(1, (elapsed-.37)/.8)) if self.finale.started is not None else 0
        wobble = 8*launch*math.sin(19*elapsed)
        self.place(self.avatar, 1023+wobble-18*launch, 69-15*launch, 486+36*launch, bottom-58+10*launch)

    def reveal_finale(self):
        if self.finale.particles:
            self.desktop.sound.play("finale", hold=self.finale.confetti_seconds)
        self.avatar.stop()
        self.avatar.hide()
        event = self.result_event
        correct, total = self.quiz.correct_count, self.quiz.processed
        self.say(event, correct=correct, remaining=total-correct)

    def show_results(self, celebrate=False):
        self.step_into("results")
        if celebrate:
            self.desktop.sound.play("finish")
        total = self.quiz.processed
        correct = self.quiz.correct_count
        retry_session = len(self.session) > 1
        complete_retry = retry_session and self.correction_chain_complete
        self.result_event = result_feedback(correct, total, complete_retry and not self.quiz.ended_early)
        if self.quiz.ended_early:
            self.say("dictation_ended_early")
        else:
            self.say(self.result_event, correct=correct, remaining=total-correct)
        reward = scene_reward(correct, total, complete_retry, self.quiz.ended_early)
        opening, ms = (), None
        if celebrate and self.quiz.ended_early:
            opening, ms = ("confused",), 900
        if reward is not None and celebrate and self.finale.prepare():
            if self.quiz.ended_early:
                opening, ms = ("confused", "happy"), 2200
            else:
                opening, ms = ("celebration" if reward != "high" else "happy",), 1350
        self.avatar.hold_result(result_pose(self.result_event), opening, ms)
        self.controls["table"] = ResultTable(self,self.quiz.results)
        retry = self.quiz.retry()
        self.action("retry","Повторить ошибки",lambda: self.start_quiz(retry),icon="repeat",tone="honey")
        self.controls["retry"].setEnabled(retry is not None)
        self.action("new","Новый диктант",lambda: self.new_quiz(self.quick),icon="pencil",tone="blue")
        self.action("result_home","Главное меню",self.show_home,icon="home")
        if reward is not None and self.published_quiz is self.quiz:
            if celebrate:
                self.finale.start(reward, self.quiz.ended_early)
            else:
                self.finale.settled(reward)
        elif self.result_event == "high" and celebrate:
            self.effect_at = monotonic()
            randomiser = Random(23)
            self.particles = [(randomiser.uniform(864,1473),randomiser.uniform(75,400),
                               randomiser.uniform(0,6), i%2) for i in range(10)]
            self.effect_timer.start()
        self.refresh()
        self.controls["retry" if retry else "new"].setFocus()

    def result_hero_bottom(self):
        return min(442, self.h*.46)

    def results_geometry(self):
        y = self.result_hero_bottom()+34
        # Short attempts don't need an empty full-height white box.
        height = min(50+53*self.quiz.processed, max(130,self.h-y-140))
        return y, height, min(self.h-106, y+height+40)

    def results_paint(self,p):
        total,correct = self.quiz.processed,self.quiz.correct_count
        score = 100*correct/total
        top = self.result_hero_bottom()
        edge = top-78
        scene_bg(p,R(23,77,1490,edge))
        good = self.finale.started is not None or self.result_event in {"all_correct","corrections_success","high"}
        titles = {"all_correct":"Диктант без ошибок!","high":"Отличный результат!",
                  "medium":"Ещё немного практики","low":"Нужно ещё немного\nпотренироваться",
                  "corrections_success":"Ошибки исправлены!"}
        title = titles[self.result_event]
        if self.result_event == "medium" and good:
            title = "Хороший результат!"
        if correct == total and (self.quiz.ended_early or (len(self.session)>1 and not self.correction_chain_complete)):
            title = "Без ошибок!"
        text(p,title,R(81,91,745,121),63 if good else 54,950,DEEP,LEFT,True)
        rays(p, 743 if good else 751, 133, 39)
        chip(p,f"МОДУЛЬ {self.number():02d}  /  {self.title().upper()}",
             R(81,213,min(719,340+len(self.title())*7), 45),size=23)
        card_y = 275
        box_h = top-card_y-22
        round_box(p,R(77,card_y,729,box_h),32,WHITE,shadow=True)
        if good:
            svg(p,"trophy",R(105,card_y+14,105,box_h-28))
            left = 234
        else:
            left = 105
        text(p,f"{correct} из {total}",R(left,card_y+5,285,box_h*.55),58,950)
        note = f"Проверено: {total} из {self.quiz.total} слов" if self.quiz.ended_early else f"Проверено: {total} слов"
        text(p,note,R(left,card_y+box_h*.54,372,31),23,700,COFFEE)
        if self.quiz.ended_early:
            text(p,"Завершён досрочно",R(left,card_y+box_h*.74,360,29),19,800,MUTED)
        if not good:
            progress(p,R(381,card_y+27,244,20),correct,total)
            chip(p,f"{score:.0f}%",R(668,card_y+13,105,48),tint=ICE,size=26)
        else:
            circle = R(663,card_y+(box_h-99)/2,99,99)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(colour(SKY),12))
            p.drawEllipse(circle)
            p.setPen(QPen(colour(HONEY),12,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
            p.drawArc(circle,90*16,round(-score*3.6*16))
            text(p,f"{score:.0f}%",circle,29,950,DEEP,CENTER)
        self.coach_ground(p,R(1113,top-68,352,25))
        sparkle(p,1437,144,26)
        sparkle(p,1487,194,15)
        bubble(p,speech_rect(844, 111, 294, 173),self.speech,size=26, opacity=self.personality.opacity)
        if self.effect_at is not None:
            elapsed = monotonic()-self.effect_at
            opacity = min(1,max(0,(3.8-elapsed)*1.25))
            p.save()
            p.setOpacity(opacity)
            for x,y,z,tone in self.particles:
                yy = 86 + (y-86 + 28*elapsed) % max(90,top-105)
                xx = x+math.sin(z+elapsed*2)*9
                # Keep the text, actual mascot and button targets clear.
                if (xx<1160 and yy<290) or (1100<xx<1410 and yy>142):
                    continue
                p.save()
                p.translate(xx,yy)
                p.rotate(z*75+55*elapsed)
                round_box(p,R(-6,-3,13,6),2,HONEY if tone else "#629BC5")
                p.restore()
            p.restore()
        _, table_h, _ = self.results_geometry()
        round_box(p,R(34,top+18,1468,table_h+30),36,WHITE,shadow=True)

    def home_paint(self, p):
        picker = bool(self.catalog and self.stage == "home")
        scene_bg(p, R(26, 79 if self.stage == "modules" else 22, 1484,
                      343 if self.stage == "modules" else 400))
        title = f"Spotlight {self.book.grade}" if self.stage == "modules" else "Второй учитель"
        text(p, title, R(95, 99 if self.stage == "modules" else 60, 724, 94), 81, 950)
        rays(p, 589 if self.stage == "modules" else 748, 129 if self.stage == "modules" else 90, 45)
        if picker:
            grades = list(self.catalog)
            label = f"{grades[0]}–{grades[-1]} классы"
            primary = "Spotlight — «Английский в фокусе»"
            detail = "Изучай слова и проверяй себя в диктанте."
        else:
            label = f"{self.book.grade} класс" if self.book.grade else "Словарный тренажёр"
            primary = self.book.title
            detail = ", ".join(self.book.authors)
        chip(p, f"Английский язык · {label}", R(98, 205 if self.stage == "modules" else 171, 568, 56), size=30)
        text_fit(p, primary, R(105, 266 if self.stage == "modules" else 250, 660, 54), 33, 850)
        text_fit(p, detail, R(107, 324 if self.stage == "modules" else 309, 665, 49), 23, 650, COFFEE)
        self.coach_ground(p, R(1118, 382, 333, 27))
        sparkle(p, 1444, 94, 24)
        sparkle(p, 1473, 151, 15)
        bubble(p, speech_rect(821, 110, 341, 168), self.speech, size=28, opacity=self.personality.opacity, tail_offset=150)
        text(p, "Выбери класс" if picker else "Выбери модуль",
             R(40, 440, 450, 62), 50, 900, COFFEE)
        rays(p, 449, 475, 37, BLUE)
        bottom = self.home_grid_bottom()
        if "about" in self.controls:
            text(p, PROJECT_CREDIT, R(34, bottom+10, BASE_W-68, 23), 17, 750, MUTED, CENTER)
            text(p, AUTHOR_CREDIT, R(34, bottom+34, BASE_W-68, 21), 17, 700, MUTED, CENTER)

    @staticmethod
    def coach_ground(p, rect):
        solid(p, "#A4CBE2")
        p.drawEllipse(rect)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), colour(MILK))
        p.translate(self.ox, self.oy)
        p.scale(self.sc, self.sc)
        painters = {"home": self.home_paint, "modules": self.home_paint, "module": self.module_paint,
                    "study": self.study_paint, "quiz": self.quiz_paint,
                    "results": self.results_paint}
        if self.stage in painters:
            painters[self.stage](p)

    def animate_effect(self):
        if self.effect_at is None or monotonic()-self.effect_at > 3.8:
            self.effect_timer.stop()
            self.effect_at = None
        self.update()


def main():
    parser = argparse.ArgumentParser(description="Словарный тренажёр «Второй учитель»")
    parser.add_argument("--dataset", type=Path, help="Открыть один внешний словарь без меню классов")
    parser.add_argument("--windowed", action="store_true")
    args = parser.parse_args()
    set_windows_identity()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("VtoroyUchitel")
    app.setApplicationVersion(APP_VERSION)
    app.setWindowIcon(QIcon(str(ICON)))
    init_font()
    try:
        catalog = None if args.dataset else load_catalog(DATA)
        book = load_dataset(args.dataset) if args.dataset else catalog[6]
    except ValueError as error:
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.critical(None, "Словарь не загружен", str(error))
        return 2
    try:
        voice = load_voice(DATA / "chomik_phrases.json")
    except (ValueError, OSError):
        voice = {}
    desktop = Desktop(book, voice, Settings.load(), catalog=catalog)
    desktop.open(windowed=args.windowed)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
