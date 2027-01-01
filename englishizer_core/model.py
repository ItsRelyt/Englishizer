"""Core data types shared by the checker engine."""

from __future__ import annotations

from dataclasses import dataclass

CATEGORIES = frozenset({"spelling", "grammar", "punctuation", "style"})
SEVERITIES = frozenset({"error", "warning", "hint"})


@dataclass(frozen=True)
class Issue:
    """One problem found in a piece of text.

    ``start``/``end`` are character offsets into the text that was checked.
    ``replacements`` holds candidate replacement strings for ``text[start:end]``
    (best first); an empty tuple means "no automatic fix".
    """

    start: int
    end: int
    rule_id: str
    category: str
    message: str
    replacements: tuple[str, ...] = ()
    severity: str = "warning"

    @property
    def suggestion(self) -> str | None:
        return self.replacements[0] if self.replacements else None

    def to_dict(self) -> dict:
        return {
            "start": self.start,
            "end": self.end,
            "rule_id": self.rule_id,
            "category": self.category,
            "message": self.message,
            "replacements": list(self.replacements),
            "severity": self.severity,
        }
