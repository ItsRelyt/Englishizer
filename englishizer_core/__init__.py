"""englishizer_core: a zero-AI, fully local, fast writing checker.

Usage::

    from englishizer_core import Checker

    checker = Checker(user_dictionary="my-words.txt")
    for issue in checker.check(text):
        print(issue.start, issue.end, issue.rule_id, issue.message, issue.replacements)

The engine is surface-agnostic: text in, issues out. It has no network, model
or disk side effects; nothing typed by the user leaves the process.
"""

from .engine import Checker
from .lexicon import Lexicon, get_default_lexicon, load_word_file
from .model import CATEGORIES, Issue
from .rulefile import Rule, load_rules

__all__ = [
    "Checker",
    "Issue",
    "CATEGORIES",
    "Rule",
    "Lexicon",
    "load_rules",
    "load_word_file",
    "get_default_lexicon",
    "check_text",
]

__version__ = "0.1.0"

_default_checker = None


def check_text(text: str, user_dictionary=None, **kwargs) -> list[Issue]:
    """Convenience wrapper around a shared :class:`Checker` instance."""
    global _default_checker
    if user_dictionary is not None or kwargs:
        return Checker(user_dictionary=user_dictionary, **kwargs).check(text)
    if _default_checker is None:
        _default_checker = Checker()
    return _default_checker.check(text)
