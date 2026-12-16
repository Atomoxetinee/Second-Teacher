"""Проверка локальных голосовых записей для добавленных классов."""

import json
from pathlib import Path
import unittest
from zipfile import ZipFile

from voice_bank import BANK, VoiceBank, key

DATA = Path(__file__).parent / "data"


class ExpandedVoiceTests(unittest.TestCase):
    def test_all_offline_clips_decode_and_match_vocabulary(self):
        datasets = [DATA / "vocabulary.json"]
        datasets.extend(sorted((DATA / "grades").glob("*/vocabulary.json")))
        self.assertEqual(len(datasets), 8)
        expected = {
            row[field].strip()
            for dataset in datasets
            for row in json.loads(dataset.read_text(encoding="utf-8"))
            for field in ("en", "example_en")
        }
        seen = set()
        for pack in (BANK, *sorted(BANK.parent.glob("english-*.zip"))):
            self.assertLessEqual(pack.stat().st_size, 25 * 1024**2)
            with ZipFile(pack) as archive:
                self.assertIsNone(archive.testzip())
                names = archive.namelist()
                self.assertEqual(len(names), len(set(names)))
                self.assertFalse(seen.intersection(names))
                seen.update(names)
        self.assertEqual(seen, {key(phrase) + ".wav" for phrase in expected})
        bank = VoiceBank()
        for phrase in expected:
            with self.subTest(phrase=phrase):
                self.assertTrue(bank.has(phrase))
                signal = bank.samples(phrase)
                self.assertGreater(len(signal), 4410)
                self.assertGreater(max(signal) - min(signal), 2500)
