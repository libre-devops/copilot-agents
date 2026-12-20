"""The Azure operations list and wildcard matching, shared by check_role.py and find_operations.py.

Permission strings are case-insensitive, and a wildcard (`*`) matches everything that fits the
string around it, across slashes (custom-roles.md and role-definitions.md in the Azure RBAC
documentation). Standard library only.
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

REFS = Path(__file__).resolve().parent.parent / "references"
PLANES = ("control", "data")


class Operations:
    def __init__(self, refs: Path = REFS) -> None:
        self.rows: dict[str, dict[str, tuple[str, str]]] = {"control": {}, "data": {}}
        self.by_provider: dict[str, dict[str, list[str]]] = {"control": {}, "data": {}}
        with (refs / "operations.csv").open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                key = row["operation"].lower()
                plane = row["plane"]
                self.rows[plane][key] = (row["operation"], row["description"])
                provider = key.split("/", 1)[0]
                self.by_provider[plane].setdefault(provider, []).append(key)
        self.source = json.loads((refs / "operations-source.json").read_text(encoding="utf-8"))
        self.providers = set(self.by_provider["control"]) | set(self.by_provider["data"])

    def exists(self, operation: str, plane: str) -> bool:
        return operation.lower() in self.rows[plane]

    def published(self, operation: str, plane: str) -> str:
        return self.rows[plane][operation.lower()][0]

    def description(self, operation: str, plane: str) -> str:
        return self.rows[plane][operation.lower()][1]

    def expand(self, pattern: str, plane: str) -> list[str]:
        """Lower-case keys of every operation in the plane that the pattern grants."""
        text = pattern.strip().lower()
        if "*" not in text:
            return [text] if text in self.rows[plane] else []
        regex = compile_pattern(text)
        provider = text.split("/", 1)[0]
        if "*" in provider:
            candidates = self.rows[plane].keys()
        else:
            candidates = self.by_provider[plane].get(provider, [])
        return [key for key in candidates if regex.match(key)]


def compile_pattern(pattern: str) -> re.Pattern:
    parts = [re.escape(part) for part in pattern.lower().split("*")]
    return re.compile("^" + ".*".join(parts) + "$")
