"""Терминальный режим занятий и загрузка реплик Хомика."""
import argparse
import json
from pathlib import Path
import random
import sys

from trainer_core import Quiz, dataset_for_grade, load_book, load_dataset
from lesson_feedback import answer_feedback, result_feedback


def load_voice(path):
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    events = data.get("events") if isinstance(data, dict) else None
    if not isinstance(events, dict) or any(
        not isinstance(lines, list) or not lines
        or any(not isinstance(line, str) or not line.strip() for line in lines)
        for lines in events.values()
    ):
        raise ValueError("Некорректный файл реплик Хомика")
    return events


def lesson(module, rng, say):
    say("study_start", module=module.title)
    print(f"\nИзучение: {module.title}")
    for card in module.cards:
        print(f"{card.en} — {card.translation or card.ru}. Пример: {card.example}")
        if card.example_ru:
            print(f"  {card.example_ru}")
    say("study_end", module=module.title)
    input("\nНажми Enter, чтобы начать диктант. ")
    quiz = Quiz(module.cards, rng)
    say("dictation_start", module=module.title, remaining=quiz.total)
    is_retry = False
    while quiz is not None:
        print("\nНапиши перевод по-английски (Enter без текста — пропуск).")
        while quiz.current is not None:
            number = len(quiz.results) + 1
            attempt = quiz.submit(input(f"{number}/{quiz.total}. {quiz.current.ru}: "))
            say(answer_feedback(attempt))
        print(f"\nРезультат попытки: {quiz.correct_count}/{quiz.total}")
        for result in quiz.results:
            if not result.correct:
                answer = result.answer or "пропуск"
                print(f"{result.card.ru}: {answer} → {result.card.en}")
        event = result_feedback(quiz.correct_count, quiz.total, is_retry)
        say(event, correct=quiz.correct_count, remaining=quiz.total - quiz.correct_count)
        quiz = quiz.retry()
        if quiz is not None and input("Повторить только ошибки? [д/н] ").strip().lower() not in ("д", "да"):
            return
        if quiz is not None:
            is_retry = True
            say("corrections_start", remaining=quiz.total)


def main():
    parser = argparse.ArgumentParser(description="Словарный диктант «Второй учитель»")
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--data", type=Path, help="Один файл в демонстрационном формате")
    options.add_argument("--dataset", type=Path, help="Папка с тремя JSON-файлами учебника")
    options.add_argument("--grade", type=int, help="Класс из встроенного каталога (по умолчанию 6)")
    parser.add_argument("--seed", type=int, help="Фиксированный порядок для ручной проверки")
    args = parser.parse_args()
    try:
        if args.data:
            book = load_book(args.data)
        elif args.dataset:
            book = load_dataset(args.dataset)
        else:
            grade = args.grade if args.grade is not None else 6
            book = load_dataset(dataset_for_grade(Path(__file__).parent / "data", grade),
                                expected_grade=grade)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    print(f"Второй учитель\n{book.title}")
    if book.authors:
        print(", ".join(book.authors))
    rng = random.Random(args.seed)
    voice_rng = random.Random(args.seed)
    try:
        voice = load_voice(Path(__file__).parent / "data" / "chomik_phrases.json")
    except (ValueError, OSError) as error:
        print(f"Реплики отключены: {error}", file=sys.stderr)
        voice = {}

    def say(event, **details):
        if event in voice:
            try:
                print("Хомик:", voice_rng.choice(voice[event]).format(**details))
            except (KeyError, ValueError):
                return

    try:
        say("greeting")
        while True:
            say("module_select")
            print("\nРазделы:")
            for number, module in enumerate(book.modules, 1):
                print(f"{number}. {module.title}")
            choice = input("Номер раздела (Enter — выход): ").strip()
            if not choice:
                say("session_end")
                return 0
            if choice in {str(n) for n in range(1, len(book.modules) + 1)}:
                lesson(book.modules[int(choice) - 1], rng, say)
            else:
                print("Такого номера нет. Выбери раздел из списка.")
    except (EOFError, KeyboardInterrupt):
        print("\nЗанятие завершено.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
