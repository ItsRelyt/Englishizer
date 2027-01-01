"""Unit tests for the shell's pure editing logic (no window, no disk)."""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from englishizer_shell import editing


class ApplySpanTests(unittest.TestCase):
    def test_replaces_only_the_span(self):
        self.assertEqual(editing.apply_span("their house", 0, 5, "there"), "there house")

    def test_insertion_and_deletion(self):
        self.assertEqual(editing.apply_span("abc", 1, 1, "XY"), "aXYbc")
        self.assertEqual(editing.apply_span("abc", 1, 3, ""), "a")

    def test_end_of_text(self):
        self.assertEqual(editing.apply_span("teh", 0, 3, "the"), "the")

    def test_out_of_range_raises(self):
        with self.assertRaises(ValueError):
            editing.apply_span("abc", 2, 9, "x")
        with self.assertRaises(ValueError):
            editing.apply_span("abc", -1, 2, "x")
        with self.assertRaises(ValueError):
            editing.apply_span("abc", 3, 1, "x")


class ChangedRangeTests(unittest.TestCase):
    def test_single_word_edit(self):
        self.assertEqual(editing.changed_range("the the build", "the build"), (4, 8))

    def test_growth(self):
        old = "their is a problem"
        new = "there is a problem"
        start, end = editing.changed_range(old, new)
        self.assertEqual((start, end), (3, 5))
        self.assertEqual((old[start:end], new[start:end]), ("ir", "re"))
        self.assertEqual(editing.apply_span(old, start, end, new[start:end]), new)

    def test_identical(self):
        self.assertEqual(editing.changed_range("same", "same"), (4, 4))

    def test_middle_insert(self):
        start, end = editing.changed_range("abXcd", "abXYZcd")
        self.assertEqual((start, end), (3, 3))
        self.assertEqual(editing.apply_span("abXcd", start, end, "YZ"), "abXYZcd")


class VerifyReadbackTests(unittest.TestCase):
    OLD = "I recieve mail."
    START, END, REPL = 2, 9, "receive"

    def test_exact_expected_is_applied(self):
        expected = editing.apply_span(self.OLD, self.START, self.END, self.REPL)
        self.assertEqual(editing.verify_readback(self.OLD, self.START, self.END, self.REPL, expected),
                         editing.APPLIED)

    def test_unchanged_field(self):
        self.assertEqual(editing.verify_readback(self.OLD, self.START, self.END, self.REPL, self.OLD),
                         editing.UNCHANGED)

    def test_applied_while_user_types_elsewhere(self):
        expected = editing.apply_span(self.OLD, self.START, self.END, self.REPL)
        readback = expected + " More text."
        self.assertEqual(editing.verify_readback(self.OLD, self.START, self.END, self.REPL, readback),
                         editing.APPLIED)

    def test_wrong_place_is_diverged(self):
        readback = "I recieve mail. receive"
        self.assertEqual(editing.verify_readback(self.OLD, self.START, self.END, self.REPL, readback),
                         editing.DIVERGED)

    def test_garbled_is_diverged(self):
        readback = "I rcv mail."
        self.assertEqual(editing.verify_readback(self.OLD, self.START, self.END, self.REPL, readback),
                         editing.DIVERGED)

    def test_none_readback_is_diverged(self):
        self.assertEqual(editing.verify_readback(self.OLD, self.START, self.END, self.REPL, None),
                         editing.DIVERGED)


class ReanchorTests(unittest.TestCase):
    OLD = "The quick brown fox jumps over the laxy dog."

    def test_text_moved_by_an_inserted_prefix(self):
        start, end = 35, 39                         # "laxy"
        self.assertEqual(self.OLD[start:end], "laxy")
        fresh = "Yesterday. " + self.OLD
        self.assertEqual(editing.reanchor(fresh, self.OLD, start, end), (start + 11, end + 11))

    def test_span_survives_an_edit_elsewhere(self):
        start, end = 4, 9                           # "quick"
        fresh = self.OLD.replace("jumps", "leaps")  # same length here, but content changed
        self.assertEqual(editing.reanchor(fresh, self.OLD, start, end), (start, end))

    def test_identical_text_keeps_offsets(self):
        self.assertEqual(editing.reanchor(self.OLD, self.OLD, 4, 9), (4, 9))

    def test_missing_span_returns_none(self):
        start, end = 35, 39
        self.assertEqual(self.OLD[start:end], "laxy")
        fresh = self.OLD.replace("laxy", "lazy")
        self.assertIsNone(editing.reanchor(fresh, self.OLD, start, end))

    def test_ambiguous_duplicate_span_returns_none(self):
        old = "x cat y cat z"
        start, end = 2, 5                            # the first "cat"
        fresh = "cat cat"                            # both remaining spans sit the same distance away
        self.assertIsNone(editing.reanchor(fresh, old, start, end))

    def test_nearest_of_several_identical_spans(self):
        old = "teh one and teh two and teh three"
        fresh = old.replace("one", "1")              # "teh" now at 0, 10, 22
        target = old.index("teh", 20)                # third occurrence, offset 24
        result = editing.reanchor(fresh, old, target, target + 3)
        self.assertIsNotNone(result)
        s, e = result
        self.assertEqual(fresh[s:e], "teh")
        self.assertEqual(s, 22)

    def test_invalid_span_returns_none(self):
        self.assertIsNone(editing.reanchor("x", self.OLD, 5, 5))


class UnitOffsetTests(unittest.TestCase):
    def test_ascii_is_identity(self):
        self.assertEqual(editing.unit_offset("hello world", 7), 7)

    def test_emoji_counts_two_units(self):
        text = "a\U0001F600b"
        self.assertEqual(editing.unit_offset(text, 1), 1)
        self.assertEqual(editing.unit_offset(text, 2), 3)   # after the emoji
        self.assertEqual(editing.unit_offset(text, 3), 4)


if __name__ == "__main__":
    unittest.main()
