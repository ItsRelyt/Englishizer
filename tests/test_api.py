"""API behaviour: offsets, ordering, incremental caching, user dictionary."""

import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from englishizer_core import Checker, Issue, check_text  # noqa: E402


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checker = Checker()

    def test_empty_text(self):
        self.assertEqual([], self.checker.check(""))

    def test_offsets_point_at_the_problem(self):
        text = "Their is a problem with the the build."
        issues = self.checker.check(text)
        spans = {i.rule_id: text[i.start:i.end] for i in issues}
        self.assertEqual("Their is", spans["THEIR_IS"])
        self.assertEqual("the the", spans["DOUBLE_WORD"])

    def test_issues_are_sorted_and_do_not_overlap(self):
        text = "i dont think its a good idea, its to late."
        issues = self.checker.check(text)
        self.assertTrue(issues)
        prev_end = -1
        for issue in issues:
            self.assertGreaterEqual(issue.start, prev_end)
            self.assertLess(issue.start, issue.end)
            prev_end = issue.end

    def test_replacement_removes_the_issue(self):
        text = "The the cat sat on a mat."
        issue = next(i for i in self.checker.check(text) if i.rule_id == "DOUBLE_WORD")
        fixed = text[:issue.start] + issue.replacements[0] + text[issue.end:]
        self.assertEqual("The cat sat on a mat.", fixed)

    def test_incremental_matches_full_check(self):
        base = "This is the first sentence. Their is a problem here. The last one is fine."
        edited = "This is the first sentence. Their is a problem here. The last one is fine now."
        expected = self.checker.check(base)
        self.checker.check(edited)
        self.assertEqual([i.to_dict() for i in expected],
                         [i.to_dict() for i in self.checker.check(base)])

    def test_typing_one_sentence_keeps_the_rest(self):
        doc = "\n".join(
            f"Sentence number {n} is perfectly fine and has no issues at all." for n in range(30)
        )
        self.checker.check(doc)
        cache_before = len(self.checker._cache)
        newer = doc[:-1] + " teh cat."
        issues = self.checker.check(newer)
        self.assertEqual(["SPELLING"], [i.rule_id for i in issues])
        self.assertGreaterEqual(len(self.checker._cache), cache_before)

    def test_user_dictionary(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
            fh.write("zorblax\n# a comment\nquuxify\n")
            path = fh.name
        try:
            checker = Checker(user_dictionary=path)
            self.assertEqual([], checker.check("The zorblax will quuxify the input."))
            self.assertTrue(Checker().check("The zorblax will quuxify the input."))
        finally:
            os.unlink(path)

    def test_can_reload_user_dictionary(self):
        checker = Checker()
        self.assertTrue(checker.check("The zorblax is here."))
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
            fh.write("zorblax\n")
            path = fh.name
        try:
            checker.set_user_dictionary(path)
            self.assertEqual([], checker.check("The zorblax is here."))
        finally:
            os.unlink(path)

    def test_disable_rules_and_categories(self):
        text = "I recieve teh mail."
        self.assertEqual({"SPELLING"}, {i.rule_id for i in self.checker.check(text)})
        quiet = Checker(categories=["grammar"])
        self.assertEqual([], quiet.check(text))

    def test_issue_is_immutable_and_serialisable(self):
        issue = self.checker.check("Their is a bug.")[0]
        self.assertIsInstance(issue, Issue)
        with self.assertRaises(Exception):
            issue.start = 5
        self.assertEqual({"start", "end", "rule_id", "category", "message", "replacements", "severity"},
                         set(issue.to_dict()))

    def test_module_level_helper(self):
        issues = check_text("The the cat.")
        self.assertTrue(any(i.rule_id == "DOUBLE_WORD" for i in issues))

    def test_unicode_and_code_do_not_crash(self):
        samples = [
            "",
            "   \n\n\t  ",
            "Ünïcode tëxt with émphasis.",
            "def f(x):\n    return x + 1\n",
            "E = mc^2 and CO2 levels rise 3.5%.",
            "http://example.com/path?a=1&b=2",
            "\u201cCurly quotes,\u201d she said.",
        ]
        for text in samples:
            with self.subTest(text=text):
                self.checker.check(text)

    def test_no_issue_spans_out_of_bounds(self):
        text = "a b c. Their is one.  Two  spaces."
        for issue in self.checker.check(text):
            self.assertGreaterEqual(issue.start, 0)
            self.assertLessEqual(issue.end, len(text))
            self.assertLess(issue.start, issue.end)


if __name__ == "__main__":
    unittest.main()
