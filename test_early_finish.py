"""Partial attempts and explicit skips differ from unseen words."""
import unittest

from lesson_feedback import answer_feedback, result_feedback, result_reaction
from trainer_core import Card, Quiz


def words(count):
    return [Card(f"word{i}", f"слово {i}", "I know this word.") for i in range(count)]


class EarlyFinishTests(unittest.TestCase):
    def test_scoring_and_retry_are_over_processed_questions(self):
        quiz = Quiz(words(20))
        for _ in range(8):
            quiz.submit(quiz.current.en)
        quiz.submit("")
        quiz.submit("wrong")
        quiz.finish_early()
        self.assertTrue(quiz.ended_early)
        self.assertEqual((quiz.correct_count, quiz.processed, quiz.total), (8, 10, 20))
        self.assertEqual(result_feedback(quiz.correct_count, quiz.processed), "high")
        self.assertEqual(result_reaction("high")[1], 3000)
        self.assertEqual(result_reaction("high", early=True),
                         (("confused", "happy", "greeting", "happy"), 3900))
        self.assertEqual(answer_feedback(quiz.results[-2]), "answer_skipped")
        self.assertEqual(len(quiz.results), 10)
        retry = quiz.retry()
        self.assertEqual(retry.total, 2)
        retried = {retry.submit(retry.current.en).card.en for _ in range(2)}
        self.assertEqual(retried, {r.card.en for r in quiz.results[-2:]})
        self.assertEqual(quiz.correct_count, 8)

    def test_not_available_with_no_answers_or_after_complete(self):
        quiz = Quiz(words(1))
        with self.assertRaises(ValueError):
            quiz.finish_early()
        quiz.submit(quiz.current.en)
        with self.assertRaises(ValueError):
            quiz.finish_early()
        self.assertFalse(quiz.ended_early)
