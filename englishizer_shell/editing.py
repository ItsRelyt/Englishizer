"""Pure text-editing math: span replacement, readback verification, re-anchoring.

The engine reports issues as absolute character offsets into the text that was
checked, so a fix is a span replacement: ``text[:start] + replacement + text[end:]``.
Nothing in this module touches a window, a keyboard or the disk, so every rule
here is covered directly by the unit tests in ``tests/test_shell_editing.py``.
"""

from __future__ import annotations

APPLIED = "applied"
UNCHANGED = "unchanged"
DIVERGED = "diverged"

CONTEXT_CHARS = 24      # flanking characters used to re-locate a stale span
NEAR_CHARS = 400        # how far a lone span may drift and still be trusted


def apply_span(text: str, start: int, end: int, replacement: str) -> str:
    """Replace ``text[start:end]`` with ``replacement``. The only edit primitive."""
    if not (0 <= start <= end <= len(text)):
        raise ValueError(f"span ({start}, {end}) is out of range for text of length {len(text)}")
    return text[:start] + replacement + text[end:]


def changed_range(old_text: str, new_text: str) -> tuple[int, int]:
    """The smallest ``[start, end)`` run of ``old_text`` that was replaced.

    Used to know which part of the field an edit touched; the engine's cache
    re-runs only the sentence that contains it.
    """
    limit = min(len(old_text), len(new_text))
    start = 0
    while start < limit and old_text[start] == new_text[start]:
        start += 1
    end_old, end_new = len(old_text), len(new_text)
    while end_old > start and end_new > start and old_text[end_old - 1] == new_text[end_new - 1]:
        end_old -= 1
        end_new -= 1
    return start, end_old


def verify_readback(old_text: str, start: int, end: int, replacement: str, readback: str | None) -> str:
    """Classify what the field actually holds after an apply attempt.

    ``applied``   -- the field now contains exactly the expected text (or the
                     replacement landed in place while the rest of the field
                     changed on its own);
    ``unchanged`` -- the field still reads exactly as it did before the attempt;
    ``diverged``  -- anything else: the field is not in a state we asked for and
                     the caller must re-read and re-check instead of guessing.
    """
    if readback is None:
        return DIVERGED
    expected = apply_span(old_text, start, end, replacement)
    if readback == expected:
        return APPLIED
    if readback == old_text:
        return UNCHANGED
    if (
        readback[:start] == old_text[:start]
        and readback[start:start + len(replacement)] == replacement
        and readback[start + len(replacement):].startswith(old_text[end:])
    ):
        return APPLIED
    return DIVERGED


def reanchor(fresh_text: str, old_text: str, start: int, end: int) -> tuple[int, int] | None:
    """Locate a span computed on ``old_text`` inside ``fresh_text``.

    Returns ``(start, end)`` in ``fresh_text``, or ``None`` when the span can no
    longer be placed with confidence -- the caller must re-check the fresh text
    rather than apply an edit to the wrong characters.
    """
    if old_text == fresh_text:
        return (start, end) if 0 <= start < end <= len(old_text) else None
    if not (0 <= start < end <= len(old_text)):
        return None
    span = old_text[start:end]
    before = old_text[max(0, start - CONTEXT_CHARS):start]
    after = old_text[end:end + CONTEXT_CHARS]

    needle = before + span + after
    first = fresh_text.find(needle)
    if first != -1 and fresh_text.find(needle, first + 1) == -1:
        hit = first + len(before)
        return hit, hit + len(span)

    hits = []
    pos = fresh_text.find(span)
    while pos != -1:
        hits.append(pos)
        pos = fresh_text.find(span, pos + 1)
    if len(hits) == 1:
        return hits[0], hits[0] + len(span)
    if len(hits) > 1:
        ranked = sorted(hits, key=lambda h: abs(h - start))
        if abs(ranked[0] - start) <= NEAR_CHARS and ranked[0] != ranked[1] \
                and abs(ranked[0] - start) < abs(ranked[1] - start):
            return ranked[0], ranked[0] + len(span)
    return None


def unit_offset(text: str, index: int) -> int:
    """Offset in UTF-16 code units for ``index`` in Python characters.

    UI Automation counts characters in UTF-16 code units, so a text range is
    addressed with this instead of a plain Python index (they differ only after
    an astral character such as an emoji).
    """
    if index <= 0:
        return 0
    chunk = text[:index]
    if chunk.isascii():
        return index
    return len(chunk.encode("utf-16-le")) // 2
