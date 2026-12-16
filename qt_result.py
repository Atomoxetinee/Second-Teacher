"""Accessible native Qt results table with project-specific drawing."""
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRectF, Qt
from PySide6.QtGui import QPen
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QStyledItemDelegate, QTableView

from lesson_feedback import answer_feedback
from qt_design import (DEEP, SKY, LINE, WHITE, LEFT, STATUSES,
                       colour, font, round_box, svg, text, text_fit)
from trainer_core import normalize

HEADINGS = ("Статус", "Русская подсказка", "Твой ответ", "Верное написание")


class Results(QAbstractTableModel):
    def __init__(self, results, parent=None):
        super().__init__(parent)
        self.rows = []
        for result in results:
            event = answer_feedback(result)
            accepted = {}
            for spelling in (result.card.en,) + result.card.alternatives:
                accepted.setdefault(normalize(spelling), spelling)
            self.rows.append((event, (STATUSES[event][0], result.card.ru, result.answer or "—",
                                      " / ".join(accepted.values()))))

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(HEADINGS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return HEADINGS[section]

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        event, row = self.rows[index.row()]
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole, Qt.ItemDataRole.AccessibleTextRole):
            return row[index.column()]
        if role == Qt.ItemDataRole.UserRole:
            return event


class Header(QHeaderView):
    def __init__(self, parent):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.factor = 1

    def paintSection(self, p, rect, col):
        if not rect.isValid():
            return
        bg = "#D5EBF8"
        p.fillRect(rect, colour(bg))
        data = self.model().headerData(col, Qt.Orientation.Horizontal)
        text(p, data, QRectF(rect).adjusted(20*self.factor, 0, -6, 0), 23*self.factor, 900)


class RowPaint(QStyledItemDelegate):
    def paint(self, p, option, index):
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing)
        r = QRectF(option.rect)
        sc = option.widget.factor if hasattr(option.widget, "factor") else 1
        status = index.data(Qt.ItemDataRole.UserRole)
        word, tint, ink, icon = STATUSES[status]
        col = index.column()
        selected = option.widget.currentIndex() == index and option.widget.hasFocus()
        bg = "#F2F8FC" if index.row()%2 else WHITE
        p.fillRect(option.rect, colour(bg))
        p.setPen(QPen(colour(LINE), 1))
        p.drawLine(r.bottomLeft(), r.bottomRight())
        if selected:
            round_box(p, r.adjusted(1,1,-1,-1), 5, bg, outline=SKY)
        if col == 0:
            badge = QRectF(r.x()+17*sc, r.y()+r.height()*.16,
                           min(r.width()-28*sc,195*sc), r.height()*.68)
            round_box(p, badge, badge.height()/2, tint)
            svg(p, icon, QRectF(badge.x()+11*sc, badge.center().y()-11*sc, 22*sc, 22*sc))
            text(p, word, badge.adjusted(42*sc,0,-5,0), 22*sc, 900, ink)
        else:
            p.setFont(font(23*sc, 800 if col == 3 else 700))
            room = r.adjusted(20*sc, 0, -14*sc, 0)
            weight = 800 if col == 3 else 700
            pen = ink if col == 2 and status != "answer_correct" else DEEP
            value = index.data()
            if col == 1:
                text_fit(p,value,room,23*sc,weight,pen,LEFT,max(9,round(16*sc)))
            else:
                value = p.fontMetrics().elidedText(value, Qt.TextElideMode.ElideRight, int(room.width()))
                text(p,value,room,23*sc,weight,pen,LEFT)
        p.restore()


class ResultTable(QTableView):
    def __init__(self, parent, results):
        super().__init__(parent)
        self.factor = 1
        self.setAccessibleName("Разбор ответов")
        self.setModel(Results(results, self))
        self.setItemDelegate(RowPaint(self))
        self.setHorizontalHeader(Header(self))
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.verticalHeader().hide()
        self.setShowGrid(False)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setStyleSheet("QTableView {background:white;border:0;} QHeaderView {background:#D5EBF8;border:0;}")

    def fit_fonts(self, factor):
        self.factor = self.horizontalHeader().factor = factor
        self.horizontalHeader().setFixedHeight(round(46*factor))
        self.verticalHeader().setDefaultSectionSize(round(53*factor))
