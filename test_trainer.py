"""Small independent checks of grading, data validation and CLI flow."""
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

from trainer_core import Card, Quiz, load_book, load_dataset

ROOT = Path(__file__).parent
DEMO = ROOT / "tests/fixtures/demo.json"


class TrainerTests(unittest.TestCase):
    def setUp(self):
        self.book = load_book(DEMO)

    def test_book(self):
        self.assertEqual(len(self.book.modules), 2)
        self.assertIn("Не из школьного учебника", self.book.source)

    def test_normalization(self):
        card = Card("don't worry", "не переживай", "Please don't worry.")
        self.assertTrue(card.accepts(" DON’T   WORRY "))

    def test_alternatives_and_typos(self):
        card = self.book.modules[0].cards[2]
        self.assertTrue(card.accepts(" SUBWAY "))
        self.assertFalse(card.accepts("subawy"))
        self.assertFalse(card.accepts(" "))

    def test_retry_does_not_change_original_score(self):
        cards = self.book.modules[0].cards
        quiz = Quiz(cards, random.Random(3))
        missed = quiz.current
        quiz.submit("")
        while quiz.current is not None:
            quiz.submit(quiz.current.en)
        self.assertEqual(quiz.correct_count, 3)
        retry = quiz.retry()
        self.assertEqual(retry.current, missed)
        self.assertTrue(retry.submit(missed.en).correct)
        self.assertIsNone(retry.retry())
        self.assertEqual(quiz.correct_count, 3)

    def test_state_errors(self):
        quiz = Quiz(self.book.modules[0].cards[:1])
        with self.assertRaises(ValueError):
            quiz.retry()
        quiz.submit(quiz.current.en)
        with self.assertRaises(ValueError):
            quiz.submit("again")
        with self.assertRaises(ValueError):
            Quiz([])

    def test_duplicate_prompt(self):
        data = json.loads(DEMO.read_text(encoding="utf-8"))
        data["modules"][0]["cards"].append(data["modules"][0]["cards"][0])
        with tempfile.TemporaryDirectory() as path:
            filename = Path(path) / "words.json"
            filename.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "повтор русской подсказки"):
                load_book(filename)

    def test_split_dataset_and_unknown_unit(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            objects = {
                "textbook": {"grade": 6, "title": "Демо", "source_note": "Тест"},
                "units": [{"id": "u01", "title": "Школа"}],
                "vocabulary": [{
                    "id": "u01_01", "unit_id": "u01", "en": "ruler",
                    "ru": "линейка", "prompt_ru": "линейка для черчения",
                    "answers": ["ruler"], "example_en": "I have a ruler.",
                    "example_ru": "У меня есть линейка.", "part_of_speech": "noun",
                }],
            }
            for name, value in objects.items():
                (path / f"{name}.json").write_text(json.dumps(value), encoding="utf-8")
            card = load_dataset(path).modules[0].cards[0]
            self.assertEqual(card.ru, "линейка для черчения")
            self.assertEqual(card.translation, "линейка")
            self.assertTrue(card.accepts("Ruler"))
            objects["vocabulary"][0]["unit_id"] = "missing"
            (path / "vocabulary.json").write_text(json.dumps(objects["vocabulary"]), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "неизвестный модуль"):
                load_dataset(path)

    def test_phrase_rotation_and_missing_context(self):
        from chomik import PhraseBook

        book = PhraseBook({"progress": ["Осталось: {remaining}", "Ещё {remaining}"],
                           "study_only": ["Слово: {word}"]}, random.Random(3))
        first = book.choose("progress", remaining=2)
        second = book.choose("progress", remaining=2)
        self.assertNotEqual(first, second)
        self.assertIn("2", first)
        self.assertEqual(book.choose("study_only"), "")
        self.assertEqual(book.choose("unknown"), "")

    def test_cli_with_real_standard_input(self):
        # Supply answers in the same documented, repeatable random order.
        quiz = Quiz(self.book.modules[0].cards, random.Random(9))
        answers = ["2.0", "1", ""]
        first = quiz.current.en
        quiz.submit("")
        answers.append("")
        while quiz.current is not None:
            answers.append(quiz.current.en)
            quiz.submit(quiz.current.en)
        answers.extend(["да", first, ""])
        result = subprocess.run(
            [sys.executable, "-X", "utf8", str(ROOT / "trainer_cli.py"), "--data", str(DEMO), "--seed", "9"],
            cwd=ROOT.parent, input="\n".join(answers) + "\n",
            text=True, encoding="utf-8", capture_output=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Такого номера нет", result.stdout)
        self.assertIn("Результат попытки: 3/4", result.stdout)
        self.assertIn("Результат попытки: 1/1", result.stdout)
        self.assertIn("пропуск", result.stdout)


if __name__ == "__main__":
    unittest.main()
