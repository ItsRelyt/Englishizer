"""Programmatic rule handlers.

Each handler takes ``(ctx, text, rule)`` for one segment (or the whole document
for document-scope rules) and returns a list of
``(start, end, message, replacements)`` tuples using offsets into ``text``.
Handlers are referenced from rule data files by name via ``"handler": "..."``.
"""

from __future__ import annotations

import re

from .text import WORD_RE, is_abbreviation, match_case

HANDLERS = {}


def handler(name):
    def register(fn):
        HANDLERS[name] = fn
        return fn

    return register


class Context:
    """Shared state a handler may consult."""

    def __init__(self, lexicon, user_words=frozenset()):
        self.lexicon = lexicon
        self.user_words = user_words


# --------------------------------------------------------------------------- #
# Spelling
# --------------------------------------------------------------------------- #

_LEADING_SKIP = " \t\n\r\"'\u201c\u201d\u2018\u2019([{*_>-"


def _known_inflection(word: str, words) -> bool:
    """Accept regular inflections of a dictionary word (spell-checker fallback)."""
    if word.endswith("s") and word[:-1] in words:
        return True
    if word.endswith("ies") and word[:-3] + "y" in words:
        return True
    if word.endswith("es") and word[:-2] in words:
        return True
    if word.endswith("ed"):
        if word[:-2] in words or word[:-1] in words:
            return True
        if word.endswith("ied") and word[:-3] + "y" in words:
            return True
        if len(word) > 3 and word[-3] == word[-4] and word[:-3] in words:
            return True
    if word.endswith("ing"):
        if word[:-3] in words or word[:-3] + "e" in words:
            return True
        if len(word) > 4 and word[-4] == word[-5] and word[:-4] in words:
            return True
    if word.endswith("ly") and word[:-2] in words:
        return True
    if word.endswith("er") and (word[:-2] in words or word[:-1] in words):
        return True
    if word.endswith("est") and (word[:-3] in words or word[:-2] in words):
        return True
    if word.endswith("ness") and word[:-4] in words:
        return True
    return False


@handler("spelling")
def h_spelling(ctx, text, rule):
    min_len = rule.options.get("min_length", 3)
    lex = ctx.lexicon
    words = lex.words
    user = ctx.user_words
    out = []
    for m in WORD_RE.finditer(text):
        raw = m.group()
        low = raw.lower().replace("\u2019", "'")
        if len(low) < min_len:
            continue
        if "'" in low:
            if low in _CONTRACTIONS or low in _PLURAL_POSSESSIVES:
                continue
            head = low.split("'", 1)[0]
            if head in words or head in user:
                continue
            # unknown contraction: report the head word if it looks misspelled
            if not low.endswith(("'s", "'t", "'re", "'ve", "'ll", "'d")):
                continue
            if low.endswith("'s") and (low[:-2] in words or low[:-2] in user):
                continue
            if raw[0].isupper():
                continue
            suggestions = lex.suggest(head)
            out.append((m.start(), m.end(), f"\"{raw}\" is not a known word.",
                        tuple(s + low[len(head):] for s in suggestions)))
            continue
        if low in words or low in user:
            continue
        if _known_inflection(low, words):
            continue
        if raw.isupper() and len(raw) > 1:
            continue
        if any(c.isupper() for c in raw[1:]):
            continue
        start = m.start()
        initial = True
        j = start
        while j > 0 and text[j - 1] in _LEADING_SKIP:
            j -= 1
        initial = j == 0
        if raw[0].isupper() and not initial:
            continue  # likely a proper noun
        suggestions = lex.suggest(low)
        if raw[0].isupper():
            if not suggestions:
                continue
            suggestions = [match_case(raw, s) for s in suggestions]
        if not suggestions:
            message = f"\"{raw}\" is not a known word."
        else:
            message = f"\"{raw}\" looks misspelled. Did you mean \"{suggestions[0]}\"?"
        out.append((start, m.end(), message, tuple(suggestions)))
    return out


