"""Check an audit evidence index for gaps, stale items and missing owners.

Reads an evidence index (CSV, one row per evidence item, columns in references/index-format.md)
and checks each row against NIST's own control lists (references/controls.json): the control id
exists and is not withdrawn, the item has an owner, a location and a collection date, it is not
older than the age limit, and no item is listed twice. With a scope (an SP 800-53 baseline, a CSF
function or a list of ids) it also lists the controls in scope that have no evidence at all.

It checks the index, not the evidence: a row says evidence exists; only a person who opens it can
say it shows the control operating. It never says a control is met.

Usage:
    python scripts/check_index.py INDEX.csv --today 2026-12-20 [--max-age 365]
        [--framework 800-53|csf] [--baseline low|moderate|high | --function NAME | --control IDS]

Prints FAIL, CHECK and INFO lines, then a Passes line. Exit 0 with no FAIL, 1 with any FAIL,
2 when the index or the control list cannot be read.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import re
import sys
from pathlib import Path

REFERENCES = Path(__file__).resolve().parent.parent / "references"
REQUIRED = ["control_id", "evidence_item", "owner", "location", "collected"]
OPTIONAL = ["method", "collect", "source", "notes"]
WARN_DAYS = 30


class Report:
    """Collects findings and prints them in a fixed order: FAIL, CHECK, INFO, then Passes."""

    def __init__(self) -> None:
        self.lines: dict[str, list[str]] = {"FAIL": [], "CHECK": [], "INFO": []}
        self.clean: list[str] = []

    def add(self, level: str, where: str, message: str) -> None:
        self.lines[level].append(f"{level} {where}: {message}")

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


def normalise(framework: str, text: str) -> str:
    t = text.strip().upper().replace(" ", "")
    if framework == "csf":
        return t
    m = re.fullmatch(r"([A-Z]{2})-0*(\d+)(?:[.(]0*(\d+)\)?)?", t)
    if not m:
        return t
    family, number, enhancement = m.groups()
    return f"{family}-{number}" + (f"({enhancement})" if enhancement else "")


def read_index(path: str) -> tuple[list[str], list[dict]]:
    text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8-sig")
    text = text.lstrip("\ufeff")
    try:
        dialect = csv.Sniffer().sniff(text.split("\n", 1)[0], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    header = [h.strip() for h in (reader.fieldnames or [])]
    rows = []
    for row in reader:
        rows.append({(k or "").strip(): (v or "").strip() if isinstance(v, str) else v
                     for k, v in row.items()})
    return header, rows


def resolve_scope(args, known: dict, report: Report) -> list[str]:
    if args.framework == "800-53":
        if args.function:
            report.add("FAIL", "scope", "--function applies to the CSF")
            return []
        if args.control:
            return [normalise("800-53", c) for v in args.control for c in re.split(r"[,\s]+", v) if c]
        if args.baseline:
            return [k for k, v in known.items() if args.baseline in v["baselines"]
                    and not v["withdrawn"]]
        return []
    if args.baseline:
        report.add("FAIL", "scope", "the CSF has no baselines; use --function or --control")
        return []
    if args.control:
        return [c.strip().upper() for v in args.control for c in re.split(r"[,\s]+", v) if c]
    if args.function:
        wanted = args.function.strip().lower()
        return [k for k, v in known.items() if not v["withdrawn"]
                and (v["function"].lower() == wanted or k.split(".")[0].lower() == wanted)]
    return []


def check(args, header: list[str], rows: list[dict], known: dict, report: Report) -> None:
    today = args.today
    before = report.count()
    missing = [c for c in REQUIRED if c not in header]
    if missing:
        report.add("FAIL", "header", f"missing column(s) {', '.join(missing)}; the index needs "
                   f"{', '.join(REQUIRED)}")
    extra = [c for c in header if c not in REQUIRED + OPTIONAL]
    if extra:
        report.add("INFO", "header", f"extra column(s) kept as they are: {', '.join(extra)}")
    report.passed("columns", before)
    if missing:
        return
    report.add("INFO", "index", f"{len(rows)} row(s); dates checked against {today.isoformat()} "
               f"with a {args.max_age} day age limit")

    before = report.count()
    seen: dict[tuple[str, str], int] = {}
    covered: set[str] = set()
    for number, row in enumerate(rows, 2):
        where = f"row {number}"
        raw = row.get("control_id", "")
        cid = normalise(args.framework, raw)
        item = row.get("evidence_item", "")
        if cid:
            where = f"row {number} ({cid})"
        if not cid:
            report.add("FAIL", where, "no control_id")
        elif cid not in known:
            hint = " (for example AC-2 or AC-2(1))" if args.framework == "800-53" else \
                " (for example PR.AA-01)"
            report.add("FAIL", where, f"{raw!r} is not a control id in the {args.framework} list"
                       f"{hint}")
        elif known[cid]["withdrawn"]:
            report.add("FAIL", where, f"{cid} is withdrawn: map the evidence to the control that "
                       "replaced it")
        else:
            covered.add(cid)
        if not item:
            report.add("FAIL", where, "no evidence_item: say what the evidence is")
        if not row.get("owner"):
            report.add("FAIL", where, "no owner: name the person or team who answers for it")
        if not row.get("location"):
            report.add("FAIL", where, "no location: say where an auditor can open it")
        collected = row.get("collected", "")
        if not collected:
            report.add("FAIL", where, "no collected date")
        else:
            try:
                when = dt.date.fromisoformat(collected[:10])
            except ValueError:
                report.add("FAIL", where, f"collected is {collected!r}: write YYYY-MM-DD")
            else:
                age = (today - when).days
                if age < 0:
                    report.add("FAIL", where, f"collected {when.isoformat()} is after "
                               f"{today.isoformat()}")
                elif age > args.max_age:
                    report.add("FAIL", where, f"stale: collected {when.isoformat()}, {age} days "
                               f"ago, over the {args.max_age} day limit")
                elif age > args.max_age - WARN_DAYS:
                    stale_on = when + dt.timedelta(days=args.max_age + 1)
                    report.add("CHECK", where, f"goes stale on {stale_on.isoformat()}: plan to "
                               "collect it again")
        key = (cid, " ".join(item.lower().split()))
        if cid and item:
            if key in seen:
                report.add("FAIL", where, f"the same evidence item is listed on row {seen[key]}")
            else:
                seen[key] = number
    report.passed("every row complete, current and unique", before)

    scope = resolve_scope(args, known, report)
    if not scope:
        report.add("INFO", "scope", "no scope given, so gaps were not checked: add --baseline, "
                   "--function or --control")
        return
    before = report.count()
    unknown_scope = [c for c in scope if c not in known]
    for cid in unknown_scope:
        report.add("FAIL", "scope", f"{cid} is not a control id in the {args.framework} list")
    scope = [c for c in scope if c in known]
    gaps: dict[str, list[str]] = {}
    parent_only: list[str] = []
    for cid in scope:
        if cid in covered:
            continue
        parent = known[cid].get("parent")
        if parent and parent in covered:
            parent_only.append(cid)
            continue
        group = cid.split("-")[0] if args.framework == "800-53" else known[cid]["category"]
        gaps.setdefault(group, []).append(cid)
    for group, ids in sorted(gaps.items()):
        report.add("FAIL", group, f"no evidence for {len(ids)} control(s) in scope: {', '.join(ids)}")
    if parent_only:
        report.add("CHECK", "scope", f"{len(parent_only)} enhancement(s) have evidence only "
                   f"through their base control: {', '.join(parent_only)}")
    outside = sorted(covered - set(scope))
    if outside:
        report.add("INFO", "scope", f"rows for {len(outside)} control(s) outside the scope: "
                   f"{', '.join(outside)}")
    report.add("INFO", "scope", f"{len(scope)} control(s) in scope, {len(set(scope) & covered)} "
               "with at least one row. A row is not proof that a control is met")
    report.passed("evidence for every control in scope", before)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("index", help="the evidence index CSV, or - for stdin")
    parser.add_argument("--today", help="the date to age evidence against (YYYY-MM-DD)")
    parser.add_argument("--max-age", type=int, default=365, help="days (default 365)")
    parser.add_argument("--framework", choices=["800-53", "csf"], default="800-53")
    parser.add_argument("--baseline", choices=["low", "moderate", "high"])
    parser.add_argument("--function")
    parser.add_argument("--control", nargs="+")
    parser.add_argument("--controls", default=str(REFERENCES / "controls.json"))
    args = parser.parse_args(argv)
    report = Report()
    try:
        args.today = dt.date.fromisoformat(args.today) if args.today else dt.date.today()
        controls = json.loads(Path(args.controls).read_text(encoding="utf-8"))
        header, rows = read_index(args.index)
    except (OSError, ValueError, csv.Error) as exc:
        print(f"FAIL input: cannot read it: {exc}")
        print("Passes: none")
        return 2
    known = controls["frameworks"][args.framework]["controls"]
    if args.max_age < 1:
        print("FAIL input: --max-age must be at least 1 day")
        print("Passes: none")
        return 2
    check(args, header, rows, known, report)
    return report.emit()


if __name__ == "__main__":
    sys.exit(main())
