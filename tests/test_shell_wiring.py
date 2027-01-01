"""Config round-trip and hotkey-combination validity."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from englishizer_shell import config

try:
    from pynput import keyboard
except Exception:            # pynput is optional for the non-UI test run
    keyboard = None


class ConfigTests(unittest.TestCase):
    def test_missing_file_returns_defaults(self):
        cfg = config.load_config(Path(tempfile.gettempdir()) / "nope-englishizer.json")
        self.assertEqual(cfg, config.DEFAULTS)

    def test_round_trip_keeps_known_keys_and_ignores_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            cfg = dict(config.DEFAULTS)
            cfg["idle_wipe_seconds"] = 60
            cfg["not_a_real_key"] = True
            config.save_config(cfg, path)
            loaded = config.load_config(path)
            self.assertEqual(loaded["idle_wipe_seconds"], 60)
            self.assertNotIn("not_a_real_key", loaded)

    def test_bad_json_falls_back_to_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text("{not json", encoding="utf-8")
            self.assertEqual(config.load_config(path), config.DEFAULTS)


@unittest.skipIf(keyboard is None, "pynput is not installed")
class HotkeyFormatTests(unittest.TestCase):
    def test_every_default_hotkey_is_unique_and_valid(self):
        combos = [v for k, v in config.DEFAULTS.items() if k.startswith("hotkey_")]
        self.assertEqual(len(combos), len(set(combos)))
        for combo in combos:
            keyboard.HotKey.parse(combo)          # raises ValueError when malformed


if __name__ == "__main__":
    unittest.main()
