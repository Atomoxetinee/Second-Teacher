"""Catalog separation and real controls for changing the active school book."""
import json
from pathlib import Path
import tempfile
import unittest

from trainer_core import load_catalog
from test_qt_shell import QApplication

if QApplication:
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from trainer_qt import Desktop, init_font


def sample_catalog(folder):
    """Make equal module IDs across classes to test isolation rather than accidental uniqueness."""
    for grade in (2, 6, 9):
        destination = folder if grade == 6 else folder / "grades" / str(grade)
        destination.mkdir(parents=True, exist_ok=True)
        words = [
            {"id": f"u01-{number}", "unit_id": "u01", "en": f"word {grade}-{number}",
             "ru": f"слово {number}", "prompt_ru": f"слово {number}",
             "answers": [f"word {grade}-{number}"], "example_en": f"I know word {number}.",
             "example_ru": f"Я знаю слово {number}.", "part_of_speech": "noun"}
            for number in range(1, 8)
        ]
        for name, value in {
            "textbook": {"grade": grade, "title": f"Spotlight {grade}", "source_note": "Test"},
            "units": [{"id": "u01", "title": "Module 1 — A lesson"}],
            "vocabulary": words,
        }.items():
            (destination / f"{name}.json").write_text(json.dumps(value), encoding="utf-8")
    return load_catalog(folder)


class CatalogTests(unittest.TestCase):
    def test_book_order_and_namespace_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            books = sample_catalog(Path(tmp))
            self.assertEqual(list(books), [2, 6, 9])
            self.assertEqual({book.modules[0].id for book in books.values()}, {"u01"})
            for number, book in books.items():
                self.assertEqual(book.grade, number)
                self.assertTrue(all(card.en.startswith(f"word {number}-") for card in book.modules[0].cards))

    def test_wrong_grade_does_not_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sample_catalog(root)
            (root / "grades" / "9").rename(root / "grades" / "8")
            with self.assertRaisesRegex(ValueError, "8 класса"):
                load_catalog(root)


@unittest.skipUnless(QApplication, "PySide6-Essentials отсутствует")
class GradePickerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        init_font()

    def test_switch_reset_and_modes(self):
        with tempfile.TemporaryDirectory() as tmp:
            books = sample_catalog(Path(tmp))
        main = Desktop(books[6], {}, catalog=books)
        self.addCleanup(main.deleteLater)
        self.addCleanup(main.close)
        main.resize(1280, 800)
        main.show()
        page = main.studio
        QTest.qWait(20)

        def click(key):
            control = page.controls[key]
            self.assertTrue(control.isVisible())
            QTest.mouseClick(control, Qt.MouseButton.LeftButton, pos=QPoint(
                control.width() // 2, control.height() // 2))
            QTest.qWait(15)

        self.assertEqual(page.stage, "home")
        self.assertIsNone(page.book)
        for grade in (2, 9, 6):
            click(f"grade{grade}")
            self.assertEqual(page.stage, "modules")
            self.assertIs(page.book, books[grade])
            click("unit0")
            self.assertIs(page.module, books[grade].modules[0])
            click("mode0")
            self.assertEqual(page.stage, "study")
            self.assertEqual(page.speech, page.module.cards[0].example)
            click("module")
            click("modules")
            self.assertEqual(page.stage, "modules")
            click("unit0")
            click("mode1")
            self.assertEqual(page.quiz.total, 6)
            self.assertIn(page.quiz.current, books[grade].modules[0].cards)
            page.confirm_exit = lambda _: True
            click("module")
            click("mode2")
            self.assertEqual(page.quiz.total, 7)
            self.assertEqual(page.quiz.processed, 0)
            click("home")
            self.assertEqual(page.stage, "home")
            self.assertIsNone(page.book)
            self.assertIsNone(page.quiz)
            self.assertIsNone(page.module)
            self.assertFalse(page.session)


if __name__ == "__main__":
    unittest.main()
