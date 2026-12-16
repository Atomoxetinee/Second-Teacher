"""Local audio: a pure PCM mixer and a WinMM playback worker, no extra packages."""
from array import array
from collections import deque
from math import exp, isfinite
from pathlib import Path
from random import Random
import sys
from threading import Event, Lock, Thread
import wave
from zipfile import BadZipFile

from voice_bank import VoiceBank


ASSETS = Path(__file__).parent / "assets" / "sound"
RATE = 44100
FRAMES = 882       # 20 ms per device buffer; 3 buffers keep the driver fed.
DEFAULTS = {"music": .24, "effects": .45, "voice": .85}
EFFECTS = {"button", "card", "type", "correct", "wrong", "typo", "skip", "finish", "finale"}
TYPING = tuple(f"type{i}" for i in range(4))


def pcm(path):
    with wave.open(str(path), "rb") as source:
        if (source.getnchannels(), source.getsampwidth(), source.getframerate(),
                source.getcomptype()) != (1, 2, RATE, "NONE"):
            raise ValueError(f"Unexpected audio format: {path.name}")
        samples = array("h")
        samples.frombytes(source.readframes(source.getnframes()))
    if sys.byteorder == "big":
        samples.byteswap()
    if not samples:
        raise ValueError(f"Empty audio file: {path.name}")
    return samples


class MixerCore:
    """Independent sample clock; called only by the playback thread."""
    def __init__(self, track, effects):
        self.track, self.effects = track, effects
        self.position = self.frame = 0
        self.music_gain = 0.0
        self.effects_gain = DEFAULTS["effects"]
        self.duck_steps = {"attack": exp(-1/(RATE*.055)), "release": exp(-1/(RATE*.320))}
        self.active = {}
        self.tails = []
        self.end_finale = self.next_type = 0
        self.rng = Random()
        self.last_type = None
        self.voice = None

    def stop_channel(self, channel):
        previous = self.active.pop(channel, None)
        if previous:
            self.tails.append([previous[0], previous[1], 200])
            self.tails = self.tails[-2:]

    def play(self, event, hold=4.8):
        if event == "type":
            if self.frame < self.next_type:
                return
            self.next_type = self.frame + round(RATE*.048)
            event = self.rng.choice(tuple(name for name in TYPING if name != self.last_type))
            self.last_type = event
        if event not in self.effects:
            return
        if event == "finale":
            self.end_finale = self.frame + max(len(self.effects[event]), round(RATE*hold))
            channel = "finale"
            self.stop_channel("ui")
            self.stop_channel("response")
        elif event in {"button", "card", *TYPING}:
            channel = "ui"
        else:
            channel = "response"
            self.stop_channel("ui")
        if channel == "ui" and ("response" in self.active or "finale" in self.active):
            return
        self.stop_channel(channel)
        self.active[channel] = (self.effects[event], 0)

    def cancel_finale(self):
        self.end_finale = self.frame
        self.stop_channel("finale")

    def start_voice(self, samples):
        self.voice = (samples, 0) if samples else None

    def render(self, frames, music, effects, speaking, voice_volume=0.0):
        """Generate one bounded device buffer. Sound control never runs on Qt."""
        finale = self.frame < self.end_finale
        voice_clip = self.voice
        speaking = speaking or (voice_clip is not None and voice_volume > 0)
        target_music = music * (.15 if finale else 1.) * (.21 if speaking else 1.)
        music_decay = self.duck_steps["attack" if target_music < self.music_gain else "release"]
        effect_decay = self.duck_steps["attack"]
        out = array("h")
        position, length = self.position, len(self.track)
        channels = tuple(self.active.items())
        tails = self.tails
        for i in range(frames):
            self.music_gain = target_music + (self.music_gain-target_music)*music_decay
            self.effects_gain = effects + (self.effects_gain-effects)*effect_decay
            value = self.track[position]*self.music_gain
            position += 1
            if position == length:
                position = 0
            combined = 0.
            for key, (samples, offset) in channels:
                n = offset+i
                if n < len(samples):
                    combined += samples[n] * (.33 if speaking and key != "finale" else 1.)
            for tail in tails:
                samples, offset, remaining = tail
                n = offset+i
                if n < len(samples) and remaining > i:
                    combined += samples[n]*(remaining-i)/200
            value += self.effects_gain*combined
            if voice_clip is not None:
                samples, offset = voice_clip
                n = offset+i
                if n < len(samples):
                    # Only a click-suppressing edge, with independent voice volume.
                    edge = min(1., n/130, (len(samples)-n-1)/180)
                    value += samples[n] * voice_volume * edge
            out.append(max(-32768, min(32767, round(value))))
        self.position = position
        if voice_clip is not None:
            samples, offset = voice_clip
            self.voice = (samples,offset+frames) if offset+frames < len(samples) else None
        for key, (samples, offset) in channels:
            if offset+frames >= len(samples):
                del self.active[key]
            else:
                self.active[key] = (samples, offset+frames)
        self.tails = [[s, off+frames, rem-frames] for s,off,rem in tails
                      if rem > frames and off+frames < len(s)]
        self.frame += frames
        if sys.byteorder == "big":
            out.byteswap()
        return out.tobytes()


