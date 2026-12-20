"""Build one UTC timeline from the sources of an incident or case, with the standard library only.

Each source is one file: a channel excerpt, a meeting recap, a mail, a record, a report, a note or
a ticket. It starts with a header block of `key: value` lines, ended by a blank line or `---`:

    kind: channel            channel, meeting, mail, record, report, note or ticket
    title: Incident 4821 channel
    author: Priya Shah
    date: 18 Dec 2026
    zone: CET                optional: only when the source itself states its time zone

Every later line that holds a clock time is an entry. Times read: ISO 8601 with Z or an offset
(2026-12-18T09:12:00Z), a time with a zone abbreviation or UTC offset (09:12 UTC, 10:12 CET,
4:12 PM EST, 10:12 UTC+1), and a time with no zone, read in the header `zone`, else in `--tz`
(an IANA name such as Europe/London, or an offset such as +01:00), else as UTC, with a CHECK that
says which. A date on the line (2026-12-18, 18 Dec 2026, December 18, 2026) sets the day; a line
with a date and no time sets the day for the lines after it; otherwise the header date applies.
Numeric dates such as 18/12/2026 are not read: day and month order differs by country.

Usage:
    python scripts/timeline.py SOURCE [SOURCE ...] [--tz ZONE] [--out FILE] [--gap-hours 24]

Writes a Markdown table (time in UTC, event, source, kind, author, time as written) to `--out`, or
prints it first. The FAIL, CHECK and INFO lines and the Passes line always come last. A date or
time that is not a real one (31 Feb, 25:10) and a line over 10,000 characters are CHECKs, and the
line is left out. Files may be UTF-8 or UTF-16 with a byte order mark. Exit 0 with no FAIL, 1 with
any FAIL, 2 when a file cannot be read or written.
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

MAX_BYTES = inputs.MAX_BYTES
MAX_LINE = 10_000
KINDS = ("channel", "meeting", "mail", "record", "report", "note", "ticket")
REQUIRED = ("kind", "title", "author", "date")
HEADER_KEYS = (*REQUIRED, "zone")
UTC = dt.timezone.utc
# Abbreviations with one usual meaning, as offsets from UTC in minutes: a house list. BST is read
# as British Summer Time.
ZONES = {
    "UTC": 0, "GMT": 0, "WET": 0, "BST": 60, "WEST": 60, "CET": 60, "CEST": 120, "EET": 120,
    "EEST": 180, "MSK": 180, "EST": -300, "EDT": -240, "CDT": -300, "MST": -420, "MDT": -360,
    "PST": -480, "PDT": -420, "AKST": -540, "AKDT": -480, "HST": -600, "JST": 540, "KST": 540,
    "HKT": 480, "SGT": 480, "AWST": 480, "ACST": 570, "AEST": 600, "AEDT": 660, "NZST": 720,
    "NZDT": 780,
}
# Abbreviations used for more than one zone: never guessed.
AMBIGUOUS = {"CST", "IST", "AST", "ADT", "ECT"}
MONTHS = {name: number for number, names in enumerate(
    [("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"), ("may",),
     ("jun", "june"), ("jul", "july"), ("aug", "august"), ("sep", "sept", "september"),
     ("oct", "october"), ("nov", "november"), ("dec", "december")], 1) for name in names}
MONTH = (r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
         r"|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)(?![a-z])")
ISO_DATE = re.compile(r"(?<![\d-])(\d{4})-(\d{2})-(\d{2})(?![\d])")
DAY_MONTH = re.compile(rf"(?<!\w)(\d{{1,2}})(?:st|nd|rd|th)?\s+{MONTH}\.?(?:,?\s+(\d{{4}}))?(?!\d)", re.I)
MONTH_DAY = re.compile(rf"(?<!\w){MONTH}\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?(?![\d:])", re.I)
ISO_STAMP = re.compile(r"(?<![\d-])(\d{4})-(\d{2})-(\d{2})[T ](\d{1,2}):(\d{2})(?::(\d{2})(?:[.,]\d+)?)?"
                       r"(Z|[+-]\d{2}:?\d{2})?(?![\d:])")
CLOCK = re.compile(r"(?<![\w:.])(\d{1,2}):(\d{2})(?::(\d{2})(?:[.,]\d+)?)?(?![\d:])")
AMPM = re.compile(r"\s?([AaPp])\.?[Mm]\.?(?![A-Za-z])")
UTC_OFFSET = re.compile(r"\s?\(?(?:UTC|GMT)\s?([+-])(\d{1,2})(?::?(\d{2}))?\)?(?![\d:])")
ZONE_WORD = re.compile(r"\s?\(?([A-Z]{2,5})\)?(?![A-Za-z0-9])")
OFFSET_TEXT = re.compile(r"(?:UTC|GMT)?\s?([+-])(\d{1,2})(?::?(\d{2}))?")
LIST_MARKER = re.compile(r"^\s*(?:#{1,6}\s+|>\s*|[-*+\u2022]\s+|\d+[.)]\s+)+")
WEEKDAY = re.compile(r"\b(?:mon|tue|tues|wed|thu|thur|thurs|fri|sat|sun)"
                     r"(?:day|nesday|rsday|urday|sday)?,?\s*\x00", re.I)
SPEAKER = re.compile(r"^[A-Z][\w.'-]*(?:\s+[A-Z][\w.'-]*){0,3}\s*:\s+")
STOP_WORDS = {"a", "an", "the", "at", "on", "in", "of", "to", "was", "were", "is", "are", "and",
              "by", "for", "utc", "gmt"}


def read_text(path) -> str:
    """A text file, or standard input for "-", read by the shared reader in inputs.py."""
    if str(path) == "-":
        return inputs.decode(sys.stdin.buffer.read(inputs.MAX_BYTES + 1))
    return inputs.read_text(Path(path))


def safe(text: str) -> str:
    """`text` as one output line, escaped by the shared helper in inputs.py."""
    return inputs.line(text)


class Report:
    """Collects findings and prints them in a fixed order: FAIL, CHECK, INFO, then Passes."""

    def __init__(self) -> None:
        self.lines: dict[str, list[str]] = {"FAIL": [], "CHECK": [], "INFO": []}
        self.clean: list[str] = []

    def add(self, level: str, where: str, message: str) -> None:
        line = safe(f"{level} {where}: {message}")
        if line not in self.lines[level]:
            self.lines[level].append(line)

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


@dataclass
class Source:
    name: str
    header: dict[str, str]
    body: list[tuple[int, str]]
    date: dt.date | None = None
    zone: dt.tzinfo | None = None
    zone_label: str = ""
    untimed: int = 0


@dataclass
class Entry:
    when: dt.datetime
    event: str
    source: Source
    line: int
    written: str
    local: dt.datetime
    date_inferred: bool
    notes: list[str] = field(default_factory=list)


def read_header(text: str) -> tuple[dict[str, str] | None, list[tuple[int, str]]]:
    """The header fields and the numbered body lines; None when the text has no header block."""
    lines = text.splitlines()
    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    start = i
    if i < len(lines) and lines[i].strip() == "---":
        i += 1
    fields: dict[str, str] = {}
    while i < len(lines):
        match = re.match(r"^\s*([A-Za-z]+)\s*:\s*(.*?)\s*$", lines[i])
        if not match or match.group(1).lower() not in HEADER_KEYS:
            break
        fields[match.group(1).lower()] = match.group(2)
        i += 1
    if not fields:
        return None, [(n + 1, lines[n]) for n in range(start, len(lines))]
    if i < len(lines) and lines[i].strip() in ("", "---"):
        i += 1
    return fields, [(n + 1, lines[n]) for n in range(i, len(lines))]


def find_date(text: str, year: int | None = None) -> tuple[dt.date, tuple[int, int]] | None:
    """The first date written in the text and where it is, or None."""
    found = []
    for match in ISO_DATE.finditer(text):
        found.append((match.span(), int(match.group(1)), int(match.group(2)), int(match.group(3))))
    for match in DAY_MONTH.finditer(text):
        found.append((match.span(), int(match.group(3) or year or 0),
                      MONTHS[match.group(2).lower()], int(match.group(1))))
    for match in MONTH_DAY.finditer(text):
        found.append((match.span(), int(match.group(3) or year or 0),
                      MONTHS[match.group(1).lower()], int(match.group(2))))
    for span, y, m, d in sorted(found):
        try:
            return dt.date(y, m, d), span
        except ValueError:
            continue
    return None


def zone_from_text(value: str) -> tuple[dt.tzinfo, str]:
    """A zone from an offset (+01:00, UTC+1), a known abbreviation or an IANA name."""
    text = value.strip()
    match = OFFSET_TEXT.fullmatch(text)
    if match:
        minutes = int(match.group(2)) * 60 + int(match.group(3) or 0)
        if minutes > 14 * 60:
            raise ValueError(f"{text!r} is more than 14 hours from UTC")
        sign = -1 if match.group(1) == "-" else 1
        return dt.timezone(dt.timedelta(minutes=sign * minutes)), text
    if text.upper() in AMBIGUOUS:
        raise ValueError(f"{text!r} can mean more than one zone")
    if text.upper() in ZONES:
        return dt.timezone(dt.timedelta(minutes=ZONES[text.upper()])), text.upper()
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(text), text
    except (ImportError, KeyError, ValueError, OSError) as exc:
        raise ValueError(f"{text!r} is not a zone name this Python knows (it may have no time zone "
                         "data): give an offset such as +01:00") from exc


def read_zone(rest: str) -> tuple[str, int | None, int]:
    """The zone written right after a time: (label, minutes from UTC or None, characters used)."""
    match = UTC_OFFSET.match(rest)
    if match:
        sign = -1 if match.group(1) == "-" else 1
        minutes = int(match.group(2)) * 60 + int(match.group(3) or 0)
        if minutes <= 14 * 60:
            return match.group(0).strip(), sign * minutes, match.end()
    match = ZONE_WORD.match(rest)
    if match and match.group(1) in ZONES:
        return match.group(1), ZONES[match.group(1)], match.end()
    if match and match.group(1) in AMBIGUOUS:
        return match.group(1), None, match.end()
    return "", None, 0


def offset_minutes(text: str) -> int:
    if text == "Z":
        return 0
    digits = text[1:].replace(":", "")
    minutes = int(digits[:2]) * 60 + int(digits[2:])
    return -minutes if text[0] == "-" else minutes


def read_time(line: str):
    """(hour, minute, second, zone label, minutes or None, span, iso date or None) or None."""
    match = ISO_STAMP.search(line)
    if match and int(match.group(4)) < 24 and int(match.group(5)) < 60:
        try:
            day = dt.date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            day = None
        if day is not None:
            hour, minute, second = int(match.group(4)), int(match.group(5)), int(match.group(6) or 0)
            if match.group(7):
                return hour, minute, second, match.group(7), offset_minutes(match.group(7)), match.span(), day
            label, minutes, used = read_zone(line[match.end():])
            return hour, minute, second, label, minutes, (match.start(), match.end() + used), day
    for match in CLOCK.finditer(line):
        hour, minute, second = int(match.group(1)), int(match.group(2)), int(match.group(3) or 0)
        if hour > 23 or minute > 59:
            continue
        end = match.end()
        ampm = AMPM.match(line, end)
        if ampm and 1 <= hour <= 12:
            hour = hour % 12 + (12 if ampm.group(1).lower() == "p" else 0)
            end = ampm.end()
        label, minutes, used = read_zone(line[end:])
        return hour, minute, second, label, minutes, (match.start(), end + used), None
    return None


def unreal(line: str, year: int | None) -> tuple[str, str] | None:
    """A date or a time on the line that cannot be a real one, as ("date" or "time", text), or None."""
    for match in ISO_STAMP.finditer(line):
        try:
            dt.date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            return "date", match.group(0)
        if int(match.group(4)) > 23 or int(match.group(5)) > 59 or int(match.group(6) or 0) > 59:
            return "time", match.group(0)
    for match in ISO_DATE.finditer(line):
        try:
            dt.date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            return "date", match.group(0)
    # With no year known, a leap year lets 29 February through.
    for pattern, day_group, month_group in ((DAY_MONTH, 1, 2), (MONTH_DAY, 2, 1)):
        for match in pattern.finditer(line):
            try:
                dt.date(int(match.group(3) or year or 2000), MONTHS[match.group(month_group).lower()],
                        int(match.group(day_group)))
            except ValueError:
                return "date", match.group(0)
    for match in CLOCK.finditer(line):
        if int(match.group(1)) > 23 or int(match.group(2)) > 59 or int(match.group(3) or 0) > 59:
            return "time", match.group(0)
    return None


def clean_event(line: str, spans: list[tuple[int, int]]) -> str:
    for start, end in sorted(spans, reverse=True):
        line = line[:start] + "\x00" + line[end:]
    line = WEEKDAY.sub("\x00", line)
    line = re.sub(r"\b(?:at|on)\s+\x00", "\x00", line, flags=re.I)
    line = re.sub(r"\x00(?:[\s,]*\x00)*", " ", line)
    line = re.sub(r"^[\s\-*|\[\]().,:;\u2013\u2014]+", "", line)
    # rstrip, not a regular expression anchored at the end, which rescans a long run at every start.
    line = line.rstrip(" \t\r\n\f\v-|[](,:;\u2013\u2014")
    return re.sub(r"\s+([,.;:])", r"\1", " ".join(line.split()))


def normalise(event: str) -> str:
    words = re.findall(r"[a-z0-9]+", SPEAKER.sub("", event).lower())
    return " ".join(w for w in words if w not in STOP_WORDS)


def duration(delta: dt.timedelta) -> str:
    minutes = int(delta.total_seconds() // 60)
    days, minutes = divmod(minutes, 24 * 60)
    hours, minutes = divmod(minutes, 60)
    parts = [f"{days} days" if days else "", f"{hours} h" if hours else "",
             f"{minutes} min" if minutes else ""]
    return " ".join(p for p in parts if p) or "under a minute"


def stamp(when: dt.datetime) -> str:
    return when.strftime("%Y-%m-%d %H:%M:%S" if when.second else "%Y-%m-%d %H:%M")


def load(path: Path, report: Report) -> Source | None:
    """Read one source file and its header. Raises OSError when the file cannot be read."""
    text = read_text(str(path))
    name = path.name
    header, body = read_header(text)
    if header is None:
        report.add("FAIL", name, "no header block: start the file with kind, title, author and "
                   "date lines; the file is left out of the timeline")
        return None
    problems = [f"no '{key}'" for key in REQUIRED if not header.get(key, "").strip()]
    kind = header.get("kind", "").strip().lower()
    if kind and kind not in KINDS:
        problems.append(f"kind {kind!r} is not one of {', '.join(KINDS)}")
    source = Source(name=name, header=header, body=body)
    if header.get("date", "").strip():
        found = find_date(header["date"])
        if found is None:
            problems.append(f"date {header['date']!r} is not a date it reads: write 18 Dec 2026 "
                            "or 2026-12-18")
        else:
            source.date = found[0]
    if header.get("zone", "").strip():
        try:
            source.zone, source.zone_label = zone_from_text(header["zone"])
        except ValueError as exc:
            problems.append(f"zone: {exc}")
    for problem in problems:
        report.add("FAIL", name, f"header: {problem}; the file is left out of the timeline")
    return None if problems else source


def entries_of(source: Source, default: tuple[dt.tzinfo, str] | None, report: Report) -> list[Entry]:
    entries: list[Entry] = []
    day = source.date
    unzoned: list[int] = []
    for number, raw in source.body:
        if len(raw) > MAX_LINE:
            report.add("CHECK", f"{source.name} line {number}", f"over {MAX_LINE} characters, so it is "
                       "not read: split it if it holds an event")
            continue
        line = LIST_MARKER.sub("", safe(raw.replace("\t", " ")))
        if not line.strip() or line.strip().startswith("```"):
            continue
        bad = unreal(line, day.year if day else None)
        timed = read_time(line)
        if bad and (timed is None or bad[0] == "date"):
            report.add("CHECK", f"{source.name} line {number}", f"{bad[1]!r} is not a real {bad[0]}, so "
                       "the line is left out: correct it in the source")
            continue
        if bad:
            report.add("CHECK", f"{source.name} line {number}", f"{bad[1]!r} looks like a time but is "
                       "not one: the line is read from its other time")
        if timed is None:
            found = find_date(line, day.year if day else None)
            if found:
                day = found[0]
            source.untimed += 1
            continue
        hour, minute, second, label, minutes, span, iso_day = timed
        spans = [span]
        inferred = False
        if iso_day is not None:
            day = iso_day
        else:
            found = find_date(line, day.year if day else None)
            if found:
                day, date_span = found
                spans.append(date_span)
            else:
                inferred = True
        local = dt.datetime.combine(day, dt.time(hour, minute, second))
        written = " ".join(line[s:e].strip() for s, e in sorted(spans))
        notes = []
        if inferred:
            notes.append("date from the line above" if day != source.date else "date from the header")
        if minutes is not None:
            tz: dt.tzinfo = dt.timezone(dt.timedelta(minutes=minutes))
        elif label:
            tz, assumed = (default or (UTC, "UTC"))
            if source.zone is not None:
                tz, assumed = source.zone, source.zone_label
            report.add("CHECK", f"{source.name} line {number}", f"{label} can mean more than one zone: "
                       f"read as {assumed}; write an offset such as UTC-6")
            notes.append(f"{label} read as {assumed}")
        elif source.zone is not None:
            tz = source.zone
            notes.append(f"zone {source.zone_label} from the header")
        else:
            tz, assumed = default or (UTC, "UTC")
            unzoned.append(number)
            notes.append(f"zone assumed {assumed}")
        when = local.replace(tzinfo=tz).astimezone(UTC)
        entries.append(Entry(when=when, event=clean_event(line, spans) or "(time only)", source=source,
                             line=number, written=written, local=local, date_inferred=inferred,
                             notes=notes))
    if unzoned:
        more = f" and {len(unzoned) - 10} more" if len(unzoned) > 10 else ""
        shown = ", ".join(str(n) for n in unzoned[:10]) + more
        where = f"read as {default[1]} from --tz" if default else "read as UTC"
        report.add("CHECK", source.name, f"no time zone on line(s) {shown}: {where}; write the zone "
                   "on the line, or a `zone:` header when the source states one")
    return entries


def check(paths: list[Path], tz_arg: str | None, gap_hours: float, report: Report) -> list[Entry]:
    default = None
    if tz_arg:
        try:
            default = zone_from_text(tz_arg)
        except ValueError as exc:
            report.add("FAIL", "--tz", f"{exc}; times with no zone are read as UTC")

    before = report.count()
    sources = [s for s in (load(p, report) for p in paths) if s is not None]
    report.passed("headers", before)

    before = report.count()
    entries: list[Entry] = []
    for source in sources:
        found = entries_of(source, default, report)
        entries.extend(found)
        if not found:
            report.add("CHECK", source.name, "no line holds a clock time, so the source adds "
                       "nothing to the timeline")
        header = source.header
        report.add("INFO", source.name, f"{header['kind']!r} {header['title']!r} by {header['author']!r}, "
                   f"{header['date']!r}: entries {len(found)}, lines with no time left out {source.untimed}")
    report.passed("time zones", before)

    before = report.count()
    for source in sources:
        mine = [e for e in entries if e.source is source and e.date_inferred]
        for earlier, later in zip(mine, mine[1:], strict=False):
            if earlier.local - later.local > dt.timedelta(hours=6):
                report.add("CHECK", f"{source.name} line {later.line}", f"the time goes back from "
                           f"{earlier.local:%H:%M} to {later.local:%H:%M} with no date between: if the "
                           "source crosses midnight, add the date to the line")
    report.passed("day changes marked", before)

    before = report.count()
    groups: dict[str, list[Entry]] = {}
    for entry in entries:
        key = normalise(entry.event)
        if len(key.split()) >= 2:
            groups.setdefault(key, []).append(entry)
    agreed = 0
    for group in groups.values():
        if len({e.source.name for e in group}) < 2:
            continue
        minutes = {e.when.replace(second=0) for e in group}
        if len(minutes) == 1:
            agreed += 1
            continue
        first, last = min(group, key=lambda e: e.when), max(group, key=lambda e: e.when)
        apart = last.when - first.when
        hint = ", a whole number of hours, which is often a time zone read wrongly" if (
            apart.total_seconds() % 3600 == 0) else ""
        report.add("CHECK", "same event", f"{first.event[:60]!r} is at {stamp(first.when)} UTC in "
                   f"{first.source.header['title']!r} and {stamp(last.when)} UTC in "
                   f"{last.source.header['title']!r}: {duration(apart)} apart{hint}")
    report.passed("same event at the same time", before)

    before = report.count()
    gap = dt.timedelta(hours=gap_hours)
    for source in sources:
        others = [e.when for e in entries if e.source is not source]
        if not others:
            continue
        low, high = min(others), max(others)
        for entry in (e for e in entries if e.source is source):
            if entry.when < low - gap or entry.when > high + gap:
                report.add("CHECK", f"{source.name} line {entry.line}", f"{stamp(entry.when)} UTC is "
                           f"more than {gap_hours:g} hours outside the other sources ({stamp(low)} to "
                           f"{stamp(high)} UTC): check the date")
    report.passed("within the other sources' span", before)

    entries.sort(key=lambda e: (e.when, sources.index(e.source), e.line))
    if entries:
        report.add("INFO", "timeline", f"{len(entries)} entries from {len(sources)} sources, "
                   f"{stamp(entries[0].when)} to {stamp(entries[-1].when)} UTC")
    else:
        report.add("INFO", "timeline", "no entries")
    if agreed:
        report.add("INFO", "agreement", f"events at the same time in more than one source: {agreed}")
    return entries


def cell(text: str) -> str:
    return safe(text).replace("|", "\\|").strip()


def table(entries: list[Entry]) -> str:
    rows = ["| Time (UTC) | Event | Source | Kind | Author | Written as |", "|---|---|---|---|---|---|"]
    for e in entries:
        header = e.source.header
        written = e.written + (f" ({'; '.join(e.notes)})" if e.notes else "")
        rows.append(f"| {stamp(e.when)} | {cell(e.event)} | {cell(header['title'])}, {cell(header['date'])} "
                    f"| {cell(header['kind'].lower())} | {cell(header['author'])} | {cell(written)} |")
    return "\n".join(rows) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("sources", nargs="+", help="source files, each with a header block")
    parser.add_argument("--tz", help="zone for times written with none: an IANA name or an offset")
    parser.add_argument("--out", help="write the Markdown timeline to this file")
    parser.add_argument("--gap-hours", type=float, default=24.0,
                        help="flag an entry this many hours outside the other sources (default 24)")
    args = parser.parse_args(argv)
    report = Report()
    try:
        entries = check([Path(p) for p in args.sources], args.tz, args.gap_hours, report)
    except (OSError, UnicodeError, ValueError) as exc:
        print(safe(f"FAIL file: cannot read it: {exc}"))
        print("Passes: none")
        return 2
    output = table(entries)
    if args.out:
        try:
            Path(args.out).write_text(output, encoding="utf-8")
        except OSError as exc:
            print(f"FAIL --out: cannot write it: {exc}")
            print("Passes: none")
            return 2
        report.add("INFO", "timeline", f"written to {args.out}")
    else:
        print(output)
    return report.emit()


if __name__ == "__main__":
    sys.exit(main())
