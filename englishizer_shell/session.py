"""The controller that ties the checker, the focused field and the card together.

It has no UI and no Windows imports: a ``Field`` is anything that can ``read()``
the focused text and ``write_span()`` a replacement into it. The Windows
adapter lives in ``field.py``; the tests drive this class with an in-memory
field so the apply-and-verify behaviour is covered without a window.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Protocol

from englishizer_core import Issue

from . import editing


@dataclass
class FieldSnapshot:
    text: str
    caret: int | None = None
    rect: tuple[int, int, int, int] | None = None      # caret bounds on screen (x, y, w, h)
    field_id: object = None                            # identity of the focused control, if known


@dataclass
class Outcome:
    status: str
    message: str = ""
    replacement: str = ""


class Field(Protocol):
    def read(self) -> FieldSnapshot | None: ...

    def write_span(self, start: int, end: int, replacement: str, expected_text: str) -> None: ...

    def scan(self) -> FieldSnapshot | None: ...


class Session:
    """Holds the field snapshot and the issue list for one focused field."""

    def __init__(self, checker, field, dictionary=None, idle_wipe_seconds: int = 300,
                 clock=time.monotonic):
        self.checker = checker
        self.field = field
        self.dictionary = dictionary
        self.idle_wipe_seconds = idle_wipe_seconds
        self.clock = clock
        self.paused = False
        self.text = ""
        self.snap: FieldSnapshot | None = None
        self.issues: list[Issue] = []
        self.index = 0
        self.ignored: set[tuple[int, int, str]] = set()
        self.touched = clock()

    # ------------------------------------------------------------------ state

    def refresh(self, snapshot: FieldSnapshot | None = None) -> bool:
        """Read the focused field and run the checker over it."""
        snap = snapshot if snapshot is not None else self.field.read()
        if snap is None or not snap.text.strip():
            self.wipe()
            return False
        self.snap = snap
        self.text = snap.text
        self.ignored.clear()
        self.issues = self.checker.check(self.text)
        self.index = self._index_for(snap.caret if snap.caret is not None else 0)
        self.touched = self.clock()
        return True

    def refresh_via_clipboard(self) -> bool:
        """Fallback for a field the accessibility API cannot read."""
        if not hasattr(self.field, "scan"):
            return False
        try:
            snap = self.field.scan()
        except Exception:
            return False
        return self.refresh(snap) if snap is not None else False

    def current(self) -> Issue | None:
        if not self.issues:
            return None
        self.index = max(0, min(self.index, len(self.issues) - 1))
        return self.issues[self.index]

    def step(self, delta: int) -> Issue | None:
        if not self.issues:
            return None
        self.index = (self.index + delta) % len(self.issues)
        self.touched = self.clock()
        return self.current()

    def ignore_current(self) -> bool:
        issue = self.current()
        if issue is None:
            return False
        self.ignored.add((issue.start, issue.end, issue.rule_id))
        self.issues.pop(self.index)
        if self.index >= len(self.issues):
            self.index = 0
        self.touched = self.clock()
        return True

    def add_current_word(self) -> str | None:
        """Add the word of the current issue to the user dictionary and re-check."""
        issue = self.current()
        if issue is None or self.dictionary is None:
            return None
        word = self.dictionary.add(self.text[issue.start:issue.end])
        if word is None:
            return None
        self.checker.set_user_dictionary(str(self.dictionary.path))
        self.issues = self.checker.check(self.text)
        self.index = min(self.index, max(len(self.issues) - 1, 0))
        self.touched = self.clock()
        return word

    def wipe(self) -> None:
        """Forget the field text (called when idle or when the field is gone)."""
        self.text = ""
        self.snap = None
        self.issues = []
        self.index = 0
        self.ignored.clear()

    def idle_expired(self) -> bool:
        return self.idle_wipe_seconds > 0 and self.clock() - self.touched >= self.idle_wipe_seconds

    # ------------------------------------------------------------------ edit

    def apply(self, replacement: str | None = None) -> Outcome:
        issue = self.current()
        if issue is None:
            return Outcome("no_issue", "Nothing to fix")
        if replacement is None:
            if not issue.replacements:
                return Outcome("no_fix", issue.message)
            replacement = issue.replacements[0]

        fresh = self.field.read()
        if fresh is None:
            return Outcome("no_field", "The field could no longer be read")

        start, end = issue.start, issue.end
        reanchored = False
        if fresh.text != self.text:
            span = editing.reanchor(fresh.text, self.text, start, end)
            if span is None:
                self._resync(fresh.text, anchor=start, caret=fresh.caret)
                return Outcome("rechecked", "The text changed — suggestions refreshed")
            start, end = span
            reanchored = True

        old_span = fresh.text[start:end]
        self.field.write_span(start, end, replacement, editing.apply_span(fresh.text, start, end, replacement))
        after = self._readback()
        if after is None:
            return Outcome("no_field", "The field could not be read back")

        status = editing.verify_readback(fresh.text, start, end, replacement, after.text)
        if status == editing.APPLIED:
            self.snap = after
            self.text = after.text
            self.ignored.clear()
            self.issues = self.checker.check(self.text)
            self.index = self._index_for(start + len(replacement))
            self.touched = self.clock()
            return Outcome("applied", issue.message, replacement)

        if status == editing.UNCHANGED:
            if after.text != self.text:
                self._resync(after.text, anchor=start, caret=after.caret)
            return Outcome("unchanged", f"Couldn't change “{old_span}” in the field")

        self._resync(after.text, anchor=start, caret=after.caret)
        return Outcome("diverged", "The field changed unexpectedly — suggestions refreshed")

    # --------------------------------------------------------------- internals

    def _readback(self) -> FieldSnapshot | None:
        """Read the field back after a write: the written control if the field
        can address it, otherwise whatever is focused."""
        readback = getattr(self.field, "readback", None)
        if readback is not None:
            snapshot = readback()
            if snapshot is not None:
                return snapshot
        return self.field.read()

    def _resync(self, text: str, anchor: int, caret: int | None = None) -> None:
        self.text = text
        self.ignored.clear()
        self.issues = self.checker.check(text)
        self.index = self._index_for(anchor)
        self.touched = self.clock()

    def _index_for(self, pos: int) -> int:
        """The issue nearest at-or-after ``pos``, else the last one before it, else 0."""
        if not self.issues:
            return 0
        for i, issue in enumerate(self.issues):
            if issue.end >= pos:
                return i
        return len(self.issues) - 1
