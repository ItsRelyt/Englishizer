# englishizer_core

A zero-AI, fully local, dependency-free writing checker. Standard library only:
no models, no neural nets, no network, no downloads, no pip installs. Text goes
in, a list of issues comes out.

```python
from englishizer_core import Checker

checker = Checker(user_dictionary="C:/Users/me/englishizer-words.txt")
text = "Their is a problem with the the build."
for issue in checker.check(text):
    print(issue.start, issue.end, issue.rule_id, issue.category)
    print("  ", issue.message, "->", issue.replacements)
    # 0 8 THEIR_IS grammar
    #    Use "there" here; "their" is possessive. Try "is" with "there". -> ('There is',)
    # 24 31 DOUBLE_WORD grammar
    #    Repeated word "the". -> ('the',)
```

## Public interface

| Call | Meaning |
| --- | --- |
| `Checker(user_dictionary=None, rules=None, lexicon=None, disabled_rules=(), enabled_rules=None, categories=None)` | Build a checker. Rule patterns are compiled and the word list is loaded once, at construction. |
| `checker.check(text)` | Returns a `list[Issue]` sorted by position, non-overlapping. No side effects; nothing is written to disk or sent anywhere. |
| `checker.set_user_dictionary(path)` | Reload the user dictionary and drop the cache. |
| `checker.clear_cache()` | Drop the per-sentence result cache. |
| `check_text(text, user_dictionary=None)` | Convenience wrapper around a shared `Checker`. |

`Issue` is a frozen dataclass:

```
start, end        character offsets into the text that was checked
rule_id           stable identifier, e.g. "DOUBLE_WORD"
category          spelling | grammar | punctuation | style
message           human-readable explanation
replacements      tuple of replacement strings for text[start:end], best first
                  (empty tuple = no automatic fix)
severity          error | warning | hint
to_dict()         plain dict, ready for JSON
```

To apply a fix: `text[:i.start] + i.replacements[0] + text[i.end:]`.

## What it checks

76 rules in four data files under `rules/`:

* `mechanics.json` — double words, sentence-start capitalization, standalone
  "i", contractions like "i'm", space before punctuation, missing space after
  punctuation, repeated punctuation, `a`/`an`, `a` + plural noun, plural
  possessives (`dogs's`, `dog's are`), mixed straight/curly apostrophes, extra
  spaces.
* `confusables.json` — their/there/they're, your/you're, its/it's,
  affect/effect, then/than, loose/lose, to/too, accept/except,
  weather/whether, passed/past, advice/advise, apart/a part, everyday/every
  day, lead/led, who's/whose, used to. Each is guarded by tight context, so it
  only fires where the substitution is unambiguous.
* `grammar.json` — subject-verb agreement for pronouns (he don't, they was, he
  have, they has), modal + past tense (didn't went), perfect + past tense (has
  went), double comparatives (more better), missing apostrophes (dont, theyre),
  lets/let's, should of.
* `style.json` — wordiness and redundancy ("in order to", "due to the fact
  that", "end result", "reply back"), irregardless, anyways, alright, thru,
  gonna, a while. All `hint` severity.
* `spelling.json` — dictionary spell check with ranked suggestions, plus "alot".

## Speed

`python benchmarks/bench.py` measures three things on a ~1080-word document:
the full check, a keystroke at the end, and a keystroke in the middle.

On the development machine (Windows, Python 3.12) a quiet run gives:

```
startup (lexicon + rule compile): ~170 ms (one time)
full check of 1080 words       :  ~5 ms   (budget 16.7 ms = one 60 Hz frame)
keystroke re-check             :  ~1.0 ms (budget 3 ms)
```

The engine is designed around two ideas:

1. The text is split into sentence segments and each segment's result is cached
   by its text. A keystroke recomputes one segment and re-offsets the rest.
2. Rules are compiled once at construction and each rule carries a cheap
   literal prefilter (`trigger`), so the expensive regex only runs on text that
   can possibly match.

## Tests

```
python tests/run_tests.py
```

Plain `unittest`, no dependencies, works in a normal Windows console. The
suite covers:

* every rule's positive fixtures (must fire) and negative fixtures (must stay
  quiet);
* fix consistency: applying a rule's replacement makes that rule stop firing;
* a clean-prose corpus (`tests/corpus/*.txt`) that must produce **zero**
  issues;
* API behaviour: offsets, ordering, immutability, user dictionary, rule
  disabling, incremental caching.

## Adding a rule

