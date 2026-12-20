"""Suggest a sensitivity label for pasted text from what it holds.

Scans the text for markers from `references/taxonomy.yaml` (payment card numbers that pass the
Luhn check, IBANs whose check digits pass mod 97, email addresses, secrets, and keywords), and
suggests the lowest label whose markers cover everything found. Found values are never printed
whole. The suggestion comes from patterns, so the owner of the content decides the label.

Usage:
    python scripts/suggest_label.py FILE [--current LABEL]    # or - for stdin
    python scripts/suggest_label.py --check-taxonomy

Prints FAIL, CHECK and INFO lines, then a Passes line. Exit 0 with no FAIL, 1 with any FAIL,
2 when the text or the taxonomy cannot be read.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from yamlish import YamlError, load  # noqa: E402

TAXONOMY = Path(__file__).resolve().parents[1] / "references" / "taxonomy.yaml"
DETECTORS = ("payment-card", "iban", "email-address", "secret")
CARD = re.compile(r"(?<![\d-])\d(?:[ -]?\d){12,18}(?![\d-])")
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]){11,30}\b")
EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b")
SECRET = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\b(?:password|passwd|pwd|secret|token|api[_-]?key|client[_-]?secret)\s*[:=]\s*\S{6,}",
    re.IGNORECASE,
)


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


def luhn(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char)
        if index % 2:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % 10 == 0


def iban_ok(text: str) -> bool:
    """IBAN check digits: move the first four characters to the end, letters to numbers, mod 97."""
    moved = text[4:] + text[:4]
    number = "".join(str(int(c, 36)) for c in moved)
    return int(number) % 97 == 1


def detect(text: str) -> dict[str, list[str]]:
    """Each detector's findings, masked."""
    found: dict[str, list[str]] = {name: [] for name in DETECTORS}
    for match in CARD.finditer(text):
        raw = match.group(0)
        digits = re.sub(r"[ -]", "", raw)
        separators = set(re.findall(r"[ -]", raw))
        if 13 <= len(digits) <= 19 and len(separators) <= 1 and luhn(digits) and len(set(digits)) > 1:
            found["payment-card"].append(f"card ending {digits[-4:]}")
    for match in IBAN.finditer(text):
        compact = match.group(0).replace(" ", "")
        if 15 <= len(compact) <= 34 and iban_ok(compact):
            found["iban"].append(f"{compact[:2]} IBAN ending {compact[-4:]}")
    found["email-address"] = sorted({m.group(0).lower() for m in EMAIL.finditer(text)})
    for match in SECRET.finditer(text):
        value = match.group(0)
        found["secret"].append("a private key block" if value.startswith("-----") else
                               f"{value.split(':')[0].split('=')[0].strip()} with a value")
    return found


def keyword_hits(text: str, keywords: list[str]) -> list[str]:
    lowered = " ".join(text.lower().split())
    return [k for k in keywords if re.search(rf"(?<!\w){re.escape(k.lower())}(?!\w)", lowered)]


def check_taxonomy(data, report: Report) -> list[dict]:
    """Return the labels in rank order, reporting anything that stops a suggestion."""
    before = report.count()
    if not isinstance(data, dict) or not isinstance(data.get("labels"), list) or not data["labels"]:
        report.add("FAIL", "taxonomy", "no `labels` list")
        return []
    labels = data["labels"]
    names, ranks = set(), []
    for index, label in enumerate(labels, 1):
        where = f"taxonomy label {index}"
        if not isinstance(label, dict) or not label.get("name"):
            report.add("FAIL", where, "no name")
            continue
        where = f"taxonomy {label['name']}"
        if label["name"] in names:
            report.add("FAIL", where, "the name is used twice")
        names.add(label["name"])
        if not isinstance(label.get("rank"), int) or isinstance(label.get("rank"), bool):
            report.add("FAIL", where, "rank is not a whole number")
        else:
            ranks.append(label["rank"])
        if not label.get("use_when"):
            report.add("FAIL", where, "no use_when text, so a person cannot judge it")
        for marker in label.get("markers") or []:
            if not isinstance(marker, dict) or not ({"detector", "keywords"} & set(marker)):
                report.add("FAIL", where, "a marker has neither detector nor keywords")
            elif "detector" in marker and marker["detector"] not in DETECTORS:
                report.add("FAIL", where, f"unknown detector {marker['detector']!r}; known: "
                           f"{', '.join(DETECTORS)}")
            elif "keywords" in marker and not isinstance(marker["keywords"], list):
                report.add("FAIL", where, "keywords is not a list")
        if label.get("chosen_by_person") and label.get("markers"):
            report.add("FAIL", where, "a label chosen by a person cannot also have markers")
    if sorted(ranks) != list(range(1, len(labels) + 1)):
        report.add("FAIL", "taxonomy", "ranks are not 1 to the number of labels, each once")
    default = data.get("default_label")
    if default and default not in names:
        report.add("FAIL", "taxonomy", f"default_label {default} is not one of the labels")
    report.passed("taxonomy", before)
    if report.lines["FAIL"]:
        return []
    return sorted(labels, key=lambda label: label["rank"])


