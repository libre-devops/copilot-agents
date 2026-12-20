"""Plan the evidence an audit needs from Microsoft 365, Entra, Defender, Purview and Azure.

Takes a framework and a scope (an SP 800-53 baseline, a CSF function, or a list of control ids),
resolves the scope against NIST's own control lists (references/controls.json), and prints, for
each control in scope, the evidence items the map holds (references/evidence-map.yaml): what to
collect, how (Graph, PowerShell, Azure CLI, KQL, portal or an organisation record), and the page
that documents it. Controls in scope with no mapped evidence are listed per family or category.
With --csv it also writes the plan as an evidence index, ready to fill in and check with the
evidence-index-check skill.

A plan says where evidence lives. It never says a control is met.

Usage:
    python scripts/plan.py --framework 800-53 --baseline moderate
    python scripts/plan.py --framework 800-53 --control AC-2 IA-2 "AC-2(1)"
    python scripts/plan.py --framework csf --function Protect --csv plan.csv

Prints FAIL, CHECK and INFO lines, then a Passes line. Exit 0 with no FAIL, 1 with any FAIL,
2 when the data cannot be read or the arguments do not fit together.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import inputs  # noqa: E402
from yamlish import YamlError, load  # noqa: E402

REFERENCES = HERE.parent / "references"
MAX_BYTES = inputs.MAX_BYTES
INDEX_COLUMNS = ["control_id", "evidence_item", "owner", "location", "collected", "method",
                 "collect", "source", "notes"]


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


def cell(value: object) -> str:
    """A CSV cell a spreadsheet will not run as a formula."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def check_controls(controls: object) -> None:
    """Raise ValueError unless the control list has the shape this script reads."""
    try:
        for name in ("800-53", "csf"):
            fw = controls["frameworks"][name]
            if not isinstance(fw["controls"], dict) or not isinstance(fw["title"], str):
                raise TypeError(name)
            for cid, entry in fw["controls"].items():
                if not isinstance(entry, dict) or not isinstance(entry["withdrawn"], bool):
                    raise TypeError(cid)
                if name == "800-53" and not isinstance(entry.get("baselines", []), list):
                    raise TypeError(cid)
                if name == "csf" and not (isinstance(entry.get("function"), str)
                                          and isinstance(entry.get("category"), str)):
                    raise TypeError(cid)
        if not isinstance(controls["read"], str):
            raise TypeError("read")
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"the control list is not in the expected shape (at {exc!s:.60})") from None


def normalise_800_53(text: str) -> str:
    """AC-2, ac-2, AC-02, ac-2.1 and AC-2(1) all name controls the way NIST labels them."""
    t = text.strip().upper().replace(" ", "")
    m = re.fullmatch(r"([A-Z]{2})-0*(\d+)(?:[.(]0*(\d+)\)?)?", t)
    if not m:
        return t
    family, number, enhancement = m.groups()
    return f"{family}-{number}" + (f"({enhancement})" if enhancement else "")


def split_ids(values: list[str]) -> list[str]:
    out: list[str] = []
    for value in values:
        out.extend(v for v in re.split(r"[,\s]+", value) if v)
    return out


def family_of(label: str) -> str:
    return label.split("-")[0] if "-" in label else label


def sort_key(label: str):
    m = re.fullmatch(r"([A-Z]+)-(\d+)(?:\((\d+)\))?", label)
    if not m:
        return (label, 0, 0)
    return (m.group(1), int(m.group(2)), int(m.group(3) or 0))


def evidence_line(item: dict) -> str:
    verified = str(item.get("verified", ""))
    status = "verified at the source " + verified if re.match(r"\d{4}-", verified) else verified
    text = f"[{item.get('method')}] {item.get('item')} ({item.get('product')}): {item.get('collect')}"
    return f"{text}. Source: {item.get('source')} ({status})"


METHODS = ("graph", "powershell", "azcli", "kql", "portal", "record")


