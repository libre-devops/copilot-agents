"""Check a test case file for a detection rule or a hunting query, before anyone runs it.

Reads the case format `ldo xdr detections test` and `ldo xdr hunts test` run (and the KQL test
files in copilot-agents, which add `inputs`), and checks its shape: every case named once, an
expectation each, rows given per table, at least one case that must fire and one lookalike that
must stay quiet, and no lookalike that is the behaviour itself. It does not run the query, and it
does not know the tables: the `kql-column-check` skill checks columns and value types.

Usage:
    python scripts/check_cases.py CASES.yaml [--kind rule|hunt] [--query QUERY.kql]

Prints FAIL, CHECK and INFO lines, then a Passes line. Exit 0 with no FAIL, 1 with any FAIL,
2 when the file cannot be read.

Every input is treated as hostile: files over 5 MB, nesting deeper than 64 levels and text that
does not decode are refused with a FAIL, and control characters in printed values are escaped.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inputs  # noqa: E402
from yamlish import YamlError, load  # noqa: E402

KINDS = {
    "rule": {"found": "alert", "nothing": "no_alert",
             "keys": ("name", "description", "expect", "count", "rows", "inputs")},
    "hunt": {"found": "rows", "nothing": "no_rows",
             "keys": ("name", "description", "expect", "count", "columns", "rows", "inputs")},
}
TABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*$")
OFFSET = re.compile(r"-(\d+|(\d+[dhms])+)$", re.IGNORECASE)
ISO = re.compile(r"\d{4}-\d{2}-\d{2}T\S+$")
TIME_COLUMNS = ("Timestamp", "TimeGenerated")
MAX_BYTES = inputs.MAX_BYTES
MAX_DEPTH = 64


def read_text(path) -> str:
    """A text file, or standard input for "-", read by the shared reader in inputs.py."""
    if str(path) == "-":
        return inputs.decode(sys.stdin.buffer.read(inputs.MAX_BYTES + 1))
    return inputs.read_text(Path(path))


def one_line(text: str) -> str:
    """`text` as one output line, escaped by the shared helper in inputs.py."""
    return inputs.line(text)


def too_deep(data, limit: int = MAX_DEPTH) -> bool:
    """True when mappings and lists nest deeper than `limit`."""
    stack = [(data, 1)]
    while stack:
        node, depth = stack.pop()
        if isinstance(node, (dict, list)):
            if depth > limit:
                return True
            stack.extend((child, depth + 1) for child in (node.values() if isinstance(node, dict) else node))
    return False


class Report:
    """Collects findings and prints them in a fixed order: FAIL, CHECK, INFO, then Passes."""

    def __init__(self) -> None:
        self.lines: dict[str, list[str]] = {"FAIL": [], "CHECK": [], "INFO": []}
        self.clean: list[str] = []

    def add(self, level: str, where: str, message: str) -> None:
        self.lines[level].append(one_line(f"{level} {where}: {message}"))

    def count(self) -> int:
        return len(self.lines["FAIL"]) + len(self.lines["CHECK"])

    def passed(self, name: str, before: int) -> None:
        """Record `name` as clean when no FAIL or CHECK was added since `before`."""
        if self.count() == before:
            self.clean.append(name)

    def emit(self) -> int:
        for level in ("FAIL", "CHECK", "INFO"):
            for line in self.lines[level]:
                print(line)
        print("Passes: " + (", ".join(self.clean) if self.clean else "none"))
        return 1 if self.lines["FAIL"] else 0


def read(path: str):
    text = read_text(path)
    data = json.loads(text) if path.endswith(".json") else load(text)
    if too_deep(data):
        raise ValueError(f"nested deeper than {MAX_DEPTH} levels")
    return data


def infer_kind(cases: list) -> str | None:
    """The kind the first case with a known expectation names."""
    for case in cases:
        if isinstance(case, dict):
            for kind, spec in KINDS.items():
                if case.get("expect") in (spec["found"], spec["nothing"]):
                    return kind
    return None


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, default=str)


def time_value(value) -> bool:
    if not isinstance(value, str):
        return False
    text = value.strip()
    return text == "now" or bool(OFFSET.match(text)) or bool(ISO.match(text))


def check_rows(case: dict, where: str, must_have_rows: bool, report: Report) -> None:
    rows = case.get("rows")
    if rows is None:
        report.add("FAIL", where, "no `rows`: give each table the case loads, even as []")
        return
    if not isinstance(rows, dict):
        report.add("FAIL", where, "`rows` must map each table name to a list of rows")
        return
    total = 0
    for table, table_rows in rows.items():
        if not isinstance(table, str) or not TABLE.match(table):
            report.add("FAIL", where, f"{table!r} is not a table name")
            continue
        if table_rows is None:
            table_rows = []
        if not isinstance(table_rows, list):
            report.add("FAIL", where, f"{table} must be a list of rows")
            continue
        for number, row in enumerate(table_rows, 1):
            if not isinstance(row, dict) or not row:
                report.add("FAIL", where, f"{table} row {number} must be a mapping of column "
                           "to value")
                continue
            total += 1
            for column in TIME_COLUMNS:
                if column in row and not time_value(row[column]):
                    report.add("FAIL", where, f"{table} row {number}: {column} is "
                               f"{row[column]!r}: write now, an offset back from now such as "
                               "-10m, -2h or -1h30m, or a time with its zone such as "
                               "2026-12-01T10:00:00Z")
    if must_have_rows and total == 0:
        report.add("FAIL", where, "a case that must find something loads no rows")


def check(data, kind: str | None, query: str | None, report: Report) -> None:
    before = report.count()
    if not isinstance(data, dict) or "cases" not in data:
        report.add("FAIL", "file", "the file must be a mapping with a `cases` list")
        return
    extra = sorted(str(k) for k in set(data) - {"cases"})
    if extra:
        report.add("FAIL", "file", f"unknown top-level keys {extra}: only `cases` belongs here")
    cases = data["cases"]
    if not isinstance(cases, list) or not cases:
        report.add("FAIL", "cases", "`cases` must be a list with at least one case")
        return
    report.passed("file shape", before)

    kind = kind or infer_kind(cases)
    if kind is None:
        report.add("FAIL", "cases", "no case says what it expects: use alert or no_alert for a "
                   "rule, rows or no_rows for a hunt")
        return
    spec = KINDS[kind]
    report.add("INFO", "cases", f"{len(cases)} case(s), read as a {kind} test file")
    other = KINDS["hunt" if kind == "rule" else "rule"]
    if any(isinstance(c, dict) and c.get("expect") in (other["found"], other["nothing"])
           for c in cases):
        report.add("FAIL", "cases", "the file mixes rule expectations (alert, no_alert) with "
                   "hunt expectations (rows, no_rows): a file tests one or the other")

    before = report.count()
    names: dict[str, int] = {}
    positive, negative = [], []
    for index, case in enumerate(cases, 1):
        where = f"case {index}"
        if not isinstance(case, dict):
            report.add("FAIL", where, "a case must be a mapping")
            continue
        name = case.get("name")
        if not isinstance(name, str) or not name.strip():
            report.add("FAIL", where, "every case needs a `name`")
        else:
            where = f"case {index} ({name!r})"
            if name in names:
                report.add("FAIL", where, f"the name is used by case {names[name]} too: names "
                           "must be unique, since a run picks a case by name")
            names.setdefault(name, index)
        unknown = sorted(str(k) for k in set(case) - set(spec["keys"]))
        if unknown:
            report.add("FAIL", where, f"unknown keys {unknown}; a {kind} case takes "
                       f"{', '.join(spec['keys'])}")
        expect = case.get("expect")
        if expect not in (spec["found"], spec["nothing"]):
            report.add("FAIL", where, f"`expect` is {expect!r}: a {kind} case expects "
                       f"{spec['found']} or {spec['nothing']}")
        elif expect == spec["found"]:
            positive.append((where, case))
        else:
            negative.append((where, case))
        if "count" in case:
            count = case["count"]
            if expect != spec["found"]:
                report.add("FAIL", where, f"`count` applies only to an {spec['found']} case")
            elif isinstance(count, bool) or not isinstance(count, int) or count < 1:
                report.add("FAIL", where, f"`count` is {count!r}: write a whole number of at "
                           "least 1, or leave it out")
        if "columns" in case:
            columns = case["columns"]
            if not isinstance(columns, list) or not columns or not all(
                isinstance(c, str) and c for c in columns
            ):
                report.add("FAIL", where, "`columns` must be a list of column names")
        if "inputs" in case and not isinstance(case["inputs"], dict):
            report.add("FAIL", where, "`inputs` must be a mapping of input name to value")
        check_rows(case, where, expect == spec["found"], report)
        if expect == spec["nothing"] and not case.get("description"):
            report.add("CHECK", where, "a lookalike without a `description`: say why it is "
                       "fine, so whoever tunes the query keeps it quiet")
    report.passed("case keys and names", before)

    before = report.count()
    if not positive:
        report.add("FAIL", "cases", f"no case expects {spec['found']}: write the behaviour "
                   "first, as rows the query must find")
    if not negative:
        report.add("FAIL", "cases", f"no case expects {spec['nothing']}: add the closest "
                   "legitimate lookalike, as rows the query must not find")
    report.passed("one case of each kind", before)

    before = report.count()
    for n_where, n_case in negative:
        for p_where, p_case in positive:
            if n_case.get("rows") and canonical(n_case.get("rows")) == canonical(p_case.get("rows")):
                report.add("FAIL", n_where, f"its rows are the same as {p_where}, so the two "
                           "cases cannot both pass")
    report.passed("lookalikes differ from the behaviour", before)

    if query is not None:
        before = report.count()
        tables = {
            t for _, c in positive + negative if isinstance(c.get("rows"), dict)
            for t in c["rows"] if isinstance(t, str)
        }
        for table in sorted(tables):
            if not re.search(rf"\b{re.escape(str(table))}\b", query):
                report.add("CHECK", "rows", f"rows are given for {table}, which the query "
                           "never names: check the table name")
        report.passed("tables named in the query", before)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("cases", help="the test case file (YAML or JSON), or - for stdin")
    parser.add_argument("--kind", choices=sorted(KINDS), help="rule or hunt (default: inferred)")
    parser.add_argument("--query", help="a file holding the query the cases test")
    args = parser.parse_args(argv)
    report = Report()
    try:
        data = read(args.cases)
        query = read_text(args.query) if args.query else None
    except (OSError, ValueError, YamlError, RecursionError) as exc:
        print(one_line(f"FAIL file: cannot read it: {exc}"))
        print("Passes: none")
        return 2
    check(data, args.kind, query, report)
    return report.emit()


if __name__ == "__main__":
    sys.exit(main())
