"""Englishizer desktop shell: a system-wide writing helper for Windows.

The shell reads the focused text field through Windows accessibility, checks it
with :mod:`englishizer_core` (fully local, no model, no network) and offers each
issue in a floating card near the caret. Applying a fix edits only the differing
span in the real field and verifies the field before and after.

Layout:
    editing.py     pure span math: apply, verify, re-anchor, unit offsets
    dictionary.py  the user dictionary file
    session.py     the controller shared by every surface (UI free)
    field.py       Windows UI Automation field adapter + clipboard scan fallback
    clipboard.py   Win32 clipboard read/write with save-and-restore
    card.py        the tkinter suggestion card
    hotkeys.py     global hotkeys (pynput)
    tray.py        the notification-area icon (Win32, no extra dependency)
    app.py         wiring + entry point
"""

__version__ = "0.2.0"
