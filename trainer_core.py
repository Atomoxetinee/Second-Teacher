"""Offline vocabulary data and dictation logic, independent of the interface."""
from dataclasses import dataclass
import json
from pathlib import Path
import random
from typing import Optional
import unicodedata


def normalize(value):
    """Ignore capitalization, extra spaces and straight/curly apostrophes."""
    value = unicodedata.normalize("NFC", value).replace("’", "'").replace("‘", "'")
    # Do not let Unicode casefold expand a different letter/ligature
    # (e.g. paßport → passport), which is not the expected English spelling.
    return " ".join(value.lower().split())


@dataclass(frozen=True)
class Card:
    en: str
    ru: str
    example: str
    alternatives: tuple = ()
    translation: str = ""
    example_ru: str = ""
    ipa: str = ""
    part_of_speech: str = ""

    def accepts(self, answer):
        return normalize(answer) in {
            normalize(value) for value in (self.en,) + self.alternatives
        }


@dataclass(frozen=True)
class Module:
    id: str
    title: str
    cards: tuple


@dataclass(frozen=True)
class Book:
    title: str
    source: str
    modules: tuple
    authors: tuple = ()
    grade: Optional[int] = None


def _string(data, key, where):
    value = data.get(key)
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise ValueError(f"{where}: поле {key} должно содержать текст")
    return value.strip()


def _objects(data, key, where):
    rows = data.get(key)
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{where}: поле {key} должно быть непустым списком")
    if any(not isinstance(row, dict) for row in rows):
        raise ValueError(f"{where}: каждый элемент {key} должен быть объектом")
    return rows


def _read_json(path):
    def unique_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"{Path(path).name}: повторный ключ {key}")
            obj[key] = value
        return obj

    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"Не удалось прочитать словарь: {error}") from error


def load_book(path):
    """Read the combined demo format."""
    return _parse_book(_read_json(path))


def _parse_book(data, *, grade=None):
    if not isinstance(data, dict):
        raise ValueError("Словарь должен быть объектом JSON")
    title = _string(data, "title", "Словарь")
    source = _string(data, "source", "Словарь")
    modules = []
    ids = set()
    for index, row in enumerate(_objects(data, "modules", "Словарь"), 1):
        where = f"Модуль {index}"
        module_id = _string(row, "id", where)
        if normalize(module_id) in ids:
            raise ValueError(f"{where}: повторный идентификатор {module_id}")
        ids.add(normalize(module_id))
        cards = []
        prompts = set()
        for number, item in enumerate(_objects(row, "cards", where), 1):
            location = f"{where}, карточка {number}"
            en = _string(item, "en", location)
            ru = _string(item, "ru", location)
            example = _string(item, "example", location)
            if normalize(ru) in prompts:
                raise ValueError(f"{location}: повтор русской подсказки {ru}")
            prompts.add(normalize(ru))
            variants = item.get("alternatives", [])
            if not isinstance(variants, list) or any(
                not isinstance(text, str) or not text.strip() or "\x00" in text for text in variants
            ):
                raise ValueError(f"{location}: alternatives должен содержать только непустые строки")
            optional = {"translation": ru, "example_ru": "", "ipa": "", "part_of_speech": ""}
            for key, default in optional.items():
                value = item.get(key, default)
                if not isinstance(value, str) or "\x00" in value:
                    raise ValueError(f"{location}: поле {key} должно быть текстом")
                optional[key] = value.strip()
            cards.append(Card(en, ru, example, tuple(text.strip() for text in variants), **optional))
        modules.append(Module(module_id, _string(row, "title", where), tuple(cards)))
    authors = data.get("authors", [])
    if not isinstance(authors, list) or any(not isinstance(a, str) or not a.strip() for a in authors):
        raise ValueError("Словарь: authors должен содержать имена")
    return Book(title, source, tuple(modules), tuple(authors), grade)


