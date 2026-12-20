"""Check a hunting query file in the xdr-detections layout before it is shared or run.

Usage: python check_hunt.py HUNT

Prints FAIL, CHECK and INFO lines, then "Passes:" with the checks that found nothing.
Exit code 0 with no FAIL, 1 with any FAIL, 2 when the file cannot be read.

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
from schema_lite import validate  # noqa: E402
from yamlish import YamlError, load  # noqa: E402

REFS = Path(__file__).resolve().parent.parent / "references"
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
        if self.count() == before:
            self.clean.append(name)

    def emit(self) -> int:
        for level in ("FAIL", "CHECK", "INFO"):
            for line in self.lines[level]:
                print(line)
        print("Passes: " + (", ".join(self.clean) if self.clean else "none"))
        return 1 if self.lines["FAIL"] else 0


def strip(query: str) -> str:
    """The query with comments and string literals blanked."""
    out, i, n = [], 0, len(query)
    while i < n:
        c = query[i]
        if query.startswith("//", i):
            while i < n and query[i] != "\n":
                i += 1
            continue
        raw = False
        if c in "@hH" and i + 1 < n and query[i + 1] in "\"'" and (i == 0 or not query[i - 1].isalnum()):
            raw = c == "@"
            out.append(" ")
            i += 1
            c = query[i]
        if c in "\"'":
            out.append(" ")
            i += 1
            while i < n and query[i] != c:
                if query[i] == "\\" and not raw:
                    i += 1
                out.append(" ")
                i += 1
            out.append(" ")
            i += 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def tables_in(query: str) -> list[str]:
    """Tables a query reads: the first name of each statement and the sources of join, lookup and union."""
    text = strip(query)
    found: list[str] = []
    for statement in text.split(";"):
        body = re.sub(r"^\s*let\s+\w+\s*=\s*", "", statement.strip())
        m = re.match(r"([A-Za-z_]\w*)\s*(\||$|\n)", body)
        if m and m.group(1) not in ("let", "set", "print", "datatable", "range", "union", "search"):
            found.append(m.group(1))
    for m in re.finditer(r"\b(?:join|lookup)\b[^(|]{0,300}\(\s*([A-Za-z_]\w*)", text):
        found.append(m.group(1))
    for m in re.finditer(r"\b(?:materialize|toscalar)\s*\(\s*([A-Za-z_]\w*)", text):
        found.append(m.group(1))
    for m in re.finditer(r"\bunion\b([^|]*)", text):
        found += [w for w in re.findall(r"\b([A-Z]\w*)\b", m.group(1)) if w != "kind"]
    names = set(re.findall(r"\blet\s+(\w+)\s*=", text))
    return list(dict.fromkeys(t for t in found if t not in names))


def ago_days(query: str) -> list[float]:
    """How far back each ago() reads, in days, including ago(name) where name is a let duration."""
    text = strip(query)
    unit = {"d": 1, "h": 1 / 24, "m": 1 / 1440}
    names = {n: float(v) * unit[u] for n, v, u in
             re.findall(r"\blet\s+(\w+)\s*=\s*(\d+(?:\.\d+)?)(d|h|m)\s*;", text)}
    spans = []
    for argument in re.findall(r"\bago\(\s*([^)\s]{0,100})\s*\)", text):
        m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(d|h|m)", argument)
        if m:
            spans.append(float(m.group(1)) * unit[m.group(2)])
        elif argument in names:
            spans.append(names[argument])
    return spans


def check(hunt: dict, report: Report) -> None:
    schema = json.loads((REFS / "hunt.schema.json").read_text(encoding="utf-8"))
    facts = json.loads((REFS / "hunt-facts.json").read_text(encoding="utf-8"))

    before = report.count()
    for where, message in validate(hunt, schema):
        report.add("FAIL", where, message)
    report.passed("schema", before)

    query = hunt.get("query") if isinstance(hunt.get("query"), str) else ""
    tables_given = hunt.get("tables") if isinstance(hunt.get("tables"), list) else []
    listed = [t for t in tables_given if isinstance(t, str)]
    read = tables_in(query)
    report.add("INFO", "query", "reads " + (", ".join(read) if read else "no table found"))

    before = report.count()
    for table in read:
        if table not in listed and re.match(r"^[A-Z][A-Za-z]+$", table):
            report.add("FAIL", "tables", f"the query reads {table} but tables does not list it: tables tells "
                       "a reader which licences the hunt needs")
    for table in listed:
        if read and table not in read:
            report.add("CHECK", "tables", f"lists {table!r}, which the query does not seem to read")
    report.passed("tables", before)

    before = report.count()
    days = facts["days"]
    spans = ago_days(query)
    if query and not spans:
        report.add("CHECK", "query", "no ago() time filter: say how far back the hunt reads")
    for span in spans:
        if span > days["isoc"]:
            report.add("CHECK", "query", f"reads back {span:g} days, more than advanced hunting keeps for "
                       f"Defender data: {days['fact']} ({facts['source']})")
        elif span > days["default"]:
            report.add("CHECK", "query", f"reads back {span:g} days: that needs the eligible ISOC licence for "
                       f"Defender data: {days['fact']} ({facts['source']})")
    report.passed("time range", before)

    before = report.count()
    table = facts["technique_tactics"]["map"]
    mitre = hunt.get("mitre") if isinstance(hunt.get("mitre"), list) else []
    for index, item in enumerate(mitre):
        if not isinstance(item, dict):
            continue
        for technique in item.get("techniques") if isinstance(item.get("techniques"), list) else []:
            if not isinstance(technique, str) or not re.match(r"^T\d{4}(\.\d{3})?$", technique):
                continue
            known = table.get(technique.split(".")[0])
            tactic = item.get("tactic")
            if known and (not isinstance(tactic, str) or tactic not in known):
                report.add("CHECK", f"mitre[{index}]", f"{technique} sits under {', '.join(known)} in the "
                           f"Sentinel template validator's ATT&CK map, not {tactic!r}")
    report.passed("tactics match techniques", before)

    if "promote" not in hunt:
        report.add("INFO", "promote", "not given: say whether the hunt could become a rule, and how, or why not")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("hunt", help="the hunt file (YAML or JSON)")
    args = parser.parse_args(argv)
    report = Report()
    try:
        text = read_text(args.hunt)
        data = json.loads(text) if args.hunt.endswith(".json") else load(text)
        if too_deep(data):
            raise ValueError(f"nested deeper than {MAX_DEPTH} levels")
    except (OSError, ValueError, YamlError, RecursionError) as exc:
        print(one_line(f"FAIL file: cannot read it: {exc}"))
        print("Passes: none")
        return 2
    if not isinstance(data, dict):
        report.add("FAIL", "file", "a hunt file is a mapping of title, question, mitre, tables, query and triage")
        return report.emit()
    check(data, report)
    return report.emit()


if __name__ == "__main__":
    sys.exit(main())
