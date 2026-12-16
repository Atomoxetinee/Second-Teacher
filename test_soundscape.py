"""Audio content, mixer transitions, and asynchronous controller without hardware."""
from array import array
from statistics import median
from threading import Event
import time
import unittest

from soundscape import ASSETS, EFFECTS, TYPING, AudioMixer, MixerCore, FRAMES, RATE, pcm


class SoundscapeTests(unittest.TestCase):
    def setUp(self):
        self.clips = {name: array("h", [2000])*24000
                      for name in (EFFECTS-{"type"}) | set(TYPING)}
        self.core = MixerCore(array("h", [2000,2300,2100]), self.clips)

    def test_assets_exist_not_clipped_and_loop_edge(self):
        track = pcm(ASSETS/"music.wav")
        self.assertGreater(len(track)/RATE, 22)
        self.assertLess(len(track)/RATE, 34)
        typical = median(abs(track[i+1]-track[i]) for i in range(0,len(track)-1,997))
        self.assertLess(abs(track[0]-track[-1]), 3*typical)
        for name in (EFFECTS-{"type"}) | set(TYPING):
            sounds = pcm(ASSETS/(name+".wav"))
            self.assertLess(max(abs(n) for n in sounds), 30000)
            self.assertLess(abs(sounds[0]), 8)
            self.assertLess(abs(sounds[-1]), 8)
        self.assertLess(max(abs(n) for n in track), 14000)
        self.assertGreater(len(pcm(ASSETS/"finale.wav"))/RATE, 2.)

    def test_loop_uses_every_sample_and_retains_cursor(self):
        self.core.music_gain = .25
        first = self.core.render(2,.25,0,False)
        second = self.core.render(4,.25,0,False)
        self.assertEqual(list(array("h",first+second)),[500,575,525,500,575,525])
        self.assertEqual(self.core.position,0)

    def test_duck_and_restore_does_not_restart_the_music(self):
        c = self.core
        c.render(RATE, .3, 0, False)
        peak = c.music_gain
        c.render(RATE//4, .3, 0, True)
        self.assertLess(c.music_gain, peak*.3)
        c.render(RATE, .3, 0, False)
        self.assertGreater(c.music_gain, peak*.9)
        self.assertEqual(c.position, c.frame % len(c.track))

    def test_finale_ducks_music_after_short_sound_and_can_cancel(self):
        c = self.core
        c.render(RATE, .3, 0, False)
        c.play("finale", hold=5)
        c.render(RATE, .3, .5, False)
        self.assertNotIn("finale", c.active)
        self.assertLess(c.music_gain, .06)
        c.cancel_finale()
        c.render(RATE, .3, .5, False)
        self.assertGreater(c.music_gain,.27)

    def test_typing_does_not_repeat_and_channels_are_bounded(self):
        c = self.core
        c.play("type")
        original = c.last_type
        c.play("type")
        self.assertEqual(c.last_type, original)
        c.render(RATE//10,.2,.4,False)
        c.play("type")
        self.assertNotEqual(c.last_type, original)
        for _ in range(50):
            for event in ("button","card","type","correct","typo","skip","finish","finale","wrong"):
                c.play(event)
        self.assertLessEqual(len(c.active),3)
        self.assertLessEqual(len(c.tails),2)

    def test_controller_starts_only_once_and_releases_fake_device(self):
        entered, returned = Event(), Event()
        renders = []

        def device(render, stop):
            entered.set()
            while not stop.wait(.025):
                renders.append(render())
            returned.set()

        mixer = AudioMixer(output=device)
        self.addCleanup(mixer.close)
        mixer.start()
        self.assertTrue(entered.wait(2.))
        thread = mixer.worker
        mixer.start()
        self.assertIs(mixer.worker,thread)
        mixer.play("correct")
        mixer.set_speaking(True)
        mixer.set_volume("voice", 1.5)
        self.assertEqual(mixer.voice_volume,1.)
        time.sleep(.09)
        mixer.close()
        self.assertTrue(returned.wait(1.))
        thread.join(.5)
        self.assertFalse(thread.is_alive())
        self.assertTrue(renders and all(len(buf)==FRAMES*2 for buf in renders))

    def test_device_failure_falls_back_to_silent_mode(self):
        def device(_render, _stop):
            raise OSError("no endpoint")
        mixer = AudioMixer(output=device)
        mixer.start()
        mixer.worker.join(2.)
        self.assertFalse(mixer.available)
        self.assertEqual(mixer.error,"no endpoint")
        mixer.close()


if __name__ == "__main__":
    unittest.main()
