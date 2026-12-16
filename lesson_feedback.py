"""Presentation rules, independent of scoring and the Tk window."""
import re
from trainer_core import normalize


def one_edit_apart(left, right):
    """One insertion, deletion, substitution, or adjacent transposition."""
    if left == right or abs(len(left) - len(right)) > 1:
        return False
    if len(left) > len(right):
        left, right = right, left
    if len(left) < len(right):
        index = next((i for i, char in enumerate(left) if char != right[i]), len(left))
        return left[index:] == right[index + 1:]
    diff = [i for i, char in enumerate(left) if char != right[i]]
    if len(diff) == 1:
        return True
    if len(diff) == 2:
        i, j = diff
        return j == i + 1 and left[i] == right[j] and left[j] == right[i]
    return False


def answer_feedback(result):
    if result.correct:
        return "answer_correct"
    if not result.answer.strip():
        return "answer_skipped"
    typed = normalize(result.answer).split()
    if not typed or not all(re.fullmatch(r"[a-z'-]+", token) for token in typed):
        return "answer_wrong"
    for answer in (result.card.en,) + result.card.alternatives:
        expected = normalize(answer).split()
        if len(typed) != len(expected):
            continue
        different = [(a, b) for a, b in zip(typed, expected) if a != b]
        if len(different) == 1:
            a, b = different[0]
            # Do not call 'cat' instead of 'car' a typo. One edit in a
            # longer token is only a possibility, never a correct answer.
            if min(sum(c.isalpha() for c in a), sum(c.isalpha() for c in b)) >= 4 and one_edit_apart(a, b):
                return "answer_typo"
    return "answer_wrong"


def result_feedback(correct, total, is_retry=False):
    if total < 1 or not 0 <= correct <= total:
        raise ValueError("Некорректный счёт диктанта")
    if correct == total:
        return "corrections_success" if is_retry else "all_correct"
    if correct * 5 >= total * 4:
        return "high"
    if correct * 2 >= total:
        return "medium"
    return "low"


def answer_reaction(event, streak):
    """Return full sprite cycles and their shared display window."""
    if event == "answer_correct":
        if streak < 1:
            raise ValueError("Correct answer must begin or continue a streak")
        if streak == 1:
            return ("happy", "happy"), 1760
        if streak == 2:
            return ("happy", "greeting"), 1900
        if streak == 3:
            return ("celebration", "happy"), 2400
        if streak == 5:
            return ("celebration", "greeting", "happy"), 2460
        if streak == 10:
            return ("celebration", "greeting", "celebration"), 2480
        if streak % 2 == 0:
            return ("happy", "greeting"), 1900
        return ("greeting", "happy"), 1820
    return {
        "answer_typo": (("confused", "confused"), 1800),
        "answer_wrong": (("wrong", "wrong"), 2000),
        "answer_skipped": (("skipped", "skipped"), 2000),
    }[event]


def result_reaction(event, early=False):
    sequence, duration = {
        "all_correct": (("celebration", "happy", "celebration"), 4200),
        "high": (("happy", "greeting", "happy"), 3000),
        "medium": (("thinking", "thinking"), 3120),
        "low": (("crying", "crying", "crying"), 3300),
        "corrections_success": (("happy", "celebration", "happy"), 3400),
    }[event]
    if early:
        return ("confused",) + sequence, duration + 900
    return sequence, duration


def result_pose(event):
    """Use one sustained pose from the result's emotional family."""
    return {
        "all_correct": "celebration",
        "corrections_success": "celebration",
        "high": "happy",
        "medium": "thinking",
        "low": "crying",
    }[event]
