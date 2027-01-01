"""Clipboard save/restore against the real Windows clipboard (skipped elsewhere)."""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from englishizer_shell import clipboard

WINDOWS = sys.platform == "win32"


@unittest.skipUnless(WINDOWS, "the clipboard round-trip needs Windows")
class ClipboardTests(unittest.TestCase):
    def setUp(self):
        self.original = clipboard.read_text()
        self.guard = clipboard.ClipboardGuard().save()

    def tearDown(self):
        self.guard.restore()

    def test_write_then_read(self):
        clipboard.write_text("Englishizer clipboard test ✓")
        self.assertEqual(clipboard.read_text(), "Englishizer clipboard test ✓")

    def test_unicode_round_trip(self):
        text = "café — “quoted” \nsecond line"
        clipboard.write_text(text)
        self.assertEqual(clipboard.read_text(), text)

    def test_guard_restores_previous_text(self):
        clipboard.write_text("before")
        guard = clipboard.ClipboardGuard().save()
        clipboard.write_text("during")
        guard.restore()
        self.assertEqual(clipboard.read_text(), "before")

    def test_guard_restores_empty_clipboard(self):
        clipboard.clear()
        self.assertIsNone(clipboard.read_text())
        guard = clipboard.ClipboardGuard().save()
        clipboard.write_text("during")
        guard.restore()
        self.assertIsNone(clipboard.read_text())

    def test_guard_as_context_manager(self):
        clipboard.write_text("keep me")
        with clipboard.ClipboardGuard():
            clipboard.write_text("temp")
            self.assertEqual(clipboard.read_text(), "temp")
        self.assertEqual(clipboard.read_text(), "keep me")


if __name__ == "__main__":
    unittest.main()