_CONTRACTIONS = frozenset(
    """
    don't doesn't didn't isn't aren't wasn't weren't can't cannot won't wouldn't
    couldn't shouldn't mustn't needn't shan't mightn't haven't hasn't hadn't
    i'm i've i'll i'd you're you've you'll you'd he's he'll he'd she's she'll
    she'd it's it'll it'd we're we've we'll we'd they're they've they'll they'd
    that's there's here's what's who's let's who've who'll who'd
    """.split()
)

_PLURAL_POSSESSIVES = frozenset(
    "boys' girls' dogs' cats' kids' students' teachers' parents' friends' days' years' "
    "weeks' months' hours' minutes' companies' countries' cities' people's children's "
    "men's women's its".split()
)


# --------------------------------------------------------------------------- #
# Capitalization
# --------------------------------------------------------------------------- #

_SENTENCE_START_RE = re.compile(r"([.!?\u2026])([\"'\u201d\u2019)\]]*)(\s+)")
_LIST_MARKERS = "-*+>\u2022#"
_OPEN_QUOTES = "\"'\u201c\u2018([{*_"


@handler("sentence_case")
def h_sentence_case(ctx, text, rule):
    out = []
    n = len(text)
    starts = [0]
    for m in _SENTENCE_START_RE.finditer(text):
        pos = m.start(1)
        if m.group(2):
            continue  # sentence ends inside a quotation; a speech tag may follow
        if m.group(1) == "." and is_abbreviation(text, pos):
            continue
        if pos > 0 and text[pos - 1].isdigit():
            continue
        if pos > 0 and text[pos - 1] in ". \t":
            continue
        starts.append(m.end())
    for st in starts:
        i = st
        while i < n and text[i] in " \t":
            i += 1
        if i >= n:
            continue
        if text[i] in _LIST_MARKERS or text[i].isdigit():
            continue
        while i < n and text[i] in _OPEN_QUOTES:
            i += 1
        if i >= n:
            continue
        ch = text[i]
        if not ch.isalpha() or not ch.islower():
            continue
        m = WORD_RE.match(text, i)
        if not m:
            continue
        word = m.group()
        if len(word) == 1 and word != "a":
            continue
        if word in _LOWERCASE_OK:
            continue
        out.append((i, i + 1, "The sentence should start with a capital letter.", (ch.upper(),)))
    return out


_LOWERCASE_OK = frozenset({"e.g", "i.e", "eg", "ie", "etc"})


# --------------------------------------------------------------------------- #
# Punctuation spacing
# --------------------------------------------------------------------------- #

_PUNCT_BEFORE_RE = re.compile(r"[ \t]+([,;:!?]|\.(?![ \t]*\.))")


@handler("punct_space_before")
def h_punct_space_before(ctx, text, rule):
    out = []
    for m in _PUNCT_BEFORE_RE.finditer(text):
        p = m.group(1)
        start = m.start(1)
        before = text[m.start() - 1] if m.start() > 0 else ""
        if p == "." and (before == "." or (start > 0 and text[start - 1] in ".\"'(")):
            continue
        if before in ".,;:!?" and p == before:
            continue
        out.append((m.start(), m.end(), f"Remove the space before \"{p}\".", (p,)))
    return out


_TLDS = frozenset(
    "com org net edu gov io co uk us ca de fr au ai app dev info me tv ly "
    "py txt md js ts json html css exe bat sh csv pdf png jpg gif zip yml yaml "
    "toml lock log xml ini cfg dll ipynb rs go rb java cpp".split()
)
_MISSING_SPACE_RE = re.compile(r"([,;:!?])([A-Za-z])|(\.)([A-Za-z])(?!\.)")
_SENTENCE_ABBREV_BEFORE = frozenset("mr mrs ms dr st jr sr prof vs etc inc ltd co".split())
_SMILEY = frozenset("DPpOo")


