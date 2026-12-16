"""Small prerecorded vocabulary bank: compressed PCM, no speech engine at runtime."""
from array import array
from hashlib import sha256
import io
from pathlib import Path
import sys
import unicodedata
import wave
from zipfile import BadZipFile, ZipFile


BANK = Path(__file__).parent / "assets" / "voice" / "english.zip"
SOURCE_RATE = 22050
MAX_WAV_BYTES = 700000


def key(text):
    return sha256(unicodedata.normalize("NFC", text.strip()).encode("utf-8")).hexdigest()[:24]


class VoiceBank:
    def __init__(self, path=BANK):
        self.path = Path(path)
        self._locations = None

    def available(self):
        if self._locations is None:
            self._locations = {}
            banks = [self.path]
            if self.path == BANK:
                banks += sorted(self.path.parent.glob("english-*.zip"))
            for bank in banks:
                try:
                    with ZipFile(bank) as archive:
                        for name in archive.namelist():
                            self._locations.setdefault(name, bank)
                except (OSError, BadZipFile):
                    continue
        return bool(self._locations)

    def has(self, text):
        return self.available() and key(text) + ".wav" in self._locations

    def samples(self, text):
        name = key(text) + ".wav"
        self.available()
        with ZipFile(self._locations[name]) as archive:
            entry = archive.getinfo(name)
            if not 44 < entry.file_size <= MAX_WAV_BYTES:
                raise ValueError("Invalid voice clip size")
            data = archive.read(entry)
        with wave.open(io.BytesIO(data),"rb") as source:
            if (source.getframerate(), source.getnchannels(), source.getsampwidth(),source.getcomptype()) != (
                    SOURCE_RATE, 1, 2, "NONE"):
                raise ValueError("Invalid voice clip format")
            original = array("h")
            original.frombytes(source.readframes(source.getnframes()))
        if sys.byteorder == "big":
            original.byteswap()
        if not original:
            raise ValueError("Empty voice clip")
        # WinMM runs at 44.1 kHz. Keep the 22.05 kHz source on disk and
        # interpolate only this requested clip in the audio worker.
        high = array("h", [0]) * (2*len(original))
        high[::2] = original
        middle = array("h", ((a+b)//2 for a,b in zip(original,original[1:])))
        middle.append(original[-1])
        high[1::2] = middle
        return high
