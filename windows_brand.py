"""Shared app identity on Windows. The training code has no OS dependencies."""
from pathlib import Path
import sys

APP_ID = "VtoroyUchitel.VocabularyTrainer"
ICON = Path(__file__).parent / "assets" / "ui" / "app_icon.ico"


def set_windows_identity():
    """Give the taskbar its own application group, not Python's."""
    if sys.platform == "win32":
        from ctypes import WinDLL, c_long, c_wchar_p

        setter = WinDLL("shell32").SetCurrentProcessExplicitAppUserModelID
        setter.argtypes = (c_wchar_p,)
        setter.restype = c_long
        setter(APP_ID)