@handler("missing_space_after_punct")
def h_missing_space_after_punct(ctx, text, rule):
    out = []
    for m in _MISSING_SPACE_RE.finditer(text):
        if m.group(1):
            p = m.group(1)
            nxt = m.group(2)
            prev = text[m.start() - 1] if m.start() > 0 else ""
            if p == ":" and (nxt in _SMILEY or prev.isdigit()):
                continue
            if p == ";" and False:
                continue
        else:
            p = m.group(3)
            nxt = m.group(4)
            prev = text[m.start() - 1] if m.start() > 0 else ""
            if prev.isdigit():
                continue
            k = m.end(4)
            while k < len(text) and text[k].isalpha():
                k += 1
            tail = text[m.start(4):k].lower()
            if tail in _TLDS:
                continue
            j = m.start()
            while j > 0 and (text[j - 1].isalpha() or text[j - 1] == "."):
                j -= 1
            prev_word = text[j:m.start()].lower().strip(".")
            if prev_word in _SENTENCE_ABBREV_BEFORE:
                continue
        out.append((m.start(), m.end(), f"Add a space after \"{p}\".", (p + " ",)))
    return out


# --------------------------------------------------------------------------- #
# Repeated punctuation
# --------------------------------------------------------------------------- #

_REPEAT_EXCL_RE = re.compile(r"([!?])\1+")
_REPEAT_SOFT_RE = re.compile(r"([,;:])\1+")
_TWO_DOTS_RE = re.compile(r"(?<!\.)\.\.(?!\.)")


@handler("repeated_punctuation")
def h_repeated_punctuation(ctx, text, rule):
    out = []
    for m in _REPEAT_EXCL_RE.finditer(text):
        out.append((m.start(), m.end(), f"Use a single \"{m.group(1)}\".", (m.group(1),)))
    for m in _REPEAT_SOFT_RE.finditer(text):
        out.append((m.start(), m.end(), f"Use a single \"{m.group(1)}\".", (m.group(1),)))
    for m in _TWO_DOTS_RE.finditer(text):
        out.append((m.start(), m.end(), "Use one period, or three for an ellipsis.", (".",)))
    return out


# --------------------------------------------------------------------------- #
# Articles
# --------------------------------------------------------------------------- #

_A_RE = re.compile(r"\b([Aa]n?)[ \t]+([A-Za-z][A-Za-z'-]*)")
_AN_EXCEPTIONS = frozenset(
    "hour hours hourly honest honestly honesty honor honour honors honours honorable "
    "honourable honorably honourably honorary heir heiress heirloom herb herbs".split()
)
_A_EXCEPTIONS = frozenset(
    "user users unique uniquely united university universities universal universally "
    "unit units union unions uniform uniforms uniformed unusual unusually use used "
    "useful useless usage utility utilities europe european one once ubiquitous "
    "ukulele eulogy euphemism ewe".split()
)
_A_PREFIXES = ("uni", "usu", "use", "usi", "usa", "ute", "uti", "uto", "ubu", "ure",
               "uri", "uro", "eu", "ewe")


def _needs_an(word: str) -> bool | None:
    if not word or word[0].isdigit():
        return None
    if len(word) > 1 and word.isupper():
        return None
    head = word.split("-", 1)[0].lower()
    if head in _AN_EXCEPTIONS:
        return True
    if head in _A_EXCEPTIONS or head.startswith(_A_PREFIXES):
        return False
    return head[:1] in "aeiou"


@handler("article_an")
def h_article_an(ctx, text, rule):
    out = []
    for m in _A_RE.finditer(text):
        article, word = m.group(1), m.group(2)
        need_an = _needs_an(word)
        if need_an is None:
            continue
        want = "an" if need_an else "a"
        if article.lower() == want:
            continue
        repl = match_case(article, want)
        out.append((m.start(1), m.end(1),
                    f"Use \"{repl}\" before \"{word}\".", (repl,)))
    return out


_SINGULAR_PROTECTED = frozenset(
    """
    series species news means physics mathematics economics politics ethics statistics
    athletics gymnastics linguistics robotics aerobics billiards headquarters lens bus
    glass class grass mass pass gas boss loss cross dress press stress plus minus status
    focus campus virus bonus census syllabus analysis basis crisis thesis hypothesis
    synthesis diagnosis emphasis oasis axis canvas atlas christmas always perhaps towards
    upwards downwards afterwards besides whereas thus us yes this his its has was is as
    does goes graphics savings sales customs sports honors honours singles doubles arms
    goods clothes works arts sciences communications human resources outskirts premises
    belongings earnings riches surroundings whereabouts measles diabetes summons mews
    gallows alias less
    """.split()
)

