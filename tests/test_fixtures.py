"""Fixture tests: every rule's positive examples must fire, negatives must not."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from englishizer_core import Checker, load_rules  # noqa: E402


class FixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checker = Checker()
        cls.rules = load_rules()

    def test_rules_have_unique_ids(self):
        ids = [r.id for r in self.rules]
        self.assertEqual(len(ids), len(set(ids)))

    def test_every_rule_has_positive_and_negative_examples(self):
        for rule in self.rules:
            with self.subTest(rule=rule.id):
                self.assertTrue(rule.examples.get("positive"), f"{rule.id} lacks positives")
                self.assertTrue(rule.examples.get("negative"), f"{rule.id} lacks negatives")

    def test_positive_examples_fire(self):
        for rule in self.rules:
            for text in rule.examples["positive"]:
                with self.subTest(rule=rule.id, text=text):
                    ids = {i.rule_id for i in self.checker.check(text)}
                    self.assertIn(rule.id, ids, f"{rule.id} did not fire on: {text!r}")

    def test_negative_examples_stay_quiet(self):
        for rule in self.rules:
            for text in rule.examples["negative"]:
                with self.subTest(rule=rule.id, text=text):
                    ids = {i.rule_id for i in self.checker.check(text)}
                    self.assertNotIn(rule.id, ids, f"{rule.id} fired wrongly on: {text!r}")

    def test_fixes_are_consistent(self):
        """Applying every fix from a rule must remove that rule's issues."""
        for rule in self.rules:
            for text in rule.examples["positive"]:
                with self.subTest(rule=rule.id, text=text):
                    issues = [i for i in self.checker.check(text)
                              if i.rule_id == rule.id and i.replacements]
                    if not issues:
                        continue
                    fixed = text
                    for issue in reversed(issues):
                        fixed = fixed[:issue.start] + issue.replacements[0] + fixed[issue.end:]
                    again = {i.rule_id for i in self.checker.check(fixed)}
                    self.assertNotIn(rule.id, again,
                                     f"fix for {rule.id} still fires on {fixed!r}")


if __name__ == "__main__":
    unittest.main()
