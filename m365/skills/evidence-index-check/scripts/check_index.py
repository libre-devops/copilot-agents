"""Check an audit evidence index for gaps, stale items and missing owners.

Reads an evidence index (CSV, one row per evidence item, columns in references/index-format.md)
and checks each row against NIST's own control lists (references/controls.json): the control id
exists and is not withdrawn, the item has an owner, a location and a collection date, it is not
older than the age limit, and no item is listed twice. With a scope (an SP 800-53 baseline, a CSF
function or a list of ids) it also lists the controls in scope that have no evidence at all.

With --library it compares the index with a listing of the evidence library (the files Copilot
found there): index items missing from the library, library files changed after their evidence
date, and library files named for a control that the index does not list. With --requests it
checks the auditor's request list (taken from their mail) against the index: requested controls
with no evidence or stale evidence, and due dates that are close or past.

It checks the index, not the evidence: a row says evidence exists; only a person who opens it can
say it shows the control operating. It never says a control is met.

Usage:
    python scripts/check_index.py INDEX.csv --today 2026-12-20 [--max-age 365]
        [--framework 800-53|csf] [--baseline low|moderate|high | --function NAME | --control IDS]
        [--library LISTING.csv] [--requests REQUESTS.csv|.txt] [--due-days 7]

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
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inputs  # noqa: E402

REFERENCES = Path(__file__).resolve().parent.parent / "references"
REQUIRED = ["control_id", "evidence_item", "owner", "location", "collected"]
LISTING_ALIASES = {
    "name": "name", "file": "name", "file_name": "name", "filename": "name", "title": "name",
    "url": "url", "link": "url", "web_url": "url", "weburl": "url",
    "path": "path", "folder": "path", "location": "path",
    "modified": "modified", "last_modified": "modified", "date_modified": "modified",
    "modified_by": "modified_by", "editor": "modified_by", "author": "modified_by",
}
REQUEST_ALIASES = {
    "control": "control", "control_id": "control", "controls": "control",
    "request": "request", "description": "request", "item": "request",
    "requested_by": "requested_by", "from": "requested_by", "sender": "requested_by",
    "auditor": "requested_by",
    "received": "received", "sent": "received", "date": "received", "requested_on": "received",
    "due": "due", "due_date": "due", "deadline": "due",
}
ID_800_53 = re.compile(r"(?<![A-Za-z])([A-Za-z]{2})-0*(\d{1,2})"
                       r"(?:\(0*(\d{1,2})\)|\.0*(\d{1,2})(?!\d))?(?!\d)")
ID_CSF = re.compile(r"(?<![A-Za-z])([A-Za-z]{2})\.([A-Za-z]{2})-(\d{2})(?!\d)")
OPTIONAL = ["method", "collect", "source", "notes"]
WARN_DAYS = 30
MAX_BYTES = inputs.MAX_BYTES
EXTRA = "\x00extra"


class Report:
    """Collects findings and prints them in a fixed order: FAIL, CHECK, INFO, then Passes."""

    def __init__(self) -> None:
        self.lines: dict[str, list[str]] = {"FAIL": [], "CHECK": [], "INFO": []}
        self.clean: list[str] = []

    def add(self, level: str, where: str, message: str) -> None:
        self.lines[level].append(safe(f"{level} {where}: {message}"))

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


def safe(text: str) -> str:
    """`text` as one output line, escaped by the shared helper in inputs.py."""
    return inputs.line(text)


def read_text(path) -> str:
    """A text file, or standard input for "-", read by the shared reader in inputs.py."""
    if str(path) == "-":
        return inputs.decode(sys.stdin.buffer.read(inputs.MAX_BYTES + 1))
    return inputs.read_text(Path(path))


def check_controls(controls: object, framework: str) -> dict:
    """The framework's controls, once the control list is confirmed to have the expected shape."""
    try:
        known = controls["frameworks"][framework]["controls"]
        if not isinstance(known, dict):
            raise TypeError("controls")
        for cid, entry in known.items():
            if not isinstance(entry, dict) or not isinstance(entry["withdrawn"], bool) \
                    or not isinstance(entry.get("parent") or "", str):
                raise TypeError(cid)
            if framework == "800-53" and not isinstance(entry.get("baselines", []), list):
                raise TypeError(cid)
            if framework == "csf" and not (isinstance(entry.get("function"), str)
                                           and isinstance(entry.get("category"), str)):
                raise TypeError(cid)
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"the control list is not in the expected shape (at {exc!s:.60})") from None
    return known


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
    """The header and the rows, every value text. A row with more values than the header carries
    them under EXTRA, so the caller can report them; a short row has empty values."""
    text = read_text(path).lstrip("\ufeff")
    try:
        dialect = csv.Sniffer().sniff(text.split("\n", 1)[0][:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    header = [h.strip() for h in (reader.fieldnames or [])]
    rows = []
    for row in reader:
        clean = {}
        for key, value in row.items():
            if key is None:
                clean[EXTRA] = len(value) if isinstance(value, list) else 1
            else:
                clean[key.strip()] = value.strip() if isinstance(value, str) else ""
        rows.append(clean)
    return header, rows


def read_table(path: str, aliases: dict) -> tuple[set[str], list[dict]]:
    """A CSV whose header names are matched case-insensitively against `aliases`: the names
    recognised in the header, and the rows."""
    header, rows = read_index(path)
    recognised = {aliases[k] for k in (re.sub(r"[\s-]+", "_", h.lower()) for h in header)
                  if k in aliases}
    table = []
    for row in rows:
        clean = {}
        for key, value in row.items():
            name = aliases.get(re.sub(r"[\s-]+", "_", (key or "").strip().lower()))
            if name and isinstance(value, str) and name not in clean:
                clean[name] = value.strip()
        table.append(clean)
    return recognised, table


def ids_in(framework: str, text: str) -> list[str]:
    """Control ids named anywhere in a piece of text, normalised."""
    found = []
    if framework == "csf":
        for m in ID_CSF.finditer(text):
            found.append(f"{m.group(1)}.{m.group(2)}-{m.group(3)}".upper())
    else:
        for m in ID_800_53.finditer(text):
            enhancement = m.group(3) or m.group(4)
            found.append(f"{m.group(1).upper()}-{int(m.group(2))}"
                         + (f"({int(enhancement)})" if enhancement else ""))
    return list(dict.fromkeys(found))


def parse_date(text: str) -> dt.date | None:
    try:
        return dt.date.fromisoformat((text or "").strip()[:10])
    except ValueError:
        return None


def index_items(args, rows: list[dict], known: dict) -> list[dict]:
    """The index rows with a valid control id, their location and evidence date."""
    items = []
    for number, row in enumerate(rows, 2):
        cid = normalise(args.framework, row.get("control_id", ""))
        if cid not in known or known[cid]["withdrawn"]:
            continue
        when = parse_date(row.get("collected", ""))
        items.append({
            "row": number, "control": cid, "location": row.get("location", ""), "collected": when,
            "current": when is not None and 0 <= (args.today - when).days <= args.max_age,
        })
    return items


def comparable(location: str) -> str:
    text = urllib.parse.unquote(location).strip().replace("\\", "/").lower().rstrip("/")
    return re.sub(r"^https?://", "", text)


def looks_like_file(location: str) -> bool:
    return bool(re.search(r"[/\\]|^https?://|\.\w{2,5}$", location.strip()))


def host(location: str) -> str:
    return urllib.parse.urlsplit(location.strip()).netloc.lower() \
        if re.match(r"https?://", location.strip(), re.I) else ""


def check_library(args, items: list[dict], scope: list[str], known: dict, report: Report) -> None:
    recognised, listing = read_table(args.library, LISTING_ALIASES)
    before = report.count()
    if not recognised & {"name", "url", "path"}:
        report.add("FAIL", "library", "the listing has no name, url or path column, so nothing "
                   "was compared: write the columns in references/index-format.md")
        report.passed("library listing matches the index", before)
        return
    files = []
    for number, entry in enumerate(listing, 2):
        place = entry.get("url") or entry.get("path") or ""
        name = entry.get("name") or place.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
        if not name and not place:
            report.add("CHECK", f"library row {number}", "no name, url or path, so the row was "
                       "not compared")
            continue
        modified = parse_date(entry.get("modified", ""))
        if entry.get("modified") and modified is None:
            report.add("CHECK", f"library row {number}", f"modified is {entry['modified']!r}: "
                       "write YYYY-MM-DD, so the date can be compared")
        files.append({"row": number, "name": name, "place": comparable(place), "label": place or name,
                      "modified": modified, "by": entry.get("modified_by", "")})
    hosts = {host(f["label"]) for f in files} - {""}
    used: set[int] = set()
    compared = found = elsewhere = 0
    for item in items:
        location = item["location"]
        if not location or not looks_like_file(location):
            elsewhere += 1
            continue
        if host(location) and host(location) not in hosts:
            elsewhere += 1
            continue
        compared += 1
        wanted = comparable(location)
        match = next((f for f in files if f["place"] and (
            f["place"] == wanted or f["place"].endswith("/" + wanted)
            or wanted.endswith("/" + f["place"]))), None)
        if match is None:
            base = wanted.rsplit("/", 1)[-1]
            match = next((f for f in files if f["name"].lower() == base), None)
        where = f"row {item['row']} ({item['control']})"
        if match is None:
            report.add("FAIL", where, f"{location!r} is not in the evidence library listing: moved, "
                       "renamed or removed, or the listing does not cover its folder")
            continue
        found += 1
        used.add(match["row"])
        if match["modified"] and item["collected"] and match["modified"] > item["collected"]:
            by = f" by {match['by']!r}" if match["by"] else ""
            report.add("CHECK", where, f"the library file was modified on {match['modified'].isoformat()}"
                       f"{by}, after the evidence date {item['collected'].isoformat()}: the evidence "
                       "may have changed since it was indexed")
    wanted_ids = set(scope) if scope else {k for k, v in known.items() if not v["withdrawn"]}
    indexed = {item["control"] for item in items}
    missing = 0
    for entry in files:
        if entry["row"] in used or not re.search(r"\.\w{2,5}$", entry["name"]):
            continue
        named = [c for c in ids_in(args.framework, entry["name"]) if c in wanted_ids]
        if named:
            missing += 1
            none = [c for c in named if c not in indexed]
            note = f"; the index has no row for {', '.join(none)}" if none else ""
            report.add("CHECK", f"library row {entry['row']}", f"{entry['name']!r} is named for "
                       f"{', '.join(named)} and is not in the index{note}: add it, or say why it "
                       "is not evidence")
    report.add("INFO", "library", f"{len(files)} file(s) listed; {compared} index location(s) "
               f"compared, {found} found, {elsewhere} kept elsewhere and not compared; {missing} "
               "library file(s) named for a control in scope and not in the index")
    report.passed("library listing matches the index", before)


def read_requests(path: str) -> list[dict]:
    text = read_text(path)
    first = text.lstrip("\ufeff").split("\n", 1)[0].lower()
    if path.lower().endswith((".csv", ".tsv")) and any(a in first for a in ("control", "request")):
        return read_table(path, REQUEST_ALIASES)[1]
    return [{"control": line.strip(), "request": line.strip()} for line in text.splitlines()
            if line.strip() and not line.lstrip().startswith("#")]


def check_requests(args, items: list[dict], known: dict, report: Report) -> None:
    requests = read_requests(args.requests)
    before = report.count()
    by_control: dict[str, list[dict]] = {}
    for item in items:
        by_control.setdefault(item["control"], []).append(item)
    for number, request in enumerate(requests, 1):
        text = request.get("request", "")
        named = ids_in(args.framework, request.get("control", ""))
        named += [c for c in ids_in(args.framework, text) if c in known and c not in named]
        who = request.get("requested_by", "")
        cite = (f" (requested by {who}" if who else " (requested") + \
            (f" on {request['received']}" if request.get("received") else "") + ")"
        if not who and not request.get("received"):
            cite = ""
        if not named:
            report.add("CHECK", f"request {number}", f"names no control id{cite}: map it to a "
                       f"control by hand: {text[:120]!r}")
            continue
        due_text = request.get("due", "")
        due = parse_date(due_text)
        due_note = f", due {due.isoformat()}" if due else ""
        for cid in named:
            where = f"request {number} ({cid})"
            if cid not in known:
                report.add("FAIL", where, f"{cid} is not a control id in the {args.framework} list{cite}")
                continue
            if known[cid]["withdrawn"]:
                report.add("FAIL", where, f"{cid} is withdrawn{cite}: ask the auditor which control "
                           "replaced it")
                continue
            evidence = by_control.get(cid, [])
            parent = known[cid].get("parent")
            if not evidence:
                if parent and parent in by_control:
                    report.add("CHECK", where, f"evidence only through its base control {parent}{cite}")
                else:
                    report.add("FAIL", where, f"no evidence in the index{cite}{due_note}")
                    continue
            current = [e for e in evidence if e["current"]]
            if evidence and not current:
                dates = [e["collected"] for e in evidence if e["collected"]]
                newest = max(dates).isoformat() if dates else "no date"
                report.add("CHECK", where, f"every evidence item is stale or undated (newest {newest})"
                           f"{cite}: collect it again before sending")
            if due_text and due is None:
                report.add("CHECK", where, f"due is {due_text!r}: write YYYY-MM-DD")
            elif due is not None:
                left = (due - args.today).days
                if left < 0:
                    report.add("CHECK", where, f"due {due.isoformat()} has passed{cite}")
                elif left <= args.due_days:
                    report.add("CHECK", where, f"due {due.isoformat()}, in {left} day(s){cite}")
            if current:
                newest = max(e["collected"] for e in current).isoformat()
                report.add("INFO", where, f"{len(evidence)} evidence item(s), newest collected {newest}"
                           f"{cite}{due_note}")
    report.add("INFO", "requests", f"{len(requests)} request(s) read; answering one is for the "
               "evidence owner, and a row is not proof that a control is met")
    report.passed("every requested control has current evidence", before)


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


def check(args, header: list[str], rows: list[dict], known: dict, report: Report) -> list[str]:
    """Check every row and the gaps in scope; return the controls in scope."""
    today = args.today
    before = report.count()
    for number, row in enumerate(rows, 2):
        if EXTRA in row:
            report.add("CHECK", f"row {number}", f"{row.pop(EXTRA)} value(s) more than the header "
                       "has columns; they were not read: check the row's commas and quotes")
    missing = [c for c in REQUIRED if c not in header]
    if missing:
        report.add("FAIL", "header", f"missing column(s) {', '.join(missing)}; the index needs "
                   f"{', '.join(REQUIRED)}")
    extra = [c for c in header if c not in REQUIRED + OPTIONAL]
    if extra:
        report.add("INFO", "header", f"extra column(s) kept as they are: {', '.join(extra)}")
    report.passed("columns", before)
    if missing:
        return []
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
        return []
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
    return [c for c in scope if c in known]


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
    parser.add_argument("--library", help="a CSV listing of the evidence library: name, url or path, "
                        "modified, modified_by")
    parser.add_argument("--requests", help="the auditor's requests: a CSV (control, request, "
                        "requested_by, received, due) or text, one request per line")
    parser.add_argument("--due-days", type=int, default=7,
                        help="flag requests due within this many days (default 7)")
    args = parser.parse_args(argv)
    report = Report()
    try:
        args.today = dt.date.fromisoformat(args.today) if args.today else dt.date.today()
        known = check_controls(json.loads(read_text(args.controls)), args.framework)
        header, rows = read_index(args.index)
    except (OSError, ValueError, csv.Error, RecursionError) as exc:
        print(safe(f"FAIL input: cannot read it: {exc}"))
        print("Passes: none")
        return 2
    if args.max_age < 1 or args.due_days < 0:
        print("FAIL input: --max-age must be at least 1 day and --due-days at least 0")
        print("Passes: none")
        return 2
    scope = check(args, header, rows, known, report)
    if not [c for c in REQUIRED if c not in header] and (args.library or args.requests):
        items = index_items(args, rows, known)
        try:
            if args.library:
                check_library(args, items, scope, known, report)
            if args.requests:
                check_requests(args, items, known, report)
        except (OSError, ValueError, csv.Error, RecursionError) as exc:
            print(safe(f"FAIL input: cannot read it: {exc}"))
            print("Passes: none")
            return 2
    return report.emit()


if __name__ == "__main__":
    sys.exit(main())
