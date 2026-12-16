"""Small project credits, styled alongside the preferences dialog."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout
from qt_design import BLUE, DEEP, HONEY, ICE, MILK, SKY, MUTED, font

APP_VERSION = "0.5.0"
PROJECT_CREDIT = "Авторский учебный проект · 2026"
AUTHORS = "Терентьева Аглая и Иркитова Элина"
AUTHOR_CREDIT = f"Разработчики — {AUTHORS}"


class AboutDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle("О проекте")
        self.setModal(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(2, 2, 2, 2)
        panel = QFrame(self)
        panel.setObjectName("aboutPanel")
        outer.addWidget(panel)
        root = QVBoxLayout(panel)
        root.setContentsMargins(14, 11, 14, 11)
        root.setSpacing(5)

        heading = QHBoxLayout()
        label = self.label("Второй учитель", 24, 900)
        heading.addWidget(label)
        heading.addStretch()
        close = QPushButton("Закрыть")
        close.setFont(font(14, 800))
        close.setAutoDefault(False)
        close.clicked.connect(self.accept)
        heading.addWidget(close)
        root.addLayout(heading)

        description = self.label("Интерактивный тренажёр английской лексики для учащихся 2–9 классов.", 14, 750)
        description.setWordWrap(True)
        root.addWidget(description)
        purpose = self.label(
            "Проект выполнен в рамках программы дополнительного профессионального образования "
            "(ДПО) по программированию на Python.", 13, 650,
        )
        purpose.setWordWrap(True)
        root.addWidget(purpose)
        root.addWidget(self.label("Авторы проекта", 15, 900))
        credits = self.label("Терентьева Аглая Михайловна\nИркитова Элина Эркеновна", 15, 800)
        credits.setTextFormat(Qt.TextFormat.PlainText)
        root.addWidget(credits)
        affiliation = self.label("Студентки группы ИПМбд01-23\nИнженерная академия РУДН", 13, 700, MUTED)
        affiliation.setTextFormat(Qt.TextFormat.PlainText)
        root.addWidget(affiliation)
        foot = QHBoxLayout()
        foot.addWidget(self.label("Москва · 2026", 14, 850))
        foot.addStretch()
        foot.addWidget(self.label(f"Версия {APP_VERSION}", 13, 700, MUTED))
        root.addLayout(foot)
        self.setFixedWidth(378)
        self.setStyleSheet(f"""
            QFrame#aboutPanel {{background:{MILK};border:1px solid {SKY};border-radius:19px;}}
            QPushButton {{background:{ICE};color:{DEEP};border:1px solid {SKY};border-radius:10px;padding:4px 9px;}}
            QPushButton:hover {{background:{HONEY};}}
            QPushButton:focus {{border:1px solid {BLUE};}}
        """)
        self.ensurePolished()
        outer.activate()
        self.setFixedHeight(outer.totalHeightForWidth(self.width()))
        close.setFocus()

    def label(self, value, size, weight, tint=DEEP):
        label = QLabel(value)
        label.setFont(font(size, weight))
        label.setStyleSheet(f"color:{tint};")
        return label