class AudioMixer:
    """Thread-safe controller meant to live once per desktop, not once per screen."""
    def __init__(self, directory=ASSETS, *, output=None, voice_bank=None):
        self.directory = Path(directory)
        self.output = output or (winmm if sys.platform=="win32" else None)
        self.voice_bank = voice_bank if voice_bank is not None else VoiceBank()
        self.voice_error_handler = None
        self.voice_request = None
        self.volumes = DEFAULTS.copy()
        self.lock = Lock()
        self.commands = deque(maxlen=32)
        self.speaking = False
        self.stopped = Event()
        self.worker = None
        self.available = False
        self.error = ""

    @property
    def voice_volume(self):
        with self.lock:
            return self.volumes["voice"]

    def play_voice(self,text):
        if self.output and not self.stopped.is_set():
            with self.lock:
                self.voice_request = text

    def stop_voice(self):
        with self.lock:
            self.voice_request = ""

    def _voice_failure(self, status):
        handler = self.voice_error_handler
        if handler is not None:
            try:
                handler(status)
            except RuntimeError:
                pass  # Qt may already be closing.

    def start(self):
        if not self.output or self.worker is not None or self.stopped.is_set():
            return
        self.worker = Thread(target=self._run, name="second-teacher-audio", daemon=False)
        self.worker.start()

    def set_volume(self, channel, value):
        if channel not in DEFAULTS:
            raise ValueError(channel)
        value = float(value)
        with self.lock:
            self.volumes[channel] = max(0., min(1., value)) if isfinite(value) else DEFAULTS[channel]

    def set_speaking(self, active):
        with self.lock:
            self.speaking = bool(active)

    def play(self, name, hold=4.8):
        if name in EFFECTS and self.output and not self.stopped.is_set():
            with self.lock:
                command = (name, hold)
                if name == "type" and self.commands and self.commands[-1][0] == "type":
                    return
                self.commands.append(command)

    def cancel_finale(self):
        if self.output and not self.stopped.is_set():
            with self.lock:
                self.commands.append(("cancel_finale", 0))

    def close(self):
        self.stopped.set()      # Qt does not wait on a native sound driver.

    def _run(self):
        try:
            track = pcm(self.directory / "music.wav")
            clips = {name: pcm(self.directory / (name+".wav"))
                     for name in (EFFECTS-{"type"}) | set(TYPING)}
            core = MixerCore(track, clips)

            def render():
                with self.lock:
                    commands = tuple(self.commands)
                    self.commands.clear()
                    music, effects = self.volumes["music"], self.volumes["effects"]
                    speaking, voice_volume = self.speaking, self.volumes["voice"]
                    request, self.voice_request = self.voice_request, None
                if request is not None:
                    # Replace, rather than queue, previous speech. No cross-talk.
                    core.start_voice(None)
                    if request and voice_volume > 0:
                        try:
                            core.start_voice(self.voice_bank.samples(request))
                        except (OSError, EOFError, KeyError, ValueError, BadZipFile, wave.Error):
                            self._voice_failure("no_voice")
                for name, hold in commands:
                    if name == "cancel_finale":
                        core.cancel_finale()
                    else:
                        core.play(name, hold)
                return core.render(FRAMES, music, effects, speaking, voice_volume)

            if self.stopped.is_set():
                return
            self.available = True
            self.output(render, self.stopped)
        except (OSError, EOFError, ValueError, wave.Error) as error:
            self.error = str(error)
            self._voice_failure('unavailable')
        finally:
            self.available = False