def validate_map(controls: dict, emap: object, report: Report) -> dict:
    """Fail an evidence map entry that names an unknown control or lacks what a plan needs.

    Returns the entries a plan can use: each a mapping with a list of CSF ids (text) and a list
    of evidence items (mappings). Everything left out has been reported.
    """
    before = report.count()
    known = controls["frameworks"]["800-53"]["controls"]
    csf = controls["frameworks"]["csf"]["controls"]
    if not isinstance(emap, dict) or not isinstance(emap.get("controls"), dict):
        report.add("FAIL", "map", "the evidence map must hold a `controls` mapping")
        return {}
    usable: dict[str, dict] = {}
    for control, entry in emap["controls"].items():
        where = f"map {control}"
        if not isinstance(control, str) or control not in known or known[control]["withdrawn"]:
            report.add("FAIL", where, "not a current SP 800-53 Rev 5 control id")
        if not isinstance(entry, dict) or not isinstance(entry.get("evidence"), list) \
                or not entry["evidence"]:
            report.add("FAIL", where, "needs an `evidence` list with at least one item")
            continue
        subs = entry.get("csf") or []
        if not isinstance(subs, list):
            report.add("FAIL", where, f"`csf` must be a list of subcategory ids, not a "
                       f"{type(subs).__name__}")
            subs = []
        for sub in subs:
            if not isinstance(sub, str):
                report.add("FAIL", where, f"`csf` holds {sub!r}, which is not a subcategory id")
            elif sub not in csf or csf[sub]["withdrawn"]:
                report.add("FAIL", where, f"{sub!r} is not a current CSF 2.0 subcategory")
        items = []
        for n, item in enumerate(entry["evidence"], 1):
            at = f"{where} item {n}"
            if not isinstance(item, dict):
                report.add("FAIL", at, "an item must be a mapping")
                continue
            items.append(item)
            for key in ("item", "product", "method", "collect", "source"):
                if not item.get(key):
                    report.add("FAIL", at, f"no `{key}`")
                elif not isinstance(item[key], str):
                    report.add("FAIL", at, f"`{key}` must be text, not a {type(item[key]).__name__}")
            if isinstance(item.get("method"), str) and item["method"] not in METHODS:
                report.add("FAIL", at, f"method {item['method']!r} is not one of "
                           f"{', '.join(METHODS)}")
            if item.get("source") and not str(item["source"]).startswith("https://"):
                report.add("FAIL", at, "the source must be an https URL")
            verified = str(item.get("verified", ""))
            if not (re.fullmatch(r"\d{4}-\d{2}-\d{2}", verified)
                    or verified in ("UNVERIFIED", "not applicable")):
                report.add("FAIL", at, "`verified` must be a date, UNVERIFIED or not applicable")
            if item.get("method") != "record" and not item.get("verify"):
                report.add("FAIL", at, "no `verify` term, so nothing checks the source names it")
        if isinstance(control, str):
            usable[control] = {"csf": [s for s in subs if isinstance(s, str)], "evidence": items}
    report.passed("evidence map well formed", before)
    return usable


