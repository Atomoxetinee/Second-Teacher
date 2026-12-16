"""Integration and integrity checks for the exact shipped data."""
from pathlib import Path
import random
import subprocess
import sys
import unittest

from trainer_core import load_dataset, Quiz
from trainer_cli import load_voice
from validate_vocabulary import validate


BASE = Path(__file__).parent


class ReleaseTests(unittest.TestCase):
    def test_vocabulary_and_phrases(self):
        cards, counts = validate(BASE / 'data')
        self.assertEqual(len(cards), 169)
        self.assertEqual(len(counts), 10)
        events = load_voice(BASE / 'data' / 'chomik_phrases.json')
        self.assertEqual(len(events), 27)
        self.assertEqual(sum(map(len, events.values())), 107)
        for group in events.values():
            self.assertEqual(len(group), len(set(group)))

    def test_spotlight_titles_and_authors(self):
        book = load_dataset(BASE / 'data')
        titles = ["Who’s who?", "Here we are!", "Getting around", "Day after day",
                  "Feasts", "Leisure activities", "Now & then", "House Rules",
                  "Food & Refreshments", "Holiday Time"]
        self.assertEqual([m.title for m in book.modules],
                         [f"Module {i} — {t}" for i, t in enumerate(titles, 1)])
        self.assertEqual(len(book.authors), 4)
        self.assertIn("В. Эванс", book.authors)

    def test_cli_with_all_ten_modules(self):
        book = load_dataset(BASE / 'data')
        for index, module in enumerate(book.modules, 1):
            with self.subTest(module=module.id):
                quiz = Quiz(module.cards, random.Random(12))
                missed = quiz.current.en
                answers = ['WRONG ON PURPOSE']
                quiz.submit(answers[0])
                while quiz.current:
                    answers.append(quiz.current.en)
                    quiz.submit(answers[-1])
                lines = [str(index), '', *answers, 'да', missed, '']
                result = subprocess.run(
                    [sys.executable, str(BASE / 'trainer_cli.py'), '--dataset', str(BASE / 'data'), '--seed', '12'],
                    input='\n'.join(lines) + '\n', text=True, capture_output=True, timeout=5,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f'Результат попытки: {quiz.total - 1}/{quiz.total}', result.stdout)
                self.assertIn(f'WRONG ON PURPOSE → {missed}', result.stdout)
                self.assertIn('Результат попытки: 1/1', result.stdout)
                self.assertFalse(result.stderr, result.stderr)


if __name__ == '__main__':
    unittest.main()
