"""Small Tk-only sprite player. No behavior/code imported from upstream."""
import json
from math import pi, sin
from pathlib import Path
import random
try:
    import tkinter as tk
    SpriteIOError = tk.TclError
except ImportError:
    tk = None

    class SpriteIOError(Exception):
        """A missing or invalid sprite sheet in a non-Tk shell."""

from time import monotonic

ASSETS = Path(__file__).parent / "assets" / "chomik"
SHEETS = {
    "neutral": ("animmainidle.png", 5, 20),
    "wave": ("animidle1.png", 9, 80),
    "turn": ("animidle2.png", 8, 60),
    "react": ("animidle3.png", 8, 60),
    "typing": ("animtyping.png", 8, 60),
}
# Original motions remain usable if a new sheet is missing; a quiet
# fallback is preferable to showing a misleading substitute expression.
STATES = {
    "idle": ("neutral", True),
    "greeting": ("wave", False),
    "talking": ("turn", False),
    "thinking": ("neutral", True),
    "happy": ("react", False),
    "celebration": ("react", False),
    "confused": ("neutral", True),
    "sad": ("neutral", True),
    "crying": ("neutral", True),
    "goodbye": ("turn", False),
}
STATES.update({
    "read_enter": ("turn", False),
    "read_loop": ("neutral", True),
    "read_exit": ("turn", False),
    "calm_turn": ("turn", False),
    "sleep_enter": ("neutral", False),
    "sleep_loop": ("neutral", True),
    "wake": ("neutral", False),
    "wrong": STATES["sad"],
    "skipped": STATES["thinking"],
})
MODES = {"home", "module", "study", "quiz", "results", "end"}
SLEEP_AFTER = 50
NEW_ASSETS = ASSETS.parent / "chomik_emotions"
FRAME_SIZE, GAP, FRAME_TIME = 256, 2, 40


def frame_rect(index, columns):
    step = FRAME_SIZE + GAP
    x, y = index % columns * step, index // columns * step
    return x, y, x + FRAME_SIZE, y + FRAME_SIZE


class PhraseBook:
    def __init__(self, events, rng=None):
        self.events = events
        self.last = {}
        self.rng = rng if rng is not None else random.Random()

    def choose(self, event, **values):
        valid = []
        for template in self.events.get(event, []):
            try:
                line = template.format(**values)
            except (KeyError, ValueError, IndexError):
                continue
            if line not in valid:
                valid.append(line)
        if not valid:
            return ""
        options = [line for line in valid if line != self.last.get(event)] or valid
        line = self.rng.choice(options)
        self.last[event] = line
        return line


def read_emotion_manifest(directory):
    """Return local compact sheets, ignoring malformed entries safely."""
    directory = Path(directory)
    try:
        raw = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, dict):
        return {}
    out = {}
    for state, item in raw.items():
        if state not in STATES or not isinstance(item, dict):
            continue
        name = item.get("file")
        if (not isinstance(name, str) or Path(name).name != name or
                "/" in name or "\\" in name or not name.lower().endswith(".png")):
            continue
        cols, count, ms = (item.get(k) for k in ("columns", "count", "frame_ms"))
        repeat = item.get("repeat")
        if (type(cols) is int and 1 <= cols <= 16 and
                type(count) is int and cols <= count <= 96 and
                type(ms) is int and 40 <= ms <= 1500 and isinstance(repeat, bool)):
            out[state] = (directory / name, cols, count, ms, repeat, False)
    return out