def suggest(text: str, labels: list[dict], data: dict, current: str | None, report: Report) -> None:
    found = detect(text)
    for name, values in found.items():
        if values:
            shown = ", ".join(values[:5]) + (f" and {len(values) - 5} more" if len(values) > 5 else "")
            report.add("INFO", name, f"{len(values)} found: {shown}")
    reasons: list[tuple[dict, str, bool]] = []  # (label, why, by words alone)
    for label in labels:
        for marker in label.get("markers") or []:
            if "detector" in marker:
                count = len(found[marker["detector"]])
                if count and count >= marker.get("at_least", 1):
                    reasons.append((label, f"{count} {marker['detector']} found (at least "
                                    f"{marker.get('at_least', 1)})", False))
            if "keywords" in marker:
                hits = keyword_hits(text, marker["keywords"])
                if hits:
                    reasons.append((label, "words " + ", ".join(repr(h) for h in hits), True))
    if data.get("status") != "LIVE":
        report.add("CHECK", "taxonomy", "the taxonomy is an EXAMPLE, not the organisation's own "
                   "labels and rules")
    before = report.count()
    if not reasons:
        default = data.get("default_label")
        report.add("CHECK", "suggestion", "no marker found, which does not make the text public: "
                   + (f"the default label, {default}, applies unless the owner picks another"
                      if default else "the owner picks the label"))
        suggested = None
    else:
        suggested = max((r[0] for r in reasons), key=lambda label: label["rank"])
        top = [r for r in reasons if r[0] is suggested]
        report.add("INFO", "suggestion", f"{suggested['name']} (rank {suggested['rank']}): "
                   f"{suggested['use_when']} Because: {'; '.join(r[1] for r in top)}")
        if all(r[2] for r in top):
            report.add("CHECK", "suggestion", f"{suggested['name']} rests on words alone: read them "
                       "in context before choosing it")
    for label in labels:
        if label.get("chosen_by_person") and (suggested is None or label["rank"] >= suggested["rank"]):
            report.add("CHECK", label["name"], f"never suggested by the script: {label['use_when']}")
    if current:
        match = [label for label in labels if label["name"].lower() == current.lower()]
        if not match:
            report.add("FAIL", "current label", f"{current} is not a label in the taxonomy")
        elif suggested and match[0]["rank"] < suggested["rank"]:
            report.add("FAIL", "current label", f"{match[0]['name']} ranks below the suggested "
                       f"{suggested['name']}: the content may be under-labelled")
        elif suggested and match[0]["rank"] > suggested["rank"]:
            report.add("INFO", "current label", f"{match[0]['name']} ranks above the suggestion, "
                       "which is allowed: lowering a label is the owner's decision")
    report.passed("label suggestion", before)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file", nargs="?", help="the text to scan, or - for stdin")
    parser.add_argument("--current", help="the label the content carries now")
    parser.add_argument("--taxonomy", default=str(TAXONOMY), help="the taxonomy file")
    parser.add_argument("--check-taxonomy", action="store_true", help="check the taxonomy only")
    args = parser.parse_args(argv)
    report = Report()
    try:
        data = load(Path(args.taxonomy).read_text(encoding="utf-8"))
    except (OSError, YamlError) as exc:
        print(f"FAIL taxonomy: cannot read it: {exc}")
        print("Passes: none")
        return 2
    labels = check_taxonomy(data, report)
    if args.check_taxonomy or not labels:
        if labels:
            report.add("INFO", "taxonomy", f"{len(labels)} labels, status {data.get('status', '?')}")
        return report.emit()
    if not args.file:
        parser.error("give a file to scan, - for stdin, or --check-taxonomy")
    try:
        text = sys.stdin.read() if args.file == "-" else Path(args.file).read_text(
            encoding="utf-8", errors="replace")
    except OSError as exc:
        print(f"FAIL file: cannot read it: {exc}")
        print("Passes: none")
        return 2
    suggest(text, labels, data, args.current, report)
    return report.emit()


if __name__ == "__main__":
    sys.exit(main())
