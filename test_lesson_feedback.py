"""Feedback does not change marks or reveal the expected answer."""
import unittest
from trainer_core import Card, Quiz
from lesson_feedback import answer_feedback, one_edit_apart, result_feedback


class FeedbackTests(unittest.TestCase):
    def kind(self, typed, en='ferry', aliases=()):
        quiz = Quiz([Card(en, 'подсказка', 'example', aliases)])
        result = quiz.submit(typed)
        kind = answer_feedback(result)
        self.assertEqual(quiz.correct_count, int(kind == 'answer_correct'))
        return kind

    def test_exact_or_normalized_alias(self):
        self.assertEqual(self.kind('  PAVEMENT  ', 'footpath', ('pavement',)), 'answer_correct')

    def test_typo_is_not_a_point(self):
        for text in ['frery', 'ferrry', 'ferr', 'ferryz', 'ferny']:
            with self.subTest(text=text):
                self.assertEqual(self.kind(text), 'answer_typo')
        self.assertEqual(self.kind('pack a suitcaes', 'pack a suitcase'), 'answer_typo')

    def test_clear_error_and_skip(self):
        for text in ['bus', 'fer', 'frny', 'паром', 'road ferry']:
            self.assertEqual(self.kind(text), 'answer_wrong')
        self.assertEqual(self.kind('car', 'cat'), 'answer_wrong')
        self.assertEqual(self.kind('  '), 'answer_skipped')

    def test_single_edit_boundaries(self):
        self.assertTrue(one_edit_apart('ferryx', 'ferry'))
        self.assertTrue(one_edit_apart('ferry', 'xferry'))
        self.assertFalse(one_edit_apart('ferry', 'ferry'))
        self.assertFalse(one_edit_apart('fer', 'ferry'))

    def test_result_bands(self):
        for n, state in [(100, 'all_correct'), (99, 'high'), (80, 'high'),
                         (79, 'medium'), (50, 'medium'), (49, 'low'), (0, 'low')]:
            self.assertEqual(result_feedback(n, 100), state)
        self.assertEqual(result_feedback(4, 5), 'high')
        self.assertEqual(result_feedback(1, 2), 'medium')
        self.assertEqual(result_feedback(1, 1, True), 'corrections_success')
        self.assertEqual(result_feedback(1, 2, True), 'medium')
        with self.assertRaises(ValueError):
            result_feedback(0, 0)
