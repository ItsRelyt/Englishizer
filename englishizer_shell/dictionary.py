"""The user dictionary: a plain text file, one word per line, ``#`` for comments.

Words added from the card are written here immediately and the checker reloads
them, so a name or a piece of jargon is never offered again.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

HEADER = (
    "# Englishizer user dictionary\n"
    "# One word per line. Words here are never flagged as misspelled.\n"
)

_TRIM = " \t\r\n.,;:!?\"'()[]{}<>"
_TOKEN = re.compile(r"[A-Za-z][A-Za-z'’\-]*")


def normalize_word(text: str) -> str | None:
    """The single word to store for an issue span, or None if the span is not one word."""
    word = text.strip(_TRIM)
    if not word or any(ch.isspace() for ch in word):
        return None
    match = _TOKEN.fullmatch(word)
    if not match:
        return None
    return word


class UserDictionary:
    def __init__(self, path: str | os.PathLike):
        self.path = Path(path)
        self._header: list[str] = []
        self.words: list[str] = []
        self._keys: set[str] = set()
        self.reload()

    # ------------------------------------------------------------------ file

    def reload(self) -> None:
        self._header, self.words, self._keys = [], [], set()
        try:
            raw = self.path.read_text(encoding="utf-8")
        except OSError:
            return
        for line in raw.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith("#"):
                if not self.words:
                    self._header.append(line)
                continue
            for word in stripped.split():
                self._remember(word)

    def ensure_exists(self) -> None:
        if not self.path.exists():
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(HEADER, encoding="utf-8")

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        header = self._header or HEADER.rstrip("\n").splitlines()
        body = "\n".join(header)
        if self.words:
            body += "\n" + "\n".join(self.words)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(body.rstrip("\n") + "\n", encoding="utf-8")
        os.replace(tmp, self.path)

    # ------------------------------------------------------------- in-memory

    @staticmethod
    def _key(word: str) -> str:
        return word.strip(_TRIM).lower()

    def _remember(self, word: str) -> bool:
        key = self._key(word)
        if not key or key in self._keys:
            return False
        self._keys.add(key)
        self.words.append(word)
        return True

    def contains(self, word: str) -> bool:
        return self._key(word) in self._keys

    def add(self, text: str) -> str | None:
        """Add the single word in ``text``; returns the stored word or None."""
        word = normalize_word(text)
        if word is None:
            return None
        if self._remember(word):
            self.save()
        return word
