"""Clean-prose guard: real-world prose must produce zero issues."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from englishizer_core import Checker  # noqa: E402

CORPUS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "corpus")


class CleanProseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checker = Checker()
        cls.files = sorted(f for f in os.listdir(CORPUS_DIR) if f.endswith(".txt"))

    def test_corpus_present(self):
        self.assertGreaterEqual(len(self.files), 3)

    def test_clean_prose_has_no_issues(self):
        for name in self.files:
            path = os.path.join(CORPUS_DIR, name)
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            with self.subTest(file=name):
                issues = self.checker.check(text)
                detail = "\n".join(
                    f"  {i.rule_id} [{text[i.start:i.end]!r}] {i.message}" for i in issues
                )
                self.assertEqual([], [i.to_dict() for i in issues],
                                 f"{name} produced issues:\n{detail}")

    def test_word_count(self):
        total = 0
        for name in self.files:
            with open(os.path.join(CORPUS_DIR, name), encoding="utf-8") as fh:
                total += len(fh.read().split())
        self.assertGreater(total, 400)


if __name__ == "__main__":
    unittest.main()
