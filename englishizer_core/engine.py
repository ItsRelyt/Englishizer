"""The checker: runs compiled rules over sentence segments with caching."""

from __future__ import annotations

from .handlers import HANDLERS, Context
from .lexicon import get_default_lexicon, load_word_file
from .model import Issue
from .rulefile import load_rules
from .text import match_case, split_segments, word_after, word_before

_CACHE_LIMIT = 4096


class _Groups(dict):
    def __missing__(self, key):
        return ""


def _fmt(template: str | None, groups: dict) -> str:
    if not template:
        return ""
    if "{" not in template:
        return template
    return template.format_map(_Groups(groups))


class Checker:
    """Text in, issues out.

    ``Checker`` is safe to share across calls: results are cached per sentence
    segment, so re-checking after a keystroke only re-runs the changed segment.
    """

    def __init__(self, user_dictionary=None, rules=None, lexicon=None,
                 disabled_rules=(), enabled_rules=None, categories=None):
        self.lexicon = lexicon or get_default_lexicon()
        self.user_words = load_word_file(user_dictionary)
        self._ctx = Context(self.lexicon, self.user_words)
        all_rules = rules if rules is not None else load_rules()
        if disabled_rules:
            disabled = set(disabled_rules)
            all_rules = [r for r in all_rules if r.id not in disabled]
        if enabled_rules is not None:
            enabled = set(enabled_rules)
            all_rules = [r for r in all_rules if r.id in enabled]
        if categories:
            cats = set(categories)
            all_rules = [r for r in all_rules if r.category in cats]
        self.rules = {r.id: r for r in all_rules}
        self.seg_rules = [r for r in all_rules if r.scope == "segment"]
        self.doc_rules = [r for r in all_rules if r.scope == "document"]
        self._cache: dict[str, tuple] = {}

    # ------------------------------------------------------------------ API

    def check(self, text: str) -> list[Issue]:
        """Return every issue in ``text``, ordered by position."""
        if not text:
            return []
        issues = []
        cache = self._cache
        for start, end in split_segments(text):
            segment = text[start:end]
            hits = cache.get(segment)
            if hits is None:
                hits = self._run_segment(segment)
                cache[segment] = hits
            for hit in hits:
                issues.append((start + hit[0], start + hit[1]) + hit[2:])
        if len(cache) > _CACHE_LIMIT:
            cache.clear()
        for rule in self.doc_rules:
            issues.extend(self._run_handler(rule, text, 0))
        return _resolve(issues)

    def check_fast(self, text: str) -> list[Issue]:
        """Alias of :meth:`check` kept for surfaces that re-check on every keystroke."""
        return self.check(text)

    def clear_cache(self) -> None:
        self._cache.clear()

    def set_user_dictionary(self, path) -> None:
        self.user_words = load_word_file(path)
        self._ctx = Context(self.lexicon, self.user_words)
        self.clear_cache()

    # -------------------------------------------------------------- internals

    def _run_segment(self, segment: str) -> tuple:
        out = []
        lower = segment.lower()
        extend = out.extend
        for rule in self.seg_rules:
            trigger = rule.trigger
            if trigger is not None:
                for t in trigger:
                    if t in lower:
                        break
                else:
                    continue
            if rule.pattern is not None:
                extend(self._run_pattern(rule, segment))
            else:
                extend(self._run_handler(rule, segment, 0))
        return tuple(_resolve(out, raw=True))

    def _run_handler(self, rule, text: str, offset: int) -> list:
        fn = HANDLERS[rule.handler]
        found = []
        for start, end, message, replacements in fn(self._ctx, text, rule):
            found.append((
                start + offset, end + offset, rule.id, rule.category, message,
                tuple(replacements), rule.severity, rule.priority,
            ))
        return found

    def _run_pattern(self, rule, text: str) -> list:
        found = []
        groups_in = rule.skip_if_group_in
        preceded = rule.skip_if_preceded_by
        followed = rule.skip_if_followed_by
        for m in rule.pattern.finditer(text):
            gd = m.groupdict()
            if groups_in:
                skip = False
                for name, values in groups_in.items():
                    value = gd.get(name)
                    if value is not None and value.lower() in values:
                        skip = True
                        break
                if skip:
                    continue
            if preceded and word_before(text, m.start()) in preceded:
                continue
            if followed and word_after(text, m.end()) in followed:
                continue
            if rule.translate:
                for name, mapping in rule.translate.items():
                    value = gd.get(name)
                    if value:
                        mapped = mapping.get(value.lower())
                        if mapped is not None:
                            gd = dict(gd)
                            gd[name] = match_case(value, mapped)
            message = _fmt(rule.message, gd)
            replacements: tuple = ()
            if rule.replace is not None:
                repl = _fmt(rule.replace, gd)
                if rule.case == "preserve":
                    repl = match_case(m.group(0), repl)
                replacements = (repl,)
            found.append((
                m.start(), m.end(), rule.id, rule.category, message,
                replacements, rule.severity, rule.priority,
            ))
        return found


def _resolve(hits, raw: bool = False):
    """Drop overlapping hits, preferring higher-priority then longer ones."""
    if not hits:
        return []
    hits = sorted(hits, key=lambda h: (h[0], -h[7], -(h[1] - h[0])))
    accepted = []
    last_end = -1
    for hit in hits:
        if hit[0] < last_end:
            continue
        accepted.append(hit)
        last_end = hit[1]
    accepted.sort(key=lambda h: (h[0], h[1]))
    if raw:
        return accepted
    return [
        Issue(h[0], h[1], h[2], h[3], h[4], h[5], h[6])
        for h in accepted
    ]
