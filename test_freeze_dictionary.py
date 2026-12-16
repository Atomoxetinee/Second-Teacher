"""Regression cases for production vocabulary and independently checked grading."""
import random
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lesson_feedback import answer_feedback, result_feedback
from trainer_core import Card, Quiz, load_book, load_dataset, normalize
from validate_vocabulary import validate

ROOT = Path(__file__).parent
DATA = ROOT / "data"


class FreezeDictionaryTests(unittest.TestCase):
    def test_all_live_cards_and_units(self):
        rows, counts = validate(DATA)
        book = load_dataset(DATA)
        cards = [card for module in book.modules for card in module.cards]
        self.assertEqual(len(cards), 169)
        self.assertEqual(len(counts), 10)
        self.assertEqual(len({normalize(card.en) for card in cards}), len(cards))
        for row, card in zip(rows, cards):
            with self.subTest(word=card.en):
                self.assertEqual(card.en, row["en"])
                self.assertEqual(card.ru, row["prompt_ru"])
                self.assertTrue(card.accepts("   " + card.en.upper() + "\t"))
                self.assertFalse(card.accepts(card.en + "x"))
                self.assertEqual(set(map(normalize, card.alternatives)), set(map(normalize, row["answers"])))

    def test_british_and_typographic_marks_and_exact_vs_typo(self):
        book = load_dataset(DATA)
        cards = {card.en: card for module in book.modules for card in module.cards}
        for uk, us in (("favourite", "favorite"), ("centre", "center"), ("flat", "apartment"),
                       ("autumn", "fall")):
            self.assertTrue(cards[uk].accepts(uk))
            self.assertFalse(cards[uk].accepts(us))
            self.assertIn("британск", cards[uk].ru.lower())
        self.assertFalse(cards["passport"].accepts("paßport"))
        self.assertFalse(cards["film"].accepts("ﬁlm"))
        phrases = Card("don't worry", "не переживай", "Please don't worry.")
        for variant in ["DON’T WORRY", "  Don‘t\t worry  ", "don't worry"]:
            self.assertTrue(phrases.accepts(variant))
        for typed, status in [("swtich", "answer_typo"), ("swit!h", "answer_wrong"), ("   ", "answer_skipped")]:
            q = Quiz([Card("switch", "переключить", "Switch it off.")])
            self.assertEqual(answer_feedback(q.submit(typed)), status)
            self.assertEqual(q.correct_count, 0)

    def test_explicit_skip_early_score_then_independent_retries_in_every_module(self):
        for module in load_dataset(DATA).modules:
            with self.subTest(module=module.id):
                initial = Quiz(module.cards, rng=random.Random(741))
                for _ in range(7):
                    initial.submit(initial.current.en)
                explicit_skip = initial.current
                initial.submit("")
                wrong = initial.current
                initial.submit("не английский ответ")
                unseen = initial.current
                initial.finish_early()
                self.assertEqual((initial.correct_count, initial.processed), (7, 9))
                self.assertEqual(result_feedback(initial.correct_count, initial.processed), "medium")
                self.assertNotIn(unseen, [r.card for r in initial.results])
                retry = initial.retry()
                retried = set()
                while retry.current:
                    card = retry.current
                    retried.add(card)
                    retry.submit(card.en if card == explicit_skip else "")
                self.assertEqual(retried, {wrong, explicit_skip})
                remaining = retry.retry()
                self.assertEqual(remaining.total, 1)
                self.assertIs(remaining.current, wrong)
                self.assertTrue(remaining.submit(wrong.en).correct)
                self.assertIsNone(remaining.retry())
                self.assertEqual(initial.correct_count, 7)

    def test_ambiguous_malformed_json_is_rejected_with_readable_error(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "words.json"
            path.write_text('{"title":"one","title":"two"}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "повторный ключ title"):
                load_book(path)
            path.write_text(
                '{"title":"x","source":"y","modules":[{"id":"m","title":"x","cards":'
                '[{"en":"pen","ru":"ручка","example":"A pen.","ipa":42}]}]}',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "поле ipa должно быть текстом"):
                load_book(path)


if __name__ == "__main__":
    unittest.main()