class SpritePlayer:
    def __init__(self, label, directory=ASSETS, emotion_directory=NEW_ASSETS, rng=None, clock=monotonic, scale=1):
        self.label = label
        self.directory = Path(directory)
        self.emotions = read_emotion_manifest(emotion_directory)
        self.job = None
        self.state = None
        self.repeat = None
        self.generation = 0
        self.sheets = {}
        self.mode = None
        self.last_background = None
        self.activity_at = clock()
        self.rng = rng if rng is not None else random.Random()
        self.clock = clock
        self.scale = scale
        self.frame = tk.PhotoImage(master=label, width=144*scale, height=128*scale)

    def stop(self):
        self.mode = None
        self._cancel()

    def _cancel(self):
        self.generation += 1
        if self.job is not None:
            self.label.after_cancel(self.job)
            self.job = None
        self.state = None
        self.repeat = None

    def set_mode(self, mode):
        """Start the screen's ambient motions without restarting on refresh."""
        if mode not in MODES:
            raise ValueError(f"Unknown Chomik mode: {mode}")
        if mode == self.mode:
            return
        sleeping = self.state in {"sleep_enter", "sleep_loop"}
        self.mode = mode
        self.activity_at = self.clock()
        self.last_background = None
        if sleeping and "wake" in self.emotions:
            self.play("wake", repeat=False, restart=True, on_finish=self._calm)
        else:
            self._calm()

    def touch(self):
        """Record interaction without restarting the current background."""
        self.activity_at = self.clock()
        if self.state in {"sleep_enter", "sleep_loop"} and "wake" in self.emotions:
            self.play("wake", repeat=False, restart=True, on_finish=self._calm)

    def gesture(self, state, duration_ms=None, on_finish=None, *, return_to_idle=True):
        """Play whole clips on one timer, then either settle or continue a sequence."""
        self.touch()
        sequence = (state,) if isinstance(state, str) else tuple(state)
        if not sequence:
            raise ValueError("Animation sequence must not be empty")
        weights = [self._natural_duration(clip) for clip in sequence]
        if duration_ms is None:
            budgets = [None] * len(sequence)
        else:
            total = sum(weights)
            starts = [0]
            for i in range(len(sequence)):
                starts.append(round(duration_ms * sum(weights[:i + 1]) / total))
            budgets = [end - start for start, end in zip(starts, starts[1:])]

        def play_next(index):
            if index == len(sequence):
                if return_to_idle:
                    self._calm()
                if on_finish is not None:
                    on_finish()
                return
            self.play(sequence[index], repeat=False, restart=True,
                      on_finish=lambda: play_next(index + 1),
                      duration_ms=budgets[index], complete_cycle=True)

        play_next(0)

    def _natural_duration(self, state):
        if state in self.emotions:
            _, _, count, ms, _, _ = self.emotions[state]
            return count * ms
        return SHEETS[STATES[state][0]][2] * FRAME_TIME

    def _calm(self):
        if self.mode is None:
            return
        self.play("idle", repeat=True, restart=True, on_finish=self._background,
                  duration_ms=self.rng.randint(4300, 7700))

    def _background(self):
        if self.mode is None:
            return
        if (not getattr(self, "external_sleep", False) and self.mode == "study"
                and self.clock() - self.activity_at >= SLEEP_AFTER
                and all(s in self.emotions for s in ("sleep_enter", "sleep_loop"))):
            self.play("sleep_enter", repeat=False, restart=True,
                      on_finish=lambda: self.play("sleep_loop", repeat=True, restart=True))
            return
        pool = ["calm_turn", "thinking"]
        if self.mode == "study" and all(s in self.emotions for s in ("read_enter", "read_loop", "read_exit")):
            pool.append("read_enter")
        choices = [s for s in pool if s in self.emotions and s != self.last_background]
        if not choices:
            self._calm()
            return
        self.last_background = self.rng.choice(choices)
        if self.last_background == "read_enter":
            self.play("read_enter", repeat=False, restart=True, on_finish=self._reading)
        else:
            self.play(self.last_background, repeat=False, restart=True, on_finish=self._calm)

    def _reading(self):
        self.play("read_loop", repeat=False, restart=True,
                  on_finish=lambda: self.play("read_exit", repeat=False, restart=True,
                                              on_finish=self._calm))

    @staticmethod
    def coordinates(index, columns, original, width=128):
        if original:
            x, y, x1, y1 = frame_rect(index, columns)
            return x + 128, y + 128, x1, y1
        x, y = width * (index % columns), 128 * (index // columns)
        return x, y, x + width, y + 128

    def _sheet(self, path, cols, count, original):
        if path not in self.sheets:
            image = tk.PhotoImage(master=self.label, file=str(path))
            _, _, end_x, _ = self.coordinates(min(cols, count) - 1, cols, original)
            _, _, _, end_y = self.coordinates(count - 1, cols, original)
            if image.width() < end_x or image.height() < end_y:
                raise SpriteIOError("Некорректная геометрия листа анимации")
            self.sheets[path] = image
        return self.sheets[path]

    def play(self, state, repeat=None, restart=False, on_finish=None, duration_ms=None,
             complete_cycle=False, ping_pong=False):
        if duration_ms is not None and duration_ms <= 0:
            raise ValueError("Animation duration must be positive")
        if not restart and (state, repeat) == (self.state, self.repeat):
            return
        self._cancel()
        self.state, self.repeat = state, repeat
        generation = self.generation
        sheet_id, default_loop = STATES[state]
        name, cols, count = SHEETS[sheet_id]
        original_spec = (self.directory / name, cols, count, FRAME_TIME, default_loop, True)
        specs = (self.emotions[state], original_spec) if state in self.emotions else (original_spec,)
        sheet = None
        for path, cols, count, ms, loop, original in specs:
            try:
                sheet = self._sheet(path, cols, count, original)
                break
            except SpriteIOError:
                continue
        if sheet is None:
            self.label.config(image="", text="Хомик")
            if on_finish is not None:
                def finish_missing():
                    if generation == self.generation:
                        self.job = None
                        on_finish()
                self.job = self.label.after(duration_ms or 1000, finish_missing)
            return
        if repeat is not None:
            loop = repeat
        # Selected result clips turn back through adjacent frames rather
        # than jumping directly from their last pose to the first.
        length = (2 * count - 2) if ping_pong and count > 1 else count

        def finish():
            if generation != self.generation:
                return
            self.job = None
            if on_finish is not None:
                on_finish()

        def tick(index, elapsed=0):
            if generation != self.generation:
                return
            self.job = None
            self.frame.blank()
            frame = index if index < count else length - index
            width = 144 if not original and sheet.width() == cols * 144 else 128
            # A brief down–up dip reads as a silent sigh on a skipped word.
            # Wrong answers keep the original paw-to-face motion in place.
            dip = round(6 * self.scale * sin(pi * frame / max(1, count - 1))**2) if state == "skipped" else 0
            self.frame.tk.call(self.frame, "copy", sheet, "-from",
                               *self.coordinates(frame, cols, original, width),
                               "-to", (144 - width)*self.scale, dip,
                               "-zoom", self.scale, self.scale)
            self.label.config(image=self.frame, text="")
            if complete_cycle and duration_ms is not None:
                # Allocate the requested time over every frame, including the last.
                wait = max(1, round(duration_ms * (index + 1) / length) - elapsed)
            else:
                wait = ms if duration_ms is None else min(ms, duration_ms - elapsed)
            if duration_ms is not None and elapsed + wait >= duration_ms:
                if on_finish is not None:
                    self.job = self.label.after(wait, finish)
            elif index + 1 < length:
                self.job = self.label.after(wait, tick, index + 1, elapsed + wait)
            elif loop:
                self.job = self.label.after(wait, tick, 0, elapsed + wait)
            elif on_finish is not None:
                self.job = self.label.after(wait, finish)

        tick(0)
