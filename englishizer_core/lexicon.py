"""Bundled lexicon, user dictionary loading and spelling suggestions."""

from __future__ import annotations

import gzip
import os

_DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
_ALPHABET = "abcdefghijklmnopqrstuvwxyz'"

_default_lexicon = None


class Lexicon:
    """A word list plus a frequency ranking used to order suggestions."""

    def __init__(self, words, ranked=()):
        self.words = frozenset(words)
        self.rank = {w: i for i, w in enumerate(ranked) if w in self.words}
        self._rank_cap = len(self.rank) + 10000

    def __contains__(self, word: str) -> bool:
        return word in self.words

    def __len__(self) -> int:
        return len(self.words)

    def known(self, word: str) -> bool:
        return word in self.words

    def suggest(self, word: str, limit: int = 3) -> list[str]:
        """Return up to ``limit`` dictionary words closest to ``word``."""
        word = word.lower()
        cands = self._known_edits1(word)
        if not cands:
            for e1 in _edits1(word):
                cands.update(self._known_edits1(e1))
                if len(cands) >= 40:
                    break
        if not cands:
            return []
        cap = self._rank_cap
        return sorted(cands, key=lambda w: (self.rank.get(w, cap), len(w), w))[:limit]

    def _known_edits1(self, word: str) -> set:
        words = self.words
        return {e for e in _edits1(word) if e in words}

    def correction(self, word: str) -> str | None:
        s = self.suggest(word, 1)
        return s[0] if s else None


def _edits1(word: str) -> set:
    splits = [(word[:i], word[i:]) for i in range(len(word) + 1)]
    deletes = [a + b[1:] for a, b in splits if b]
    transposes = [a + b[1] + b[0] + b[2:] for a, b in splits if len(b) > 1]
    replaces = [a + c + b[1:] for a, b in splits if b for c in _ALPHABET]
    inserts = [a + c + b for a, b in splits for c in _ALPHABET]
    return set(deletes + transposes + replaces + inserts)


def load_bundled_lexicon() -> Lexicon:
    with gzip.open(os.path.join(_DATA_DIR, "words.txt.gz"), "rt", encoding="utf-8") as fh:
        words = set(fh.read().split("\n"))
    extra_path = os.path.join(_DATA_DIR, "extra_words.txt")
    if os.path.exists(extra_path):
        with open(extra_path, encoding="utf-8") as fh:
            for line in fh:
                line = line.split("#", 1)[0].strip()
                if line:
                    words.update(w.lower() for w in line.split())
    ranked_path = os.path.join(_DATA_DIR, "frequency.txt")
    ranked = []
    if os.path.exists(ranked_path):
        with open(ranked_path, encoding="utf-8") as fh:
            ranked = fh.read().split("\n")
    return Lexicon(words, ranked)


def get_default_lexicon() -> Lexicon:
    global _default_lexicon
    if _default_lexicon is None:
        _default_lexicon = load_bundled_lexicon()
    return _default_lexicon


def load_word_file(path) -> frozenset:
    """Load a user dictionary: one word per line, '#' starts a comment."""
    if not path:
        return frozenset()
    if not os.path.exists(path):
        return frozenset()
    words = set()
    with open(path, encoding="utf-8-sig") as fh:
        for line in fh:
            word = line.split("#", 1)[0].strip().lower()
            if word:
                words.add(word)
    return frozenset(words)