def plan(args, controls: dict, emap: dict[str, dict], report: Report) -> list[dict]:
    fw = controls["frameworks"][args.framework]
    known = fw["controls"]
    report.add("INFO", "framework", f"{fw['title']}, version {fw.get('version')}, control list "
               f"read {controls['read']} from NIST (public domain)")
    before = report.count()
    scope: list[str] = []
    if args.framework == "800-53":
        if args.function:
            report.add("FAIL", "scope", "--function applies to the CSF; use --baseline or "
                       "--control for SP 800-53")
            return []
        if args.control:
            for raw in split_ids(args.control):
                label = normalise_800_53(raw)
                if label not in known:
                    report.add("FAIL", raw, "not an SP 800-53 Rev 5 control or enhancement")
                elif known[label]["withdrawn"]:
                    report.add("FAIL", label, "withdrawn from SP 800-53 Rev 5: check where NIST "
                               "moved it before planning evidence")
                else:
                    scope.append(label)
        elif args.baseline:
            scope = [k for k, v in known.items() if args.baseline in v["baselines"]
                     and not v["withdrawn"]]
        else:
            report.add("FAIL", "scope", "give --baseline low, moderate or high, or --control ids")
            return []
    else:
        if args.baseline:
            report.add("FAIL", "scope", "the CSF has no baselines; use --function or --control")
            return []
        if args.control:
            for raw in split_ids(args.control):
                cid = raw.strip().upper()
                if cid not in known:
                    report.add("FAIL", raw, "not a CSF 2.0 subcategory id (for example PR.AA-01)")
                elif known[cid]["withdrawn"]:
                    report.add("FAIL", cid, "withdrawn in CSF 2.0: check where NIST moved it")
                else:
                    scope.append(cid)
        else:
            wanted = (args.function or "").strip().lower()
            scope = [k for k, v in known.items() if not v["withdrawn"]
                     and (not wanted or v["function"].lower() == wanted
                          or k.split(".")[0].lower() == wanted)]
            if wanted and not scope:
                report.add("FAIL", "scope", f"{args.function!r} is not a CSF 2.0 function: use "
                           "Govern, Identify, Protect, Detect, Respond or Recover")
                return []
    report.passed("scope resolved", before)
    if not scope:
        return []
    scope = sorted(set(scope), key=sort_key if args.framework == "800-53" else str)
    report.add("INFO", "scope", f"{len(scope)} control(s) in scope")

    mapping: dict[str, list[tuple[str, dict]]] = {}
    for control, entry in emap.items():
        for item in entry["evidence"]:
            if args.framework == "800-53":
                mapping.setdefault(control, []).append((control, item))
            else:
                for sub in entry["csf"]:
                    mapping.setdefault(sub, []).append((control, item))

    rows: list[dict] = []
    unmapped: dict[str, list[str]] = {}
    before = report.count()
    for cid in scope:
        entry = known[cid]
        items = mapping.get(cid, [])
        if args.framework == "800-53" and not items and entry.get("parent"):
            parent_items = mapping.get(entry["parent"], [])
            if parent_items:
                report.add("INFO", cid, f"{entry['title']}: no evidence of its own in the map; "
                           f"start from the {entry['parent']} evidence and add what the "
                           "enhancement asks for")
                continue
        if not items:
            group = family_of(cid) if args.framework == "800-53" else entry["category"]
            unmapped.setdefault(group, []).append(cid)
            continue
        title = entry.get("title") or entry.get("statement", "")
        for source_control, item in items:
            via = f" (through {source_control})" if source_control != cid else ""
            report.add("INFO", cid, f"{title}{via}: {evidence_line(item)}")
            if str(item.get("verified")) == "UNVERIFIED":
                report.add("CHECK", cid, f"{item.get('item')}: UNVERIFIED, the source page did "
                           "not show the command or table when last checked; confirm it first")
            if item.get("method") == "record":
                report.add("CHECK", cid, f"{item.get('item')}: an organisation record, which "
                           "no Microsoft tool can collect; name its owner")
            rows.append({key: cell(value) for key, value in {
                "control_id": cid, "evidence_item": item.get("item", ""), "owner": "",
                "location": "", "collected": "", "method": item.get("method", ""),
                "collect": item.get("collect", ""), "source": item.get("source", ""),
                "notes": "",
            }.items()})
    for group, ids in sorted(unmapped.items()):
        report.add("CHECK", group, f"{len(ids)} control(s) in scope have no mapped evidence: "
                   f"{', '.join(ids)}. Plan these by hand from the control text")
    if args.framework == "csf":
        for cid in scope:
            fams = known[cid].get("sp800_53_families")
            if fams and cid in unmapped.get(known[cid]["category"], []):
                report.add("INFO", cid, f"NIST lists SP 800-53 families {', '.join(fams)} as "
                           "informative references")
    report.passed("evidence mapped for every control in scope", before)
    report.add("INFO", "plan", f"{len(rows)} evidence item(s). A plan says where evidence lives; "
               "it does not show that any control is met")
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--framework", choices=["800-53", "csf"], default="800-53")
    parser.add_argument("--baseline", choices=["low", "moderate", "high"])
    parser.add_argument("--function", help="CSF function: Govern, Identify, Protect, Detect, "
                        "Respond or Recover")
    parser.add_argument("--control", nargs="+", help="control or subcategory ids")
    parser.add_argument("--csv", help="also write the plan as an evidence index CSV here")
    parser.add_argument("--controls", default=str(REFERENCES / "controls.json"))
    parser.add_argument("--map", default=str(REFERENCES / "evidence-map.yaml"))
    args = parser.parse_args(argv)
    report = Report()
    try:
        controls = json.loads(read_text(args.controls))
        check_controls(controls)
        emap = load(read_text(args.map))
    except (OSError, ValueError, YamlError, RecursionError) as exc:
        print(safe(f"FAIL data: cannot read the control list or the evidence map: {exc}"))
        print("Passes: none")
        return 2
    emap = validate_map(controls, emap, report)
    rows = plan(args, controls, emap, report)
    if args.csv and rows:
        with open(args.csv, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=INDEX_COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
        report.add("INFO", "csv", f"wrote {len(rows)} row(s) to {args.csv}: fill owner, "
                   "location and collected, then run the evidence-index-check skill")
    return report.emit()


if __name__ == "__main__":
    sys.exit(main())
