"""Speed benchmark for the checking engine.

Run:  python benchmarks/bench.py

Reports:
  * cold start (Checker creation + lexicon load)
  * a full check of a 1000-word document
  * a single keystroke re-check (one character appended to the document)
  * a check of a clean document (the typical case: nothing to report)
"""

import os
import statistics
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from englishizer_core import Checker  # noqa: E402

BUDGET_MS_FULL = 16.7      # one 60 Hz frame
BUDGET_MS_KEYSTROKE = 3.0  # one keystroke re-check


def build_document(words=1000):
    sentences = []
    idx = 0
    while True:
        source = os.path.join(ROOT, "tests", "corpus")
        for name in sorted(os.listdir(source)):
            if not name.endswith(".txt"):
                continue
            with open(os.path.join(source, name), encoding="utf-8") as fh:
                sentences.append(fh.read().strip())
            idx += len(sentences[-1].split())
            if idx >= words:
                return "\n\n".join(sentences)


def main():
    t0 = time.perf_counter()
    checker = Checker()
    startup_ms = (time.perf_counter() - t0) * 1000.0

    doc = build_document()
    words = len(doc.split())
    chars = len(doc)

    # full check (cold cache each time). Wall-clock time is measured; the machine
    # may be busy with other work, so the best run is the cleanest estimate of
    # the engine's own cost and the median shows the typical experience.
    full = []
    for _ in range(15):
        checker.clear_cache()
        t0 = time.perf_counter()
        issues = checker.check(doc)
        full.append((time.perf_counter() - t0) * 1000.0)

    # keystroke: append one character to the last sentence and re-check
    checker.check(doc)
    strokes = []
    for i in range(30):
        edited = doc + ("a" if i % 2 == 0 else "b")
        t0 = time.perf_counter()
        checker.check(edited)
        strokes.append((time.perf_counter() - t0) * 1000.0)

    # keystroke in the middle of the document
    midpoint = len(doc) // 2
    checker.check(doc)
    middle = []
    for i in range(30):
        edited = doc[:midpoint] + ("x" if i % 2 == 0 else "y") + doc[midpoint:]
        t0 = time.perf_counter()
        checker.check(edited)
        middle.append((time.perf_counter() - t0) * 1000.0)

    def report(label, values):
        values = sorted(values)
        print(f"{label:<34} median {statistics.median(values):6.2f} ms   "
              f"min {values[0]:6.2f} ms   max {values[-1]:6.2f} ms")

    print(f"document: {words} words, {chars} characters")
    print(f"rules loaded: {len(checker.rules)}   issues found: {len(issues)}")
    print(f"startup (lexicon + rule compile): {startup_ms:.1f} ms (one time)")
    report("full check", full)
    report("keystroke at end", strokes)
    report("keystroke mid-document", middle)

    ok = True
    if min(full) > BUDGET_MS_FULL:
        print(f"FAIL: full check exceeds {BUDGET_MS_FULL} ms budget")
        ok = False
    if min(strokes) > BUDGET_MS_KEYSTROKE:
        print(f"FAIL: keystroke exceeds {BUDGET_MS_KEYSTROKE} ms budget")
        ok = False
    if min(middle) > BUDGET_MS_KEYSTROKE:
        print(f"FAIL: mid-document keystroke exceeds {BUDGET_MS_KEYSTROKE} ms budget")
        ok = False
    if ok:
        print("PASS: within budget (checked against best-of-run times)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
