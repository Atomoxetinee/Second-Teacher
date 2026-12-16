"""Structural checks and a UTF-8 review CSV, independent of trainer/UI."""
import argparse
import csv
from collections import Counter
import json
from pathlib import Path
import re

from trainer_core import normalize as key

FIELDS = ('id', 'unit_id', 'en', 'ru', 'prompt_ru', 'answers', 'example_en',
          'example_ru', 'part_of_speech', 'ipa', 'cefr', 'a1_source')


def require(valid, where, message):
    if not valid:
        raise ValueError(f'{where}: {message}')


def read_json(path):
    def no_duplicate_keys(pairs):
        clean = {}
        for field, value in pairs:
            require(field not in clean, path.name, f'повтор ключа {field}')
            clean[field] = value
        return clean
    return json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=no_duplicate_keys)


def is_text(value):
    return isinstance(value, str) and bool(value.strip()) and '\x00' not in value


def validate(directory):
    book, units, cards = (read_json(directory / name) for name in
                          ('textbook.json', 'units.json', 'vocabulary.json'))
    require(isinstance(book, dict), 'textbook.json', 'ожидается объект')
    for field in ('id', 'title', 'source_note'):
        require(is_text(book.get(field)), 'textbook.json', f'поле {field} должно быть текстом')
    grade = book.get('grade')
    require(type(grade) is int and grade > 0 and book.get('language') == 'en-GB',
            'textbook.json', 'ожидается положительный номер класса и язык en-GB')
    authors = book.get('authors')
    require(isinstance(authors, list) and all(map(is_text, authors)), 'textbook.json', 'authors: список имён')
    require(isinstance(units, list) and units, 'units.json', 'ожидается непустой массив')
    if grade == 6:
        require(book.get('cefr') == 'A1', 'textbook.json', 'ожидается уровень A1')
        require(len(units) == 10, 'units.json', 'ожидаются десять модулей')
    require(isinstance(cards, list) and cards, 'vocabulary.json', 'ожидается непустой массив')
    unit_ids = set()
    for number, unit in enumerate(units, 1):
        where = f'Модуль {number}'
        require(isinstance(unit, dict), where, 'ожидается объект')
        unit_id = unit.get('id')
        require(unit_id == f'u{number:02d}' and type(unit.get('number')) is int and unit['number'] == number,
                where, 'номер и ID должны соответствовать порядку')
        require(is_text(unit.get('title_en')) and unit.get('title') == f"Module {number} — {unit.get('title_en')}", where, 'нет исходного названия модуля')
        topics = unit.get('topics')
        require(isinstance(topics, list) and topics and all(map(is_text, topics)), where, 'нет тематических подпунктов')
        unit_ids.add(unit_id)
    card_ids, prompts, headwords = set(), set(), set()
    counts = Counter()
    for index, card in enumerate(cards, 1):
        where = f'Карточка {index}'
        require(isinstance(card, dict), where, 'ожидается объект')
        required = tuple(f for f in FIELDS
                         if f not in ('answers', 'ipa', 'cefr', 'a1_source', 'part_of_speech'))
        if grade == 6 or 'part_of_speech' in card:
            required += ('part_of_speech',)
        for field in required:
            require(is_text(card.get(field)), where, f'поле {field} обязательно')
        card_id, unit_id = card['id'], card['unit_id']
        if grade == 6:
            require(card.get('cefr') == 'A1' and card.get('a1_source') == 'Oxford 3000',
                    card_id, 'нет проверенной маркировки A1')
        where = card_id
        require(unit_id in unit_ids, where, f'нет модуля {unit_id}')
        if grade == 6:
            require(re.fullmatch(unit_id + r'-[0-9]{2}', card_id) is not None, where, 'неверный ID')
        require(card_id not in card_ids, where, 'повтор ID')
        card_ids.add(card_id)
        answers = card.get('answers')
        require(isinstance(answers, list) and answers and all(map(is_text, answers)), where, 'answers: непустой список ответов')
        require(card['en'] in answers, where, 'в ответах нет основной формы')
        require(len(set(map(key, answers))) == len(answers), where, 'повтор нормализованного ответа')
        require('ipa' not in card or is_text(card['ipa']), where, 'IPA должно быть строкой или отсутствовать')
        scope = '' if grade == 6 else unit_id
        prompt_key = (scope, key(card['prompt_ru']))
        word_key = (scope, key(card['en']))
        require(prompt_key not in prompts, where, 'неоднозначная повторная подсказка')
        require(word_key not in headwords, where, 'повтор заголовка; омонимы лучше объяснять в одной карточке')
        prompts.add(prompt_key)
        headwords.add(word_key)
        counts[unit_id] += 1
    require(counts.keys() == unit_ids, 'vocabulary.json', 'есть модуль без карточек')
    return cards, counts


def write_csv(path, cards):
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        for card in cards:
            row = {field: card.get(field, '') for field in FIELDS}
            row['answers'] = ' | '.join(row['answers'])
            writer.writerow(row)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dir', type=Path, default=Path(__file__).parent / 'data')
    parser.add_argument('--csv', type=Path)
    args = parser.parse_args()
    try:
        cards, counts = validate(args.dir)
        if args.csv:
            write_csv(args.csv, cards)
    except (OSError, ValueError) as error:
        parser.exit(2, f'{error}\n')
    print(f'{len(cards)} карточек; ' + ', '.join(f'{u}: {counts[u]}' for u in sorted(counts)))


if __name__ == '__main__':
    main()
