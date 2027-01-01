"""Paths and user settings for the shell.

Everything the shell owns lives in ``~/Englishizer``: the user dictionary and
an optional ``config.json``. Nothing else is ever written to disk.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

HOME_DIR = Path.home() / "Englishizer"
DICTIONARY_PATH = HOME_DIR / "dictionary.txt"
CONFIG_PATH = HOME_DIR / "config.json"

DEFAULTS = {
    "hotkey_toggle": "<ctrl>+<alt>+e",       # show / refresh the card from the focused field
    "hotkey_scan": "<ctrl>+<alt>+v",         # force the clipboard scan (copy field, restore clipboard)
    "hotkey_apply": "<ctrl>+<alt>+a",        # apply the current suggestion
    "hotkey_next": "<ctrl>+<alt>+<right>",     # next issue
    "hotkey_prev": "<ctrl>+<alt>+<left>",      # previous issue
    "hotkey_ignore": "<ctrl>+<alt>+x",       # ignore the current issue
    "hotkey_dictionary": "<ctrl>+<alt>+d",   # add the current word to the dictionary
    "hotkey_collapse": "<ctrl>+<alt>+c",     # collapse / expand the card
    "hotkey_pause": "<ctrl>+<alt>+p",        # pause / resume checking
    "hotkey_quit": "<ctrl>+<alt>+q",         # quit
    "idle_wipe_seconds": 300,                # forget the field text after this much idle
    "max_field_chars": 20000,                # never analyse more than this from one field
    "clipboard_scan": True,                  # allow the copy-and-restore fallback hotkey
}


def ensure_home() -> None:
    HOME_DIR.mkdir(parents=True, exist_ok=True)


def load_config(path: Path | None = None) -> dict:
    path = Path(path or CONFIG_PATH)
    cfg = dict(DEFAULTS)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return cfg
    if isinstance(raw, dict):
        for key, value in raw.items():
            if key in cfg:
                cfg[key] = value
    return cfg


def save_config(cfg: dict, path: Path | None = None) -> None:
    path = Path(path or CONFIG_PATH)
    ensure_home()
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
