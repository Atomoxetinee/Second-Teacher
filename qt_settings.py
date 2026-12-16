"""Small local preferences file and modal editor."""
import json
from pathlib import Path

from PySide6.QtCore import QIODevice, QSaveFile, QStandardPaths, Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QPushButton, QSlider, QVBoxLayout)

from qt_design import BLUE, COFFEE, DEEP, HONEY, ICE, LINE, MILK, SKY, WHITE, font

DEFAULTS = {
    "music_enabled": True, "music_volume": 24,
    "effects_enabled": True, "effects_volume": 45,
    "typing_enabled": True, "voice_volume": 85,
    "autoplay": False, "fullscreen": True,
}


def valid(key, value):
    if key not in DEFAULTS or type(value) is not type(DEFAULTS[key]):
        return False
    return type(value) is bool or 0 <= value <= 100


class Settings:
    def __init__(self, path, raw):
        self.path = Path(path) if path is not None else None
        self.data = DEFAULTS.copy()
        if isinstance(raw, dict):
            self.data.update((key, value) for key, value in raw.items() if valid(key, value))

    @classmethod
    def load(cls, path=None):
        if path is None:
            base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppConfigLocation)
            path = Path(base) / "VtoroyUchitel" / "settings.json"
        path = Path(path)
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        return cls(path, raw)

    def save(self):
        if self.path is None:
            return True
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            return False
        file = QSaveFile(str(self.path))
        if not file.open(QIODevice.OpenModeFlag.WriteOnly):
            return False
        content = (json.dumps(self.data, indent=2) + "\n").encode("utf-8")
        if file.write(content) != len(content):
            file.cancelWriting()
            return False
        return file.commit()

    def update(self, key, value):
        if not valid(key, value):
            raise ValueError(f"Недопустимая настройка: {key}")
        self.data[key] = value
        return self.save()

    def reset(self):
        self.data.update(DEFAULTS)
        return self.save()


class SettingsDialog(QDialog):
    def __init__(self, parent, settings, on_change):
        super().__init__(parent, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.settings, self.on_change = settings, on_change
        self.setWindowTitle("Настройки")
        self.setModal(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFont(font(16, 750))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        panel = QFrame(self)
        panel.setObjectName("settingsPanel")
        layout.addWidget(panel)
        main = QVBoxLayout(panel)
        main.setContentsMargins(25, 20, 25, 20)
        main.setSpacing(12)

        heading = QHBoxLayout()
        title = QLabel("Настройки")
        title.setFont(font(29, 900))
        heading.addWidget(title)
        heading.addStretch()
        close = self._button("Готово", self.accept, "primary")
        heading.addWidget(close)
        main.addLayout(heading)

        controls = QGridLayout()
        controls.setHorizontalSpacing(14)
        controls.setVerticalSpacing(9)
        controls.setColumnStretch(1, 1)
        main.addLayout(controls)
        self.widgets, self.values = {}, {}
        self._switch(controls, 0, "music_enabled", "Фоновая музыка")
        self._slider(controls, 1, "music_volume", "Громкость музыки")
        self._switch(controls, 2, "effects_enabled", "Звуковые эффекты")
        self._slider(controls, 3, "effects_volume", "Громкость эффектов")
        self._switch(controls, 4, "typing_enabled", "Звуки клавиатуры")
        self._slider(controls, 5, "voice_volume", "Громкость озвучивания")
        self._switch(controls, 6, "autoplay", "Автоматически озвучивать новые слова")
        self._switch(controls, 7, "fullscreen", "Полноэкранный режим")

        self.status = QLabel("")
        self.status.setFont(font(13, 700))
        self.status.setStyleSheet(f"color:{COFFEE};")
        self.status.hide()
        main.addWidget(self.status)
        main.addWidget(self._button("Восстановить настройки по умолчанию", self._reset, "secondary"))
        self.setMinimumWidth(420)
        self.setStyleSheet(f"""
            QFrame#settingsPanel {{background:{MILK};border:1px solid {SKY};border-radius:24px;}}
            QLabel, QCheckBox {{color:{DEEP};}}
            QCheckBox {{spacing:9px;min-height:25px;padding:2px;}}
            QCheckBox:focus {{border:1px solid {BLUE};border-radius:5px;padding:1px;}}
            QCheckBox::indicator {{width:20px;height:20px;border:1px solid {SKY};border-radius:6px;background:{WHITE};}}
            QCheckBox::indicator:checked {{background:{BLUE};border:3px solid {SKY};width:16px;height:16px;}}
            QSlider::groove:horizontal {{height:6px;background:{SKY};border-radius:3px;}}
            QSlider::handle:horizontal {{width:15px;margin:-5px 0;background:{HONEY};border-radius:7px;border:1px solid {BLUE};}}
            QSlider:focus {{border:1px solid {BLUE};border-radius:5px;}}
            QPushButton {{background:{ICE};color:{DEEP};border:1px solid {LINE};border-radius:11px;padding:7px 13px;}}
            QPushButton#primary {{background:{HONEY};}}
            QPushButton:hover {{border-color:{SKY};}}
            QPushButton:focus {{border-color:{BLUE};}}
        """)
        close.setFocus()

    def _button(self, label, handler, name):
        button = QPushButton(label)
        button.setObjectName(name)
        button.setAutoDefault(False)
        button.clicked.connect(handler)
        return button

    def _switch(self, grid, row, key, title):
        field = QCheckBox(title)
        field.setChecked(self.settings.data[key])
        field.toggled.connect(lambda checked: self._changed(key, checked))
        self.widgets[key] = field
        grid.addWidget(field, row, 0, 1, 3)

    def _slider(self, grid, row, key, title):
        caption = QLabel(title)
        caption.setFont(font(15, 650))
        field = QSlider(Qt.Orientation.Horizontal)
        field.setAccessibleName(title)
        field.setRange(0, 100)
        field.setValue(self.settings.data[key])
        field.valueChanged.connect(lambda value: self._changed(key, value))
        self.widgets[key] = field
        value = QLabel(f"{field.value()}%")
        value.setMinimumWidth(42)
        value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.values[key] = value
        grid.addWidget(caption, row, 0)
        grid.addWidget(field, row, 1)
        grid.addWidget(value, row, 2)

    def _message(self, saved):
        self.status.setText("" if saved else "Не удалось записать настройки на диск.")
        self.status.setVisible(not saved)

    def _changed(self, key, value):
        if key in self.values:
            self.values[key].setText(f"{value}%")
        self._message(self.settings.update(key, value))
        self.on_change(key, value)

    def _reset(self):
        changed = tuple(DEFAULTS)
        self._message(self.settings.reset())
        for key in changed:
            field = self.widgets[key]
            prior = field.blockSignals(True)
            value = DEFAULTS[key]
            if isinstance(field, QSlider):
                field.setValue(value)
                self.values[key].setText(f"{value}%")
            else:
                field.setChecked(value)
            field.blockSignals(prior)
            self.on_change(key, value)
