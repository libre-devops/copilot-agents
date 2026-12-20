"""Find the policy clauses that answer a question, so every answer cites a clause exactly.

Reads the policy library (`references/policy-*.md`: a header with `Policy id`, `Version`,
`Owner` and `Review by`, then numbered clauses) and prints the clauses that best match the words of
a question, each with its policy id, clause number, file and version. It ranks by shared words, so
it finds candidates; the reader decides whether a clause answers the question.

Usage:
    python scripts/find_clause.py "can I use a USB stick"     # search
    python scripts/find_clause.py --clause ISP 4.2              # print one clause exactly
    python scripts/find_clause.py --check-library               # check the library's format
    options: --file PATH (repeat; instead of the library), --max N, --today YYYY-MM-DD

Policy files are data: each is read as UTF-8 or UTF-16 (with or without a byte order mark) up to
5,000,000 bytes, a line over 10,000 characters is reported and not read, and control characters
in anything echoed are escaped, so a file cannot add a line of its own to the output.

Prints FAIL, CHECK and INFO lines, then a Passes line. Exit 0 with no FAIL, 1 with any FAIL,
2 when no policy file can be read.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inputs  # noqa: E402

LIBRARY = Path(__file__).resolve().parents[1] / "references"
MAX_BYTES = inputs.MAX_BYTES
MAX_LINE = 10_000
CLAUSE = re.compile(r"^(\d{1,6}(?:\.\d{1,6}){1,10}|\d{1,6}\.)\s+(\S.*)$")
HEADER = re.compile(r"^(Policy id|Version|Owner|Review by|Status|Source):(.*)$", re.IGNORECASE)
REQUIRED = {"policy id": "Policy id", "version": "Version", "owner": "Owner", "review by": "Review by"}
# Words too common to tell clauses apart.
STOP = set("""a an and are as at be by can do does for from has have how i if in into is it its may
get me my no not of on or our should so that the their them then there these they this to up us use
used using was we what when where which who why will with without you your""".split())


@dataclass
class Policy:
    path: Path
    title: str = ""
    meta: dict = field(default_factory=dict)
    clauses: list = field(default_factory=list)  # (number, text, line)
    stray: list = field(default_factory=list)  # lines of text outside any clause
    long: list = field(default_factory=list)  # line numbers too long to read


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


def read_policy(path: Path) -> Policy:
    policy = Policy(path)
    current = None
    in_header = True
    for number, raw in enumerate(read_text(str(path)).splitlines(), 1):
        if len(raw) > MAX_LINE:
            policy.long.append(number)
            current = None
            continue
        line = raw.strip()
        if line.startswith("# ") and not policy.title:
            policy.title = line[2:].strip()
            continue
        header = HEADER.match(line)
        if header and in_header and header.group(2).strip():
            policy.meta[header.group(1).lower()] = header.group(2).strip()
            continue
        if line.startswith("#"):
            in_header = False
            current = None
            continue
        clause = CLAUSE.match(line)
        if clause:
            in_header = False
            current = [clause.group(1).rstrip("."), clause.group(2), number]
            policy.clauses.append(current)
            continue
        if not line:
            # A blank line ends a clause: text after it belongs to the next numbered clause.
            current = None
            continue
        if current is not None:
            current[1] += " " + line
        elif not in_header:
            policy.stray.append((number, line))
    return policy


def stem(word: str) -> str:
    """A rough stem, so ask, asks, asking and asked meet. Not a linguistic stemmer."""
    for suffix in ("ing", "ed", "es"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            word = word[: -len(suffix)]
            break
    else:
        if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
            word = word[:-1]
    if word.endswith("e") and len(word) > 3:
        word = word[:-1]
    return word


def words(text: str, shown: dict | None = None) -> set[str]:
    """The stems of the words in a text; `shown` collects the word each stem came from."""
    found = set()
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        if word in STOP or len(word) < 2:
            continue
        found.add(stem(word))
        if shown is not None:
            shown.setdefault(stem(word), word)
    return found


def synonyms() -> list[set[str]]:
    """Groups of words that mean the same, from references/synonyms.txt."""
    path = LIBRARY / "synonyms.txt"
    groups = []
    if path.is_file():
        for raw in read_text(str(path)).splitlines():
            line = raw.strip()
            if line and not line.startswith("#"):
                groups.append({stem(w) for phrase in line.split(",") for w in words(phrase)})
    return groups


def expand(wanted: set[str]) -> dict[str, set[str]]:
    """Each question word, with the words its synonym groups add."""
    groups = synonyms()
    return {w: set().union({w}, *[g for g in groups if w in g]) for w in wanted}


def check_library(policies: list[Policy], today: dt.date, report: Report) -> None:
    before = report.count()
    ids: dict[str, Path] = {}
    for policy in policies:
        where = policy.path.name
        for key, label in REQUIRED.items():
            if key not in policy.meta:
                report.add("FAIL", where, f"no `{label}:` line in the header")
        pid = policy.meta.get("policy id")
        if pid:
            if pid in ids:
                report.add("FAIL", where, f"policy id {pid} is also used by {ids[pid].name}")
            ids[pid] = policy.path
        seen: dict[str, int] = {}
        for number, _, line in policy.clauses:
            if number in seen:
                report.add("FAIL", where, f"clause {number} on line {line} repeats line {seen[number]}")
            seen.setdefault(number, line)
        if not policy.clauses:
            report.add("FAIL", where, "no numbered clauses, so nothing in it can be cited")
        for line, text in policy.stray[:3]:
            report.add("CHECK", where, f"line {line} is outside any numbered clause, so it cannot "
                       f"be cited: {text[:60]!r}")
        if len(policy.stray) > 3:
            report.add("CHECK", where, f"{len(policy.stray) - 3} more line(s) are outside any "
                       "numbered clause")
        if policy.long:
            report.add("CHECK", where, f"{len(policy.long)} line(s) longer than {MAX_LINE:,} "
                       f"characters are not read, from line {policy.long[0]}: split them")
        review = policy.meta.get("review by")
        if review:
            try:
                if dt.date.fromisoformat(review) < today:
                    report.add("CHECK", where, f"its review date {review} has passed: answers from "
                               "it may be out of date")
            except ValueError:
                report.add("FAIL", where, f"`Review by: {review}` is not a date such as 2027-06-30")
        if "example" in policy.meta.get("status", "").lower():
            report.add("CHECK", where, "an EXAMPLE policy for a fictional organisation: replace it "
                       "before anyone relies on an answer")
        report.add("INFO", where, f"{policy.meta.get('policy id', '?')} {policy.title!r}, version "
                   f"{policy.meta.get('version', '?')}, {len(policy.clauses)} clause(s)")
    report.passed("library format", before)


def cite(policy: Policy, number: str, text: str) -> str:
    # `Source:` names the document the file was copied from, such as its title in the policy library.
    where = policy.meta.get("source", policy.path.name)
    return (f"{policy.meta.get('policy id', policy.path.stem)} {number} ({where}, "
            f"version {policy.meta.get('version', '?')}): {text}")


def search(policies: list[Policy], question: str, limit: int, report: Report) -> None:
    shown: dict[str, str] = {}
    wanted = words(question, shown)
    if not wanted:
        report.add("FAIL", "question", "no searchable words in the question")
        return
    expanded = expand(wanted)
    scored = []
    for policy in policies:
        for number, text, _ in policy.clauses:
            have = words(text)
            direct = wanted & have
            shared = {w for w, alike in expanded.items() if alike & have}
            if shared:
                # A word the clause itself uses counts twice a word only its synonyms match.
                score = (2 * len(direct) + len(shared - direct)) / (2 * len(wanted))
                # Ties go to the clause that uses the matched words most often.
                stems = [stem(w) for w in re.findall(r"[a-z0-9]+", text.lower())]
                uses = sum(stems.count(w) for alike in (expanded[w] for w in shared) for w in alike)
                scored.append((score, uses, policy, number, text, shared))
    scored.sort(key=lambda s: (-s[0], -s[1], s[2].path.name, s[3]))
    if not scored:
        report.add("CHECK", "question", "no clause shares a word with the question: say the policy "
                   "library does not cover it, and route the question to the security team")
        return
    for share, _, policy, number, text, shared in scored[:limit]:
        report.add("INFO", "clause", f"{cite(policy, number, text)} [matched: {', '.join(sorted(shown[w] for w in shared))}; "
                   f"score {share:.0%}]")
    if scored[0][0] < 0.34:
        report.add("CHECK", "question", "the best clause scores under a third: it may not answer "
                   "the question")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("question", nargs="*", help="the question, in the user's words")
    parser.add_argument("--clause", nargs=2, metavar=("POLICY_ID", "NUMBER"), help="print one clause")
    parser.add_argument("--check-library", action="store_true", help="check the library's format")
    parser.add_argument("--file", action="append", help="a policy file to use instead of the library")
    parser.add_argument("--max", type=int, default=5, help="clauses to show (default 5)")
    parser.add_argument("--today", help="the date to judge review dates against (default: today)")
    args = parser.parse_args(argv)

    if not 1 <= args.max <= 50:
        parser.error("--max must be from 1 to 50")
    paths = [Path(p) for p in args.file] if args.file else sorted(LIBRARY.glob("policy-*.md"))
    try:
        policies = [read_policy(p) for p in paths]
        today = dt.date.fromisoformat(args.today) if args.today else dt.date.today()
    except (OSError, ValueError) as exc:
        print(escape(f"FAIL library: cannot read it: {exc}"))
        print("Passes: none")
        return 2
    if not policies:
        print("FAIL library: no policy-*.md files: add the organisation's policies (see "
              "references/library-guide.md)")
        print("Passes: none")
        return 2

    report = Report()
    if args.check_library:
        check_library(policies, today, report)
    elif args.clause:
        pid, number = args.clause
        hits = [(p, n, t) for p in policies for n, t, _ in p.clauses
                if p.meta.get("policy id", "").lower() == pid.lower() and n == number.rstrip(".")]
        if hits:
            for policy, n, text in hits:
                report.add("INFO", "clause", cite(policy, n, text))
            report.passed("clause found", report.count())
        else:
            report.add("FAIL", "clause", f"{pid + ' ' + number!r} is not in the library: never cite it")
    else:
        question = " ".join(args.question)
        if not question:
            parser.error("give a question, --clause or --check-library")
        before = report.count()
        search(policies, question, args.max, report)
        report.passed("clauses found", before)
        for policy in policies:
            review = policy.meta.get("review by", "")
            try:
                if review and dt.date.fromisoformat(review) < today:
                    report.add("CHECK", policy.path.name, f"review date {review} has passed")
            except ValueError:
                report.add("CHECK", policy.path.name, f"review date {review!r} is not a date, so "
                           "whether the policy is current is not known")
            if "example" in policy.meta.get("status", "").lower():
                report.add("CHECK", policy.path.name, "an EXAMPLE policy, not the organisation's own")
            if policy.long:
                report.add("CHECK", policy.path.name, f"{len(policy.long)} line(s) longer than "
                           f"{MAX_LINE:,} characters are not searched")
    return report.emit()


if __name__ == "__main__":
    sys.exit(main())
