"""Qt controls for the bank of local recordings. WinMM is shared with the music."""
from PySide6.QtCore import QObject, Signal


class RecordedSpeech(QObject):
    status_changed = Signal(str)
    speaking_changed = Signal(bool)  # Ducking is controlled by PCM in MixerCore.
    local_error = Signal(str)

    def __init__(self, mixer, parent=None):
        super().__init__(parent)
        self.mixer = mixer
        self.state = "idle"
        self.volume = 85
        self.local_error.connect(self._error)
        self.mixer.voice_error_handler = self.local_error.emit

    def _status(self, status):
        if self.state != status:
            self.state = status
            self.status_changed.emit(status)

    def _error(self, status):
        if self.state != "closed":
            self._status(status)

    def prepare(self):
        if self.state == "idle":
            if not self.mixer.output:
                self._status("unavailable")
            elif not self.mixer.voice_bank.available():
                self._status("no_voice")
            else:
                self._status("ready")

    def say(self, text):
        if not text.strip() or self.volume == 0:
            return
        self.prepare()
        if self.state not in {"ready", "no_clip"}:
            return
        if not self.mixer.voice_bank.has(text):
            self.stop()
            self._status("no_clip")
            return
        self._status("ready")
        self.mixer.play_voice(text)

    def stop(self):
        self.mixer.stop_voice()
        if self.state == "no_clip":
            self._status("ready")

    def set_volume(self, value):
        self.volume = max(0,min(100,int(value)))
        self.mixer.set_volume("voice",self.volume/100)
        if not self.volume:
            self.stop()

    def close(self):
        self.stop()
        self.mixer.voice_error_handler = None
        self._status("closed")
