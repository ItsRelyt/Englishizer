"""Win32 clipboard text access with save-and-restore.

The clipboard scan fallback has to copy the field, read it, and put the user's
clipboard back exactly as it was (text only: if it held an image or files, it
is cleared instead, because those formats cannot be round-tripped here).
"""

from __future__ import annotations

import ctypes
import time
from ctypes import wintypes

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
_OPEN_RETRIES = 12
_OPEN_DELAY = 0.025

if hasattr(ctypes, "WinDLL"):
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    _user32.OpenClipboard.argtypes = [wintypes.HWND]
    _user32.OpenClipboard.restype = wintypes.BOOL
    _user32.CloseClipboard.restype = wintypes.BOOL
    _user32.EmptyClipboard.restype = wintypes.BOOL
    _user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
    _user32.IsClipboardFormatAvailable.restype = wintypes.BOOL
    _user32.GetClipboardData.argtypes = [wintypes.UINT]
    _user32.GetClipboardData.restype = wintypes.HANDLE
    _user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    _user32.SetClipboardData.restype = wintypes.HANDLE

    _kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    _kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    _kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    _kernel32.GlobalLock.restype = wintypes.LPVOID
    _kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    _kernel32.GlobalUnlock.restype = wintypes.BOOL
    _kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    _kernel32.GlobalFree.restype = wintypes.HGLOBAL
else:  # pragma: no cover - not Windows
    _user32 = _kernel32 = None


class ClipboardBusy(RuntimeError):
    """Another program is holding the clipboard open."""


def _open() -> None:
    if _user32 is None:
        raise ClipboardBusy("the clipboard is only available on Windows")
    for _ in range(_OPEN_RETRIES):
        if _user32.OpenClipboard(None):
            return
        time.sleep(_OPEN_DELAY)
    raise ClipboardBusy("the clipboard is held open by another program")


def read_text() -> str | None:
    """The clipboard's text, or None when it holds no text."""
    _open()
    try:
        if not _user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
            return None
        handle = _user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return None
        ptr = _kernel32.GlobalLock(handle)
        if not ptr:
            return None
        try:
            return ctypes.wstring_at(ptr)
        finally:
            _kernel32.GlobalUnlock(handle)
    finally:
        _user32.CloseClipboard()


def write_text(text: str) -> None:
    data = (text + "\0").encode("utf-16-le")
    handle = _kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
    if not handle:
        raise OSError("could not allocate clipboard memory")
    ptr = _kernel32.GlobalLock(handle)
    if not ptr:
        _kernel32.GlobalFree(handle)
        raise OSError("could not lock clipboard memory")
    ctypes.memmove(ptr, data, len(data))
    _kernel32.GlobalUnlock(handle)
    _open()
    try:
        _user32.EmptyClipboard()
        if not _user32.SetClipboardData(CF_UNICODETEXT, handle):
            _kernel32.GlobalFree(handle)
            raise OSError("could not set the clipboard text")
    finally:
        _user32.CloseClipboard()


def clear() -> None:
    _open()
    try:
        _user32.EmptyClipboard()
    finally:
        _user32.CloseClipboard()


class ClipboardGuard:
    """Remember the clipboard and put it back when the scan is done."""

    def __init__(self):
        self.saved: str | None = None
        self.had_text = False

    def save(self) -> "ClipboardGuard":
        try:
            self.saved = read_text()
            self.had_text = self.saved is not None
        except ClipboardBusy:
            self.saved = None
            self.had_text = False
        return self

    def restore(self) -> None:
        try:
            if self.had_text:
                write_text(self.saved or "")
            else:
                clear()
        except (ClipboardBusy, OSError):
            pass

    def __enter__(self) -> "ClipboardGuard":
        return self.save()

    def __exit__(self, *exc) -> None:
        self.restore()