def winmm(render, stop):
    """Feed a bounded ring of mutable PCM buffers. WinMM is imported only on Windows."""
    import ctypes as c

    class WaveFormat(c.Structure):
        _pack_ = 1
        _fields_ = [("format", c.c_uint16), ("channels", c.c_uint16), ("rate", c.c_uint32),
                    ("bytes_per_second", c.c_uint32), ("block", c.c_uint16),
                    ("bits", c.c_uint16), ("extra", c.c_uint16)]

    class Header(c.Structure):
        _fields_ = [("data", c.c_void_p), ("length", c.c_uint32), ("recorded", c.c_uint32),
                    ("user", c.c_size_t), ("flags", c.c_uint32), ("loops", c.c_uint32),
                    ("next", c.c_void_p), ("reserved", c.c_size_t)]

    dll = c.WinDLL("winmm.dll")
    handle = c.c_void_p()
    open_wave = dll.waveOutOpen
    open_wave.argtypes = [c.POINTER(c.c_void_p), c.c_uint32, c.POINTER(WaveFormat),
                          c.c_size_t, c.c_size_t, c.c_uint32]
    open_wave.restype = c.c_uint32
    prepare = dll.waveOutPrepareHeader
    unprepare = dll.waveOutUnprepareHeader
    write = dll.waveOutWrite
    reset = dll.waveOutReset
    close = dll.waveOutClose
    for func in (prepare, unprepare, write):
        func.argtypes = [c.c_void_p, c.POINTER(Header), c.c_uint32]
        func.restype = c.c_uint32
    for func in (reset, close):
        func.argtypes = [c.c_void_p]
        func.restype = c.c_uint32

    def check(code, name):
        if code:
            raise OSError(f"{name}: WinMM error {code}")

    format_ = WaveFormat(1, 1, RATE, RATE*2, 2, 16, 0)
    check(open_wave(c.byref(handle), 0xFFFFFFFF, c.byref(format_), 0, 0, 0), "waveOutOpen")
    buffers = []
    size = FRAMES*2
    try:
        for _ in range(3):
            block = c.create_string_buffer(size)
            header = Header(data=c.addressof(block), length=size)
            check(prepare(handle, c.byref(header), c.sizeof(header)), "waveOutPrepareHeader")
            buffers.append((block, header))
            if stop.is_set():
                return
            c.memmove(block, render(), size)
            check(write(handle, c.byref(header), c.sizeof(header)), "waveOutWrite")
        index = 0
        while not stop.wait(.005):
            block, header = buffers[index]
            if header.flags & 1:  # WHDR_DONE
                c.memmove(block, render(), size)
                check(write(handle, c.byref(header), c.sizeof(header)), "waveOutWrite")
                index = (index+1) % len(buffers)
    finally:
        reset(handle)
        for _, header in buffers:
            unprepare(handle, c.byref(header), c.sizeof(header))
        close(handle)
