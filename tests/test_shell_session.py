"""Apply-and-verify behaviour of the shell controller, driven by an in-memory field."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from englishizer_core import Checker, Issue
from englishizer_shell.dictionary import UserDictionary
from englishizer_shell.session import FieldSnapshot, Session


class FakeField:
    """An in-memory stand-in for the focused field."""

    def __init__(self, text="", caret=None):
        self.text = text
        self.caret = caret
        self.writes = []
        self.reads = 0
        self.ignore_writes = False       # the app refuses the edit: field stays as it was
        self.mutate_on_write = None      # callable(text) -> text, simulates a meddling app
        self.unreadable = False
        self.scanned = None

    def read(self):
        self.reads += 1
        if self.unreadable:
            return None
        caret = self.caret if self.caret is not None else len(self.text)
        return FieldSnapshot(self.text, caret=caret)

    def write_span(self, start, end, replacement, expected_text=""):
        self.writes.append((start, end, replacement))
        self.expected = expected_text
        if self.ignore_writes:
            return
        text = self.text[:start] + replacement + self.text[end:]
        if self.mutate_on_write is not None:
            text = self.mutate_on_write(text)
        self.text = text

    def readback(self):
        self.readbacks = getattr(self, "readbacks", 0) + 1
        return self.read()

    def scan(self):
        return self.scanned


class SessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checker = Checker()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dict_path = Path(self.tmp.name) / "dictionary.txt"
        self.dict = UserDictionary(self.dict_path)
        self.now = 1000.0
        self.field = FakeField("I recieve teh mail.")
        self.session = self.make_session()

    def tearDown(self):
        self.tmp.cleanup()

    def make_session(self, field=None):
        return Session(self.checker, field or self.field, dictionary=self.dict,
                       idle_wipe_seconds=60, clock=lambda: self.now)

    # ------------------------------------------------------------- refresh

    def test_refresh_reads_field_and_produces_engine_issues(self):
        self.assertTrue(self.session.refresh())
        rules = {i.rule_id for i in self.session.issues}
        self.assertIn("SPELLING", rules)
        self.assertTrue(len(self.session.issues) >= 2)

    def test_refresh_empty_or_missing_field_wipes(self):
        self.session.refresh()
        self.assertFalse(self.make_session(FakeField("   ")).refresh())
        s = self.make_session()
        s.field.unreadable = True
        self.assertFalse(s.refresh())
        self.assertEqual(s.text, "")
        self.assertEqual(s.issues, [])

    def test_issue_picked_nearest_the_caret(self):
        self.field.text = "teh first and teh second issue"
        self.field.caret = len(self.field.text)
        self.session.refresh()
        cur = self.session.current()
        self.assertEqual(cur.start, self.field.text.rindex("teh"))

    # ------------------------------------------------------------- navigation

    def test_step_wraps_around(self):
        self.session.refresh()
        n = len(self.session.issues)
        self.session.index = 0
        self.assertIs(self.session.current(), self.session.issues[0])
        self.session.step(-1)
        self.assertEqual(self.session.index, n - 1)
        self.session.step(1)
        self.assertEqual(self.session.index, 0)

    def test_ignore_removes_issue_from_list(self):
        self.session.refresh()
        issue = self.session.current()
        before = len(self.session.issues)
        self.assertTrue(self.session.ignore_current())
        self.assertEqual(len(self.session.issues), before - 1)
        self.assertNotIn(issue, self.session.issues)
        self.session.refresh()                      # a fresh check is allowed to show it again
        self.assertIn(issue, self.session.issues)

    # ----------------------------------------------------------------- apply

    def test_apply_replaces_only_the_span(self):
        self.session.refresh()
        issue = self.session.current()
        old = self.session.text
        outcome = self.session.apply()
        self.assertEqual(outcome.status, "applied")
        self.assertEqual(self.field.text, old[:issue.start] + issue.replacements[0] + old[issue.end:])
        self.assertEqual(len(self.field.writes), 1)
        self.assertNotIn(issue, self.session.issues)
        self.assertEqual(self.session.text, self.field.text)

    def test_apply_explicit_replacement(self):
        self.field.text = "I recieve teh mail."
        self.session.refresh()
        issue = next(i for i in self.session.issues if i.replacements and "recieve" in self.session.text[i.start:i.end])
        self.session.index = self.session.issues.index(issue)
        self.assertEqual(self.session.apply("receive").status, "applied")
        self.assertIn("receive", self.field.text)
        self.assertNotIn("recieve", self.field.text)

    def test_apply_without_fix_reports_no_fix(self):
        class NoFixChecker:
            def check(self, text):
                return [Issue(0, 3, "NOTE_ONLY", "style", "Just a note.", (), "hint")]

        session = Session(NoFixChecker(), self.field)
        session.refresh()
        self.assertEqual(session.current().rule_id, "NOTE_ONLY")
        self.assertEqual(session.apply().status, "no_fix")
        self.assertEqual(self.field.writes, [])

    def test_apply_empty_session_reports_no_issue(self):
        self.session.refresh()
        while self.session.current() is not None:
            self.session.ignore_current()
        self.assertEqual(self.session.apply().status, "no_issue")

    def test_field_that_refuses_the_edit_is_reported_unchanged(self):
        self.session.refresh()
        self.field.ignore_writes = True
        outcome = self.session.apply()
        self.assertEqual(outcome.status, "unchanged")
        self.assertEqual(self.field.text, "I recieve teh mail.")
        self.assertEqual(self.session.text, self.field.text)
        self.assertTrue(self.session.issues)

    def test_field_unreadable_before_apply(self):
        self.session.refresh()
        self.field.unreadable = True
        self.assertEqual(self.session.apply().status, "no_field")

    def test_field_unreadable_after_write_does_not_claim_success(self):
        self.session.refresh()
        real_read = self.field.read
        calls = {"n": 0}

        def flaky_read():
            calls["n"] += 1
            return real_read() if calls["n"] == 1 else None

        self.field.read = flaky_read
        self.assertEqual(self.session.apply().status, "no_field")

    # ------------------------------------------------------- drifting field

    def test_stale_offsets_are_reanchored_after_text_shift(self):
        self.field.text = "I recieve teh mail."
        self.session.refresh()
        issue = next(i for i in self.session.issues if self.session.text[i.start:i.end] == "teh")
        self.session.index = self.session.issues.index(issue)
        # the user types at the start of the field between the check and the apply
        self.field.text = "Hi! I recieve teh mail."
        outcome = self.session.apply()
        self.assertEqual(outcome.status, "applied")
        self.assertEqual(self.field.text, "Hi! I recieve the mail.")
        self.assertEqual(self.field.writes[-1], (14, 17, "the"))

    def test_gone_span_forces_recheck_without_writing(self):
        self.field.text = "I recieve teh mail."
        self.session.refresh()
        self.field.text = "Something else entirely."
        outcome = self.session.apply()
        self.assertEqual(outcome.status, "rechecked")
        self.assertEqual(self.field.writes, [])
        self.assertEqual(self.session.text, "Something else entirely.")

    def test_diverged_readback_resyncs_and_never_guesses(self):
        self.field.text = "I recieve teh mail."
        self.session.refresh()
        issue = next(i for i in self.session.issues if self.session.text[i.start:i.end] == "teh")
        self.session.index = self.session.issues.index(issue)
        # the app mangles the field instead of replacing the span in place
        self.field.mutate_on_write = lambda text: "[weird] " + text
        outcome = self.session.apply()
        self.assertEqual(outcome.status, "diverged")
        self.assertEqual(self.session.text, self.field.text)
        # the resynced issue list must describe the field's real text
        for i in self.session.issues:
            self.assertTrue(0 <= i.start < i.end <= len(self.session.text))

    # ------------------------------------------------------------ dictionary

    def test_add_current_word_persists_and_stops_flagging(self):
        self.field.text = "I recieve teh mail."
        self.session.refresh()
        spelling = next(i for i in self.session.issues if self.session.text[i.start:i.end] == "recieve")
        self.session.index = self.session.issues.index(spelling)
        word = self.session.add_current_word()
        self.assertEqual(word, "recieve")
        self.assertIn("recieve", self.dict_path.read_text(encoding="utf-8"))
        self.assertNotIn(spelling, self.session.issues)
        self.session.refresh()
        self.assertNotIn("recieve", [self.session.text[i.start:i.end] for i in self.session.issues])
        # restore the shared checker's dictionary for other tests
        self.checker.set_user_dictionary(self.dict_path.parent / "empty.txt")

    def test_add_multiword_span_is_refused(self):
        self.field.text = "Try in order to run it."
        self.session.refresh()
        hint = next((i for i in self.session.issues if self.session.text[i.start:i.end] == "in order to"), None)
        if hint is None:
            self.skipTest("style rule not produced for this sentence")
        self.session.index = self.session.issues.index(hint)
        self.assertIsNone(self.session.add_current_word())

    # ------------------------------------------------------------- lifecycle

    def test_wipe_clears_every_trace_of_field_text(self):
        self.session.refresh()
        self.session.wipe()
        self.assertEqual(self.session.text, "")
        self.assertEqual(self.session.issues, [])
        self.assertIsNone(self.session.snap)
        self.assertIsNone(self.session.current())

    def test_idle_expiry(self):
        self.session.refresh()
        self.now += 30
        self.assertFalse(self.session.idle_expired())
        self.now += 31
        self.assertTrue(self.session.idle_expired())

    def test_clock_touched_on_actions(self):
        self.session.refresh()
        self.now += 20
        self.session.step(1)
        self.assertFalse(self.session.idle_expired())

    def test_clipboard_scan_fallback_uses_snapshot(self):
        self.session.field.scanned = FieldSnapshot("teh scanned text")
        self.assertTrue(self.session.refresh_via_clipboard())
        self.assertEqual(self.session.text, "teh scanned text")
        self.assertTrue(self.session.issues)


if __name__ == "__main__":
    unittest.main()