_ARTICLE_PLURAL_RE = re.compile(r"\b([Aa]n?)[ \t]+([a-z]{3,}s)\b(?![-'\u2019])")


def _singular_form(word: str, words) -> str | None:
    if word in _SINGULAR_PROTECTED:
        return None
    if word.endswith("ies") and len(word) > 4:
        cand = word[:-3] + "y"
        if cand in words:
            return cand
    if word.endswith(("ses", "xes", "zes", "ches", "shes")) and word[:-2] in words:
        return word[:-2]
    if word.endswith("s") and word[:-1] in words:
        return word[:-1]
    return None


@handler("article_plural")
def h_article_plural(ctx, text, rule):
    out = []
    words = ctx.lexicon.words
    rank = ctx.lexicon.rank
    for m in _ARTICLE_PLURAL_RE.finditer(text):
        article, word = m.group(1), m.group(2)
        if word not in words:
            continue
        singular = _singular_form(word, words)
        if not singular:
            continue
        if rank.get(singular, 10 ** 9) > 9000:
            continue
        out.append((m.start(2), m.end(2),
                    f"\"{word}\" is plural; use \"{singular}\" after \"{article}\".",
                    (singular,)))
    return out


# --------------------------------------------------------------------------- #
# Possessives
# --------------------------------------------------------------------------- #

_PLURAL_POSS_S_RE = re.compile(r"\b([a-z]{3,}s)'s\b")
_PLURAL_POSS_VERB_RE = re.compile(
    r"\b([a-z]{3,})'s[ \t]+(are|were|have|can|could|will|would|should|don't|do|come|go|"
    r"like|need|want|make|take|look|seem|appear|run|play|live|work|get|keep)\b"
)


@handler("plural_possessive_s")
def h_plural_possessive_s(ctx, text, rule):
    out = []
    words = ctx.lexicon.words
    for m in _PLURAL_POSS_S_RE.finditer(text):
        word = m.group(1)
        if word in _SINGULAR_PROTECTED or word.endswith("ss"):
            continue
        if word in words and _singular_form(word, words):
            out.append((m.start(), m.end(),
                        f"Plural possessives take a bare apostrophe: \"{word}'\".", (word + "'",)))
    return out


_IRREGULAR_PLURALS = frozenset("women men children people teeth feet mice".split())


@handler("plural_possessive_verb")
def h_plural_possessive_verb(ctx, text, rule):
    out = []
    words = ctx.lexicon.words
    for m in _PLURAL_POSS_VERB_RE.finditer(text):
        word = m.group(1)
        plural = word + "s"
        if plural in _SINGULAR_PROTECTED or word in _SINGULAR_PROTECTED:
            continue
        if word in _IRREGULAR_PLURALS:
            continue
        if word in words and plural in words and _singular_form(plural, words):
            out.append((m.start(), m.end(1),
                        f"\"{word}'s\" is possessive; use \"{plural}\" with \"{m.group(2)}\".",
                        (plural,)))
    return out


# --------------------------------------------------------------------------- #
# Quote/apostrophe style consistency (document scope)
# --------------------------------------------------------------------------- #

_STRAIGHT_APOS_RE = re.compile(r"(?<=[A-Za-z])'(?=[A-Za-z])")
_CURLY_APOS_RE = re.compile(r"(?<=[A-Za-z])\u2019(?=[A-Za-z])")


@handler("quote_style")
def h_quote_style(ctx, text, rule):
    straight = [m.start() for m in _STRAIGHT_APOS_RE.finditer(text)]
    curly = [m.start() for m in _CURLY_APOS_RE.finditer(text)]
    if not straight or not curly:
        return []
    out = []
    if len(curly) > len(straight):
        msg = "Mixed apostrophe styles: this text uses curly apostrophes, so use \u2019 here."
        for pos in straight:
            out.append((pos, pos + 1, msg, ("\u2019",)))
    else:
        msg = "Mixed apostrophe styles: this text uses straight apostrophes, so use ' here."
        for pos in curly:
            out.append((pos, pos + 1, msg, ("'",)))
    return out
