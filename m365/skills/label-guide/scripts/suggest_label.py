"""Suggest a sensitivity label for pasted text from what it holds.

Scans the text for markers from `references/taxonomy.yaml` (payment card numbers that pass the
Luhn check, IBANs whose check digits pass mod 97, email addresses, secrets, and keywords), and
suggests the lowest label whose markers cover everything found. Found values are never printed
whole, and a secret is shown only by its type and length. The suggestion comes from patterns, so
the owner of the content decides the label.

Input is data and may be hostile: it is read as UTF-8 or UTF-16 (with or without a byte order
mark) up to 5,000,000 bytes, every pattern is bounded, and control characters in anything echoed
are escaped, so the text cannot add a line of its own to the output.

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
import inputs  # noqa: E402
from yamlish import YamlError, load  # noqa: E402

TAXONOMY = Path(__file__).resolve().parents[1] / "references" / "taxonomy.yaml"
MAX_BYTES = inputs.MAX_BYTES
DETECTORS = ("payment-card", "iban", "email-address", "secret")
CARD = re.compile(r"(?<![\d-])\d(?:[ -]?\d){12,18}(?![\d-])")
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]){11,30}\b")
# The look-behind lets a match start only at the start of a run, so a long run cannot be rescanned.
EMAIL = re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]{1,63}"
                   r"(?:\.[A-Za-z0-9-]{1,63}){0,10}\.[A-Za-z]{2,63}\b")
# Secrets: each pattern is a published token format or a labelled value. Found values are reported
# by type and length only; `prefix` is the fixed, public part of a format, never the secret.
SECRETS = (
    ("a private key block", re.compile(r"-----BEGIN [A-Z ]{0,40}PRIVATE KEY-----"), ""),
    ("a storage account key (AccountKey=)", re.compile(r"\bAccountKey\s{0,3}=\s{0,3}[A-Za-z0-9+/]{20,120}={0,2}",
                                                        re.I), ""),
    ("a shared access key (SharedAccessKey=)", re.compile(
        r"\bSharedAccessKey\s{0,3}=\s{0,3}[A-Za-z0-9+/]{20,120}={0,2}", re.I), ""),
    ("a shared access signature (sig=)", re.compile(r"(?<![A-Za-z0-9])sig=[A-Za-z0-9%+/=]{20,300}"), ""),
    ("a JSON web token", re.compile(r"\beyJ[A-Za-z0-9_-]{8,4000}\.eyJ[A-Za-z0-9_-]{8,8000}\.[A-Za-z0-9_-]{0,4000}"),
     "eyJ"),
    ("a GitHub token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36}\b"), "gh?_"),
    ("a GitHub fine-grained token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{60,100}\b"), "github_pat_"),
    ("a Slack token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,250}"), "xox?-"),
    ("an AWS access key id", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), "AKIA or ASIA"),
    ("a labelled secret", re.compile(
        r"\b(?:password|passwd|pwd|secret|token|api[_-]?key|client[_-]?secret)\s{0,10}[:=]\s{0,10}\S{6,}",
        re.I), ""),
)
# A shared access signature counts only with another SAS parameter near it, so a lone `sig=` in a
# URL that is not Azure storage does not.
SAS_PARTNER = re.compile(r"[?&](?:sv|se|sp|spr|srt|ss|sr|st)=", re.I)


def escape(text: str) -> str:
    """`text` as one output line, escaped by the shared helper in inputs.py."""
    return inputs.line(text)


def read_text(path) -> str:
    """A text file, or standard input for "-", read by the shared reader in inputs.py."""
    if str(path) == "-":
        return inputs.decode(sys.stdin.buffer.read(inputs.MAX_BYTES + 1))
    return inputs.read_text(Path(path))


class Report:
    """Collects findings and prints them in a fixed order: FAIL, CHECK, INFO, then Passes."""

    def __init__(self) -> None:
        self.lines: dict[str, list[str]] = {"FAIL": [], "CHECK": [], "INFO": []}
        self.clean: list[str] = []

    def add(self, level: str, where: str, message: str) -> None:
        self.lines[level].append(escape(f"{level} {where}: {message}"))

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
    taken = bytearray(len(text))  # characters already reported as a more specific kind
    for kind, pattern, prefix in SECRETS:
        for match in pattern.finditer(text):
            start, end = match.span()
            if any(taken[start:end]):
                continue
            if kind.startswith("a shared access signature") and not SAS_PARTNER.search(
                    text[max(0, start - 1000):start]):
                continue
            taken[start:end] = b"\x01" * (end - start)
            if kind == "a labelled secret":
                name = re.split(r"[:=\s]", match.group(0), maxsplit=1)[0]
                found["secret"].append(f"{name!r} with a value")
            elif prefix:
                found["secret"].append(f"{kind} ({prefix}, {end - start} characters)")
            else:
                found["secret"].append(f"{kind} ({end - start} characters)" if kind != "a private key block"
                                       else kind)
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
        if not isinstance(label, dict) or not isinstance(label.get("name"), str) or not label["name"].strip():
            report.add("FAIL", where, "no name, or a name that is not text")
            continue
        where = f"taxonomy {label['name']!r}"
        if label["name"] in names:
            report.add("FAIL", where, "the name is used twice")
        names.add(label["name"])
        if not isinstance(label.get("rank"), int) or isinstance(label.get("rank"), bool):
            report.add("FAIL", where, "rank is not a whole number")
        else:
            ranks.append(label["rank"])
        if not isinstance(label.get("use_when"), str) or not label["use_when"].strip():
            report.add("FAIL", where, "no use_when text, so a person cannot judge it")
        markers = label.get("markers")
        if markers is not None and not isinstance(markers, list):
            report.add("FAIL", where, "markers is not a list")
            markers = []
        for marker in markers or []:
            if not isinstance(marker, dict) or not ({"detector", "keywords"} & set(marker)):
                report.add("FAIL", where, "a marker has neither detector nor keywords")
            elif "detector" in marker and (not isinstance(marker["detector"], str)
                                           or marker["detector"] not in DETECTORS):
                report.add("FAIL", where, f"unknown detector {marker['detector']!r}; known: "
                           f"{', '.join(DETECTORS)}")
            elif "keywords" in marker and (not isinstance(marker["keywords"], list) or not all(
                    isinstance(k, str) and k.strip() for k in marker["keywords"])):
                report.add("FAIL", where, "keywords is not a list of words")
            at_least = marker.get("at_least", 1) if isinstance(marker, dict) else 1
            if not isinstance(at_least, int) or isinstance(at_least, bool) or at_least < 1:
                report.add("FAIL", where, f"at_least {at_least!r} is not a whole number of 1 or more")
        for key in ("chosen_by_person",):
            if key in label and not isinstance(label[key], bool):
                report.add("FAIL", where, f"{key} is not true or false")
        if label.get("chosen_by_person") and label.get("markers"):
            report.add("FAIL", where, "a label chosen by a person cannot also have markers")
    if sorted(ranks) != list(range(1, len(labels) + 1)):
        report.add("FAIL", "taxonomy", "ranks are not 1 to the number of labels, each once")
    default = data.get("default_label")
    if default is not None and not isinstance(default, str):
        report.add("FAIL", "taxonomy", "default_label is not text")
    elif default and default not in names:
        report.add("FAIL", "taxonomy", f"default_label {default!r} is not one of the labels")
    if not isinstance(data.get("status", ""), str):
        report.add("FAIL", "taxonomy", "status is not text")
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
            report.add("FAIL", "current label", f"{current!r} is not a label in the taxonomy")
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
        data = load(read_text(args.taxonomy))
    except (OSError, ValueError, YamlError, RecursionError) as exc:
        print(escape(f"FAIL taxonomy: cannot read it: {exc}"))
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
        text = read_text(args.file)
    except (OSError, ValueError) as exc:
        print(escape(f"FAIL file: cannot read it: {exc}"))
        print("Passes: none")
        return 2
    suggest(text, labels, data, args.current, report)
    return report.emit()


if __name__ == "__main__":
    sys.exit(main())
