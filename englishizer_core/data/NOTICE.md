# Data provenance

* `words.txt.gz` — derived from `dwyl/english-words` (`words_alpha.txt`), released
  into the public domain (Unlicense), plus the word list from
  `first20hours/google-10000-english` (public domain). Words were lowercased,
  restricted to ASCII letters, and merged.
* `frequency.txt` — `first20hours/google-10000-english-usa.txt`, ordered most
  frequent first. Used only to rank spelling suggestions.
* `extra_words.txt` — written for this project: British/Commonwealth spellings
  and common modern technical words. Extend freely.

None of these files are modified at runtime.