Rules are data. Drop a new JSON file into `englishizer_core/rules/` (or add to
an existing one); it is picked up at the next `Checker()` construction. No
engine code changes.

```json
{
  "name": "my-rules",
  "rules": [
    {
      "id": "AMOUNT_OF_PEOPLE",
      "category": "grammar",
      "severity": "warning",
      "description": "amount of + countable noun",
      "pattern": "\\bamount\\s+(?P<w>of\\s+people)\\b",
      "flags": "i",
      "message": "Use \"number of\" with countable nouns.",
      "replace": "number of people",
      "trigger": ["amount"],
      "examples": {
        "positive": ["There was a large amount of people."],
        "negative": ["There was a large number of people.", "The amount of water was small."]
      }
    }
  ]
}
```

Rule keys:

| Key | Required | Meaning |
| --- | --- | --- |
| `id` | yes | Unique identifier, returned as `Issue.rule_id`. |
| `category` | yes | `spelling`, `grammar`, `punctuation` or `style`. |
| `severity` | no | `error` (default `warning`) — `error`, `warning`, `hint`. |
| `pattern` | one of | Python regex. Named groups are available in `message` and `replace` as `{name}`. |
| `handler` | one of | Name of a Python handler in `handlers.py` for rules that need code. |
| `flags` | no | Any of `i`, `m`, `s`, `x`. |
| `message` | yes (pattern) | Template; `{group}` is replaced with the matched group text. |
| `replace` | no | Replacement template. Omit for "no automatic fix". |
| `case` | no | `preserve` (default) copies the matched text's capitalization onto the replacement, or `none`. |
| `trigger` | no | List of lowercase literal substrings; the rule only runs when one is present. |
| `translate` | no | `{"group": {"from": "to"}}` rewrites a captured group before the message/replacement is built (used for verb forms: `went` -> `go`). |
| `skip_if_group_in` | no | `{"group": ["word", ...]}` skips matches whose group is a listed word (e.g. `that that`, `had had`). |
| `skip_if_preceded_by` / `skip_if_followed_by` | no | Word lists that suppress the rule in that context (e.g. "if he were" is fine). |
| `scope` | no | `segment` (default) runs per sentence; `document` runs once over the whole text. |
| `examples` | yes | `{"positive": [...], "negative": [...]}`. The test suite fails if a rule has no fixtures, if a positive does not fire, or if a negative does. |

`examples` is not documentation: the test runner enforces it.

Handlers (Python, in `handlers.py`, registered with `@handler("name")`) exist
for rules that need word lists or arithmetic: spelling suggestions, `a`/`an`,
`a` + plural, possessives, punctuation spacing, sentence-case detection, and
the document-level quote-style check. A new handler is a function
`(ctx, text, rule) -> [(start, end, message, replacements), ...]`.

## Word lists

* `data/words.txt.gz` — ~370k lowercase words, from the public-domain
  `dwyl/english-words` list (`words_alpha.txt`), plus the ~10k most frequent
  English words from `first20hours/google-10000-english`.
* `data/frequency.txt` — the frequency ranking, used to order suggestions (so
  a typo is corrected to the common word rather than a rare one).
* `data/extra_words.txt` — British/Commonwealth spellings and common modern
  technical words; plain text, one or more words per line, `#` for comments.
* User dictionary — any text file, one word per line, `#` for comments; passed
  as `Checker(user_dictionary=...)` (or `set_user_dictionary`).

The spelling rule also accepts regular inflections of known words
(`-s`, `-es`, `-ies`, `-ed`, `-ing`, `-ly`, `-er`, `-est`, `-ness`), skips
all-caps tokens, words with digits, camelCase tokens, and treats a capitalized
word in the middle of a sentence as a proper noun (never flagged).

## What it deliberately does not do

* No semantic judgement: it cannot tell you that a sentence is confused, or
  that a paragraph is better rewritten. It never rewrites.
* No full parsing: agreement rules cover the pronoun/verb and determiner/noun
  patterns listed above, not arbitrary subjects.
* No run-on, fragment, comma-splice or "which/that" checking — no rule found
  so far that was precise enough to fire without false positives on ordinary
  prose, so none ships.
* No subject-verb agreement across noun phrases ("the list of items are").
* Comments and negated quotes are still checked as plain text.

## Ownership / status

This package is the engine core only (`englishizer_core`). The Windows
desktop shell -- field reading, hotkeys, tray icon and the suggestion card --
lives in `englishizer_shell/`; it calls `Checker().check(text)` and renders the
returned `Issue` objects. See the repository README.
