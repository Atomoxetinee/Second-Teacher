"""Checks that the recorded bank produces real speech PCM on the music output lane."""
from array import array
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from soundscape import FRAMES, RATE, MixerCore
from voice_bank import BANK, VoiceBank

ROOT = Path(__file__).parent


class RecordedVoiceTests(unittest.TestCase):
    def test_exact_vocabulary_has_decodable_speech_for_both_modes(self):
        rows = json.loads((ROOT/"data"/"vocabulary.json").read_text(encoding="utf-8"))
        bank = VoiceBank()
        self.assertEqual(len(rows),169)
        phrases = {row[field].strip() for row in rows for field in ("en","example_en")}
        self.assertEqual(len(phrases),338)
        with ZipFile(BANK) as container:
            self.assertIsNone(container.testzip())
            self.assertEqual(len(container.namelist()),len(phrases))
        for phrase in sorted(phrases):
            with self.subTest(phrase=phrase):
                self.assertTrue(bank.has(phrase))
                signal = bank.samples(phrase)
                self.assertGreater(len(signal),RATE*.16)
                self.assertLess(len(signal),RATE*8)
                self.assertGreater(max(signal)-min(signal),2500)

    def test_click_sound_route_duck_recovery_and_muted_effects(self):
        bg = array("h",[1600])*RATE
        core = MixerCore(bg,{})
        raw = VoiceBank().samples("We take the bus to school.")
        for _ in range(75):
            core.render(FRAMES,.45,0,False,.85)
        normal = core.music_gain
        core.start_voice(raw)
        output = [core.render(FRAMES,.45,0,False,.85) for _ in range(24)]
        self.assertLess(core.music_gain,normal*.3)
        pcm = array("h",b"".join(output))
        # Effects are disabled. Non-silent samples here must come from voice.
        self.assertGreater(max(pcm)-min(pcm),3500)
        while core.voice:
            core.render(FRAMES,.45,0,False,.85)
        for _ in range(60):
            core.render(FRAMES,.45,0,False,.85)
        self.assertAlmostEqual(core.music_gain,normal,delta=.015)

    def test_replacing_or_stopping_word_does_not_queue_old_audio(self):
        core=MixerCore(array("h",[0])*RATE,{})
        bank=VoiceBank()
        core.start_voice(bank.samples("bus"))
        core.render(FRAMES,.25,0,False,.85)
        new=bank.samples("train")
        core.start_voice(new)
        self.assertIs(core.voice[0],new)
        self.assertEqual(core.voice[1],0)
        core.start_voice(None)
        signal=core.render(FRAMES,.25,0,False,.85)
        self.assertEqual(signal,b"\x00"*(2*FRAMES))

    def test_missing_package_is_a_silent_capability_failure(self):
        with TemporaryDirectory() as root:
            bank=VoiceBank(Path(root)/"missing.zip")
            self.assertFalse(bank.available())
            self.assertFalse(bank.has("bus"))
