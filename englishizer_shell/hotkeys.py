"""Global hotkeys (pynput) and the modifier-release guard used before typing."""

from __future__ import annotations

import ctypes
import time

IS_WINDOWS = hasattr(ctypes, "windll") and hasattr(ctypes.windll, "user32")

VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN = 0x10, 0x11, 0x12, 0x5B, 0x5C
_MODIFIER_KEYS = (VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN)


def wait_modifiers_released(timeout: float = 1.2) -> bool:
    """Block until the hotkey's modifiers are up.

    Typing a replacement while Ctrl+Alt is still held would send Ctrl+Alt+<key>
    instead of text, so an apply waits (briefly) for the user to let go.
    """
    if not IS_WINDOWS:
        return True
    user32 = ctypes.windll.user32
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not any(user32.GetAsyncKeyState(vk) & 0x8000 for vk in _MODIFIER_KEYS):
            return True
        time.sleep(0.02)
    return False


class Hotkeys:
    def __init__(self, bindings: dict):
        from pynput import keyboard
        self.invalid: list[str] = []
        valid = {}
        for combo, callback in bindings.items():
            try:
                keyboard.HotKey.parse(combo)
            except (ValueError, TypeError):
                self.invalid.append(combo)
                continue
            valid[combo] = callback
        self._bindings = valid
        self._listener = keyboard.GlobalHotKeys(valid)

    def start(self) -> None:
        self._listener.start()

    def stop(self) -> None:
        try:
            self._listener.stop()
        except Exception:
            pass
