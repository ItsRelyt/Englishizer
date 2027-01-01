"""Rule loading and compilation from the JSON rule data files."""

from __future__ import annotations

import json
import os
import re

from .handlers import HANDLERS
from .model import CATEGORIES, SEVERITIES

RULES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rules")

_DEFAULT_PRIORITY = {"grammar": 60, "punctuation": 50, "style": 30, "spelling": 20}
_FLAG_MAP = {"i": re.IGNORECASE, "m": re.MULTILINE, "s": re.DOTALL, "x": re.VERBOSE}


class Rule:
    __slots__ = (
        "id", "category", "severity", "priority", "description", "message",
        "pattern", "replace", "case", "handler", "options", "trigger", "scope",
        "skip_if_group_in", "skip_if_preceded_by", "skip_if_followed_by",
        "translate", "examples", "source",
    )

    def __init__(self, data, source):
        self.source = source
        self.id = data["id"]
        self.category = data["category"]
        self.severity = data.get("severity", "warning")
        self.priority = data.get("priority", _DEFAULT_PRIORITY.get(self.category, 40))
        self.description = data.get("description", "")
        self.message = data.get("message")
        self.replace = data.get("replace")
        self.case = data.get("case", "preserve")
        self.handler = data.get("handler")
        self.options = data.get("options", {})
        self.trigger = tuple(t.lower() for t in data.get("trigger", ())) or None
        self.scope = data.get("scope", "segment")
        self.skip_if_group_in = {
            k: frozenset(v.lower() for v in vals)
            for k, vals in data.get("skip_if_group_in", {}).items()
        }
        self.skip_if_preceded_by = frozenset(w.lower() for w in data.get("skip_if_preceded_by", ()))
        self.skip_if_followed_by = frozenset(w.lower() for w in data.get("skip_if_followed_by", ()))
        self.translate = {
            k: {kk.lower(): vv for kk, vv in vals.items()}
            for k, vals in data.get("translate", {}).items()
        }
        self.examples = data.get("examples", {})
        self.pattern = None

        if self.category not in CATEGORIES:
            raise ValueError(f"rule {self.id}: unknown category {self.category!r}")
        if self.severity not in SEVERITIES:
            raise ValueError(f"rule {self.id}: unknown severity {self.severity!r}")
        if self.scope not in ("segment", "document"):
            raise ValueError(f"rule {self.id}: unknown scope {self.scope!r}")
        if "pattern" in data:
            flags = 0
            for ch in data.get("flags", ""):
                flags |= _FLAG_MAP[ch]
            try:
                self.pattern = re.compile(data["pattern"], flags)
            except re.error as exc:
                raise ValueError(f"rule {self.id}: bad pattern: {exc}") from exc
            if self.message is None:
                raise ValueError(f"rule {self.id}: pattern rules need a message")
        elif self.handler:
            if self.handler not in HANDLERS:
                raise ValueError(f"rule {self.id}: unknown handler {self.handler!r}")
        else:
            raise ValueError(f"rule {self.id}: needs a pattern or a handler")
        if not self.examples.get("positive") or not self.examples.get("negative"):
            raise ValueError(f"rule {self.id}: needs positive and negative examples")


def load_rules(rules_dir: str | None = None) -> list[Rule]:
    directory = rules_dir or RULES_DIR
    rules: list[Rule] = []
    seen: set[str] = set()
    for name in sorted(os.listdir(directory)):
        if not name.endswith(".json"):
            continue
        with open(os.path.join(directory, name), encoding="utf-8") as fh:
            data = json.load(fh)
        for entry in data.get("rules", []):
            rule = Rule(entry, name)
            if rule.id in seen:
                raise ValueError(f"duplicate rule id {rule.id}")
            seen.add(rule.id)
            rules.append(rule)
    rules.sort(key=lambda r: (-r.priority, r.id))
    return rules
