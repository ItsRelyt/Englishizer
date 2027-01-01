"""Unit tests for the user dictionary file."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from englishizer_shell.dictionary import UserDictionary, normalize_word


class NormalizeWordTests(unittest.TestCase):
    def test_plain_word(self):
        self.assertEqual(normalize_word("recieve"), "recieve")

    def test_strips_surrounding_punctuation(self):
        self.assertEqual(normalize_word(" Teh, "), "Teh")

    def test_keeps_inner_apostrophe_and_hyphen(self):
        self.assertEqual(normalize_word("O'Brien"), "O'Brien")
        self.assertEqual(normalize_word("e-mail"), "e-mail")
        self.assertEqual(normalize_word("don’t"), "don’t")

    def test_rejects_multiword_and_empty(self):
        self.assertIsNone(normalize_word("in order to"))
        self.assertIsNone(normalize_word("   "))
        self.assertIsNone(normalize_word("..."))
        self.assertIsNone(normalize_word("1234"))


class UserDictionaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "dictionary.txt"
        self.dict = UserDictionary(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_file_starts_empty(self):
        self.assertEqual(self.dict.words, [])
        self.assertFalse(self.dict.contains("anything"))

    def test_add_persists_and_reloads(self):
        self.assertEqual(self.dict.add("Kubernetes"), "Kubernetes")
        self.assertTrue(self.path.exists())
        again = UserDictionary(self.path)
        self.assertTrue(again.contains("kubernetes"))
        self.assertEqual(again.words, ["Kubernetes"])

    def test_duplicates_ignored_case_insensitively(self):
        self.assertEqual(self.dict.add("kube"), "kube")
        self.assertEqual(self.dict.add("Kube"), "Kube")
        self.assertEqual(self.dict.words, ["kube"])
        self.assertEqual(len(self.path.read_text(encoding="utf-8").strip().splitlines()), 3)

    def test_multiword_span_rejected_and_file_untouched(self):
        self.assertIsNone(self.dict.add("in order to"))
        self.assertFalse(self.path.exists())

    def test_reads_existing_file_with_comments_and_inline_words(self):
        self.path.write_text("# mine\ncustomword\n# note\nother Word2\n", encoding="utf-8")
        d = UserDictionary(self.path)
        self.assertTrue(d.contains("customword"))
        self.assertTrue(d.contains("word2"))
        self.assertEqual(d.words, ["customword", "other", "Word2"])
        d.add("third")
        text = self.path.read_text(encoding="utf-8")
        self.assertIn("# mine", text)
        self.assertIn("third", text)

    def test_save_is_atomic_and_leaves_no_tmp(self):
        self.dict.add("alpha")
        names = sorted(p.name for p in Path(self.tmp.name).iterdir())
        self.assertEqual(names, ["dictionary.txt"])

    def test_ensure_exists_writes_header_only(self):
        self.dict.ensure_exists()
        d = UserDictionary(self.path)
        self.assertEqual(d.words, [])
        self.assertIn("#", self.path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
