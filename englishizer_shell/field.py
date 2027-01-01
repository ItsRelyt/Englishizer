"""The focused-field adapter for Windows (UI Automation).

``read()``          the focused text control's text, caret and caret bounds,
                    or None when the focused thing is not a readable text field
                    or is a password box.
``write_span()``    replace one span, once, preferring native text-pattern
                    selection + typing and falling back to ValuePattern.
``scan()``          the fallback for fields accessibility cannot see: select
                    all, copy, read the clipboard, restore the clipboard.
``rect_of()``       where a span sits on screen, so the card appears next to it.

Every method enters the UI Automation thread context itself, so it is safe to
call from the worker threads the app uses.
"""

from __future__ import annotations

import contextlib
import threading
import time

from . import clipboard
from .session import FieldSnapshot

_SETTLE_SECONDS = 0.05          # pause after selecting a span before typing over it
_READBACK_TIMEOUT = 0.6         # how long an injected edit has to show up in a fresh read
_READBACK_POLL = 0.04
_SCAN_COPY_WAIT = 0.6           # how long to wait for Ctrl+C to reach the clipboard

TEXT_CONTROL_TYPES = ("EditControl", "DocumentControl")


def _auto():
    import uiautomation
    return uiautomation


class WindowsField:
    def __init__(self, max_chars: int = 20000):
        self.max_chars = max_chars
        self._ctrl = None
        self._ctrl_id = None
        self._local = threading.local()

    # ------------------------------------------------------------- plumbing

    @contextlib.contextmanager
    def _context(self):
        """UI Automation needs COM initialised once per thread that uses it.

        Controls read in one COM apartment cannot be used from another, so the
        app serialises every field call on a single worker thread; this only
        has to make sure that thread has been initialised.
        """
        auto = _auto()
        init = getattr(auto, "InitializeUIAutomationInCurrentThread", None)
        if init is not None and getattr(self._local, "ready", False) is False:
            init()
            self._local.ready = True
        yield

    def _pattern(self, ctrl, name: str):
        auto = _auto()
        pattern_id = getattr(auto.PatternId, name)
        try:
            return ctrl.GetPattern(pattern_id)
        except Exception:
            return None

    def _identity(self, ctrl):
        try:
            return tuple(ctrl.GetRuntimeId())
        except Exception:
            return None

    # ----------------------------------------------------------------- read

    def read(self) -> FieldSnapshot | None:
        """Read the focused field, or None if it is not readable text."""
        with self._context():
            auto = _auto()
            try:
                ctrl = auto.GetFocusedControl()
            except Exception:
                return None
            if ctrl is None:
                return None
            if getattr(ctrl, "IsPassword", False):
                return None
            if getattr(ctrl, "ControlTypeName", "") not in TEXT_CONTROL_TYPES:
                return None

            tp = self._pattern(ctrl, "TextPattern")
            raw, caret, rect = None, None, None
            if tp is not None:
                try:
                    raw = tp.DocumentRange.GetText(self.max_chars + 1)
                    caret = self._caret_from_selection(tp, raw)
                    rect = self._rect_at(tp, raw, caret)
                except Exception:
                    raw = None
            if raw is None:
                vp = self._pattern(ctrl, "ValuePattern")
                if vp is None:
                    return None
                try:
                    raw = str(vp.Value or "")
                except Exception:
                    return None
            if raw is None:
                return None
            if rect is None:
                rect = self._control_rect(ctrl)
            self._ctrl = ctrl
            self._ctrl_id = self._identity(ctrl)
            return FieldSnapshot(raw, caret=caret, rect=rect, field_id=self._ctrl_id)

    def readback(self) -> FieldSnapshot | None:
        """Re-read the control we last wrote to, even if focus has moved on.

        Used only to verify an edit we just made: if another window steals focus
        mid-apply the edit still landed in the field we wrote, and verifying
        against the focused control would report a bogus failure.
        """
        with self._context():
            ctrl = self._ctrl
            if ctrl is None:
                return None
            try:
                if ctrl.IsPassword:
                    return None
            except Exception:
                return None
            raw = self._text_of(ctrl)
            if raw is None:
                return None
            return FieldSnapshot(raw, caret=None, rect=None, field_id=self._ctrl_id)

    def _caret_from_selection(self, tp, raw: str) -> int | None:
        auto = _auto()
        try:
            selections = tp.GetSelection()
            if not selections:
                return None
            doc = tp.DocumentRange
            prefix = doc.Clone()
            prefix.MoveEndpointByRange(auto.TextPatternRangeEndpoint.End, selections[0],
                                       auto.TextPatternRangeEndpoint.Start, waitTime=0)
            caret = len(prefix.GetText(self.max_chars + 1))
            return caret if 0 <= caret <= len(raw) else None
        except Exception:
            return None

    def _range_at(self, tp, start: int, length: int):
        """A TextRange covering ``length`` characters from character ``start``."""
        auto = _auto()
        doc = tp.DocumentRange
        rng = doc.Clone()
        if start > 0:
            rng.MoveEndpointByUnit(auto.TextPatternRangeEndpoint.Start, auto.TextUnit.Character, start, waitTime=0)
        rng.MoveEndpointByRange(auto.TextPatternRangeEndpoint.End, rng, auto.TextPatternRangeEndpoint.Start,
                               waitTime=0)
        if length > 0:
            rng.MoveEndpointByUnit(auto.TextPatternRangeEndpoint.End, auto.TextUnit.Character, length, waitTime=0)
        return rng

    def _rect_at(self, tp, raw: str, caret: int | None):
        if caret is None:
            return None
        try:
            unit = _unit_offset(raw, max(caret - 1, 0))
            rng = self._range_at(tp, unit, 1)
            rects = rng.GetBoundingRectangles()
            if not rects:
                return None
            r = rects[-1]
            return (int(r.left), int(r.top), int(max(r.right - r.left, 1)), int(max(r.bottom - r.top, 1)))
        except Exception:
            return None

    def _control_rect(self, ctrl):
        try:
            r = ctrl.BoundingRectangle
            if r.right > r.left and r.bottom > r.top:
                return (int(r.left), int(r.top), int(r.right - r.left), int(r.bottom - r.top))
        except Exception:
            pass
        return None

    # ---------------------------------------------------------------- write

    def write_span(self, start: int, end: int, replacement: str, expected_text: str) -> None:
        """Try to replace ``[start, end)`` in the field we last read.

        The caller re-reads and verifies; this method only makes the attempt
        and gives up quietly when the field is no longer the one we read or
        the control refuses the edit.
        """
        ctrl = self._ctrl
        if ctrl is None:
            return
        with self._context():
            if not self._still_focused(ctrl):
                return
            if self._write_by_text_pattern(ctrl, start, end, replacement):
                if self._await_readback(ctrl, expected_text):
                    return
            self._write_by_value_pattern(ctrl, expected_text)
            self._await_readback(ctrl, expected_text)

    def _await_readback(self, ctrl, expected_text: str) -> bool:
        """Wait for the edit to show up in a fresh read of the same control."""
        deadline = time.time() + _READBACK_TIMEOUT
        while True:
            if self._text_of(ctrl) == expected_text:
                return True
            if time.time() >= deadline:
                return False
            time.sleep(_READBACK_POLL)

    def _text_of(self, ctrl):
        tp = self._pattern(ctrl, "TextPattern")
        if tp is not None:
            try:
                return tp.DocumentRange.GetText(self.max_chars + 1)
            except Exception:
                pass
        vp = self._pattern(ctrl, "ValuePattern")
        if vp is not None:
            try:
                return str(vp.Value or "")
            except Exception:
                pass
        return None

    def _still_focused(self, ctrl) -> bool:
        auto = _auto()
        try:
            focused = auto.GetFocusedControl()
            return focused is not None and self._identity(focused) == self._ctrl_id
        except Exception:
            return False

    def _write_by_text_pattern(self, ctrl, start: int, end: int, replacement: str) -> bool:
        tp = self._pattern(ctrl, "TextPattern")
        if tp is None:
            return False
        try:
            raw = tp.DocumentRange.GetText(self.max_chars + 1)
            if not (0 <= start <= end <= len(raw)):
                return False
            unit_start = _unit_offset(raw, start)
            unit_end = _unit_offset(raw, end)
            rng = self._range_at(tp, unit_start, unit_end - unit_start)
            if not rng.Select(waitTime=0):
                return False
            time.sleep(_SETTLE_SECONDS)
            _type(replacement)
            return True
        except Exception:
            return False

    def _write_by_value_pattern(self, ctrl, expected_text: str) -> bool:
        vp = self._pattern(ctrl, "ValuePattern")
        if vp is None:
            return False
        try:
            if getattr(vp, "IsReadOnly", False):
                return False
            vp.SetValue(expected_text)
            return True
        except Exception:
            return False

    def rect_of(self, start: int, end: int):
        """Screen rectangle of a span in the control we last read (card placement)."""
        with self._context():
            ctrl = self._ctrl
            if ctrl is None:
                return None
            tp = self._pattern(ctrl, "TextPattern")
            if tp is None:
                return None
            try:
                raw = self._text_of(ctrl)
                if raw is None or not (0 <= start <= end <= len(raw)):
                    return None
                unit_start = _unit_offset(raw, start)
                unit_len = max(1, _unit_offset(raw, end) - unit_start)
                rects = self._range_at(tp, unit_start, unit_len).GetBoundingRectangles()
                if not rects:
                    return None
                r = rects[0]
                return (int(r.left), int(r.top), int(max(r.right - r.left, 1)), int(max(r.bottom - r.top, 1)))
            except Exception:
                return None

    # ----------------------------------------------------------- clipboard

    def scan(self) -> FieldSnapshot | None:
        """Clipboard fallback: Ctrl+A, Ctrl+C, read, restore the clipboard."""
        from pynput.keyboard import Controller, Key

        guard = clipboard.ClipboardGuard().save()
        try:
            kb = Controller()
            with kb.pressed(Key.ctrl):
                kb.press("a")
                kb.release("a")
                kb.press("c")
                kb.release("c")
            text = None
            deadline = time.time() + _SCAN_COPY_WAIT
            while time.time() < deadline:
                time.sleep(0.04)
                current = clipboard.read_text()
                if current and current != guard.saved:
                    text = current
                    break
            kb.press(Key.right)
            kb.release(Key.right)          # collapse the select-all back to a caret
        except Exception:
            text = None
        finally:
            guard.restore()
        if not text or len(text) > self.max_chars:
            return None
        return FieldSnapshot(text, caret=len(text), rect=None)


def _unit_offset(text: str, index: int) -> int:
    from .editing import unit_offset
    return unit_offset(text, index)


def _type(text: str) -> None:
    from pynput.keyboard import Controller, Key
    kb = Controller()
    if not text:
        kb.press(Key.backspace)
        kb.release(Key.backspace)
        return
    kb.type(text)