def load_dataset(directory, *, expected_grade=None):
    """Read production-format textbook, units, and vocabulary JSON files."""
    directory = Path(directory)
    meta = _read_json(directory / "textbook.json")
    units = _read_json(directory / "units.json")
    words = _read_json(directory / "vocabulary.json")
    grade = meta.get("grade") if isinstance(meta, dict) else None
    if type(grade) is not int or grade < 1:
        raise ValueError("textbook.json: grade должен быть положительным целым числом")
    if expected_grade is not None and grade != expected_grade:
        raise ValueError(f"{directory.name}: ожидались данные для {expected_grade} класса, получены для {grade}")
    units = _objects({"units": units}, "units", "units.json")
    words = _objects({"words": words}, "words", "vocabulary.json")
    cards_by_unit = {}
    for unit in units:
        unit_id = _string(unit, "id", "units.json")
        if unit_id in cards_by_unit:
            raise ValueError(f"Повтор идентификатора модуля: {unit_id}")
        cards_by_unit[unit_id] = []
    word_ids = set()
    for word in words:
        word_id = _string(word, "id", "vocabulary.json")
        if word_id in word_ids:
            raise ValueError(f"Повтор идентификатора слова: {word_id}")
        word_ids.add(word_id)
        where = f"Слово {word_id}"
        module_id = _string(word, "unit_id", where)
        if module_id not in cards_by_unit:
            raise ValueError(f"{where}: неизвестный модуль {module_id}")
        en = _string(word, "en", where)
        answers = word.get("answers")
        if not isinstance(answers, list) or not any(
            isinstance(answer, str) and normalize(answer) == normalize(en)
            for answer in answers
        ):
            raise ValueError(f"{where}: answers должен включать слово {en}")
        part_of_speech = (_string(word, "part_of_speech", where)
                          if grade == 6 or "part_of_speech" in word else "")
        cards_by_unit[module_id].append({
            "en": en,
            "ru": _string(word, "prompt_ru", where),
            "translation": _string(word, "ru", where),
            "example": _string(word, "example_en", where),
            "example_ru": _string(word, "example_ru", where),
            "alternatives": answers,
            "ipa": word.get("ipa", ""),
            "part_of_speech": part_of_speech,
        })
    return _parse_book({
        "authors": meta.get("authors", []),
        "title": _string(meta, "title", "textbook.json"),
        "source": _string(meta, "source_note", "textbook.json"),
        "modules": [
            {"id": unit["id"], "title": unit.get("title"),
             "cards": cards_by_unit[unit["id"]]}
            for unit in units
        ],
    }, grade=grade)


def load_catalog(directory):
    """Discover complete grade datasets; the original sixth-grade files stay at the root."""
    directory = Path(directory)
    original = load_dataset(directory, expected_grade=6)
    books = {original.grade: original}
    grades = directory / "grades"
    if grades.is_dir():
        for path in sorted(grades.iterdir()):
            if path.is_dir() and path.name.isascii() and path.name.isdecimal():
                grade = int(path.name)
                if grade in books:
                    raise ValueError(f"Данные для {grade} класса указаны дважды")
                books[grade] = load_dataset(path, expected_grade=grade)
    return dict(sorted(books.items()))


def dataset_for_grade(directory, grade):
    directory = Path(directory)
    return directory if grade == 6 else directory / "grades" / str(grade)


@dataclass(frozen=True)
class Result:
    card: Card
    answer: str
    correct: bool


class Quiz:
    """One attempt at a fixed group of words; a retry is a separate attempt."""
    def __init__(self, cards, rng=None):
        self._rng = random.Random() if rng is None else rng
        self._cards = list(cards)
        if not self._cards:
            raise ValueError("Для диктанта нужна хотя бы одна карточка")
        self._rng.shuffle(self._cards)
        self._results = []
        self.ended_early = False

    @property
    def current(self):
        index = len(self._results)
        return self._cards[index] if not self.ended_early and index < len(self._cards) else None

    @property
    def results(self):
        return tuple(self._results)

    @property
    def total(self):
        return len(self._cards)

    @property
    def correct_count(self):
        return sum(result.correct for result in self._results)

    @property
    def processed(self):
        return len(self._results)

    def finish_early(self):
        """Close a started attempt without counting unseen questions."""
        if not self._results or self.current is None:
            raise ValueError("Нет незавершённой попытки с ответами")
        self.ended_early = True

    def submit(self, answer):
        card = self.current
        if card is None:
            raise ValueError("Диктант уже завершён")
        result = Result(card, answer.strip(), card.accepts(answer))
        self._results.append(result)
        return result

    def retry(self):
        if self.current is not None:
            raise ValueError("Сначала закончи диктант")
        missed = [result.card for result in self._results if not result.correct]
        return Quiz(missed, self._rng) if missed else None
