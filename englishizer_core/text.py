"""Text utilities: sentence/segment splitting, word iteration, case helpers."""

from __future__ import annotations

import re

WORD_RE = re.compile(r"[A-Za-z]+(?:['\u2019][A-Za-z]+)*")

# Common abbreviations whose trailing period does not end a sentence.
ABBREVIATIONS = frozenset(
    """
    mr mrs ms dr prof sr jr st vs etc eg ie fig no approx dept est al inc ltd co
    corp jan feb mar apr jun jul aug sep sept oct nov dec
    e.g i.e u.s u.k a.m p.m ph.d
    """.split()
)

_BOUNDARY_RE = re.compile(r"[.!?\u2026]+[\)\]\"'\u201d\u2019]*")


def match_case(source: str, replacement: str) -> str:
    """Return ``replacement`` styled like ``source`` (ALLCAPS, Capitalized, lower)."""
    if not replacement:
        return replacement
    if source.isupper() and len(source) > 1:
        return replacement.upper()
    if source[:1].isupper():
        return replacement[:1].upper() + replacement[1:]
    return replacement


def is_abbreviation(text: str, dot_index: int) -> bool:
    """True when the period at ``dot_index`` closes an abbreviation or an initial."""
    j = dot_index
    while j > 0 and (text[j - 1].isalpha() or text[j - 1] == "."):
        j -= 1
    token = text[j:dot_index].lower().strip(".")
    if not token:
        return False
    if token in ABBREVIATIONS:
        return True
    return len(token) == 1


def split_segments(text: str) -> list[tuple[int, int]]:
    """Partition ``text`` into contiguous sentence/line segments.

    The spans returned cover the whole text without overlap, so per-segment
    results can be cached and re-offset cheaply on the next keystroke.
    """
    n = len(text)
    if n == 0:
        return [(0, 0)]
    segments: list[tuple[int, int]] = []
    start = 0
    i = 0
    while i < n:
        ch = text[i]
        if ch == "\n":
            if i + 1 < n and text[i + 1] == "\n":
                segments.append((start, i + 1))
                start = i + 1
            i += 1
            continue
        if ch in ".!?\u2026":
            m = _BOUNDARY_RE.match(text, i)
            end = m.end() if m else i + 1
            if end < n and text[end] not in " \t\n":
                i = end
                continue
            k = end
            while k < n and text[k] in " \t\n":
                k += 1
            boundary = k >= n
            if not boundary:
                nxt = text[k]
                boundary = nxt.isupper() or nxt.isdigit() or nxt in "\"'\u201c\u2018(["
                if boundary and ch == "." and end - i == 1 and is_abbreviation(text, i):
                    boundary = False
            if boundary:
                segments.append((start, end))
                start = k
                i = k
                continue
            i = end
            continue
        i += 1
    if start < n:
        segments.append((start, n))
    if not segments:
        segments.append((0, n))
    return segments


def iter_words(text: str):
    """Yield ``(word, start, end)`` for every word-like token."""
    for m in WORD_RE.finditer(text):
        yield m.group(), m.start(), m.end()


def word_before(text: str, pos: int) -> str:
    """Lowercased word ending at or just before ``pos`` ('' if none)."""
    j = pos
    while j > 0 and not text[j - 1].isalnum():
        j -= 1
    k = j
    while j > 0 and (text[j - 1].isalnum() or text[j - 1] == "'"):
        j -= 1
    return text[j:k].lower()


def word_after(text: str, pos: int) -> str:
    """Lowercased word starting at or just after ``pos`` ('' if none)."""
    n = len(text)
    j = pos
    while j < n and not text[j].isalnum():
        j += 1
    k = j
    while k < n and (text[k].isalnum() or text[k] == "'"):
        k += 1
    return text[j:k].lower()
