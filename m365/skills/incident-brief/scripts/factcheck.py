"""Find the facts in a draft that its source does not hold, with the standard library only.

A fact here is a token a reader would take as checked: a number, a date, a time, an IP address,
an email address, a host or domain name, or an identifier (any word mixing letters and digits, such
as an incident or case id, a device name or a MITRE technique). The draft may say less than the
source, never more. Number words ("three") and names without digits are not checked. A date that is
not a real date ("31 February 2026") is still a fact: only the same text in the source covers it. A
run of more than 128 name characters is checked whole, as one identifier, which keeps every pattern
here linear on hostile text.

    from factcheck import facts, missing
    gaps = missing(source_text, draft_text)   # [(kind, token as written in the draft)]

The same file is in the incident-brief and stakeholder-messages skills; their tests keep the copies
identical.
"""
from __future__ import annotations

import datetime as dt
import re

__all__ = ["facts", "missing"]

MONTHS = {name: number for number, names in enumerate(
    [("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"), ("may",),
     ("jun", "june"), ("jul", "july"), ("aug", "august"), ("sep", "sept", "september"),
     ("oct", "october"), ("nov", "november"), ("dec", "december")], 1) for name in names}
MONTH = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"

EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b")
URL = re.compile(r"\bhttps?://([^/\s:?#<>\"')]+)[^\s<>\"')]*", re.IGNORECASE)
IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
IPV6 = re.compile(r"(?<![\w:])(?:[0-9a-f]{1,4}:){2,7}[0-9a-f]{0,4}(?![\w:])", re.IGNORECASE)
ISO_STAMP = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::\d{2}(?:\.\d+)?)?)?(?:Z|[+-]\d{2}:?\d{2})?\b")
DAY_MONTH_YEAR = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)? {MONTH},? (\d{{4}})\b", re.IGNORECASE)
MONTH_DAY_YEAR = re.compile(rf"\b{MONTH} (\d{{1,2}})(?:st|nd|rd|th)?,? (\d{{4}})\b", re.IGNORECASE)
SLASHED = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
DAY_MONTH = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)? {MONTH}\b", re.IGNORECASE)
TIME = re.compile(r"\b([01]?\d|2[0-3])[:.]([0-5]\d)(?::[0-5]\d)?\b(?!\.\d)")
HOST = re.compile(r"\b(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}\b", re.IGNORECASE)
IDENT = re.compile(r"(?<![\w-])(?=[\w.-]*\d)(?=[\w.-]*[A-Za-z])[A-Za-z0-9][\w.-]*[A-Za-z0-9](?![\w-])")
NUMBER = re.compile(r"(?<![\w.])\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![\w])|(?<![\w.])\d+(?:\.\d+)?(?![\w])")
LIST_MARKER = re.compile(r"^\s*\d+[.)]\s", re.MULTILINE)
LONG_RUN = re.compile(r"[\w.%+@:-]{129,}")


def _date(year: int, month: int, day: int) -> str | None:
    try:
        return dt.date(year, month, day).isoformat()
    except ValueError:
        return None


def _day_month(month: int, day: int) -> str | None:
    """A date with the year left out, valid in a leap year."""
    return f"--{month:02d}-{day:02d}" if _date(2000, month, day) else None


def facts(text: str) -> dict[str, dict[str, str]]:
    """Each kind of fact in a text: {kind: {normalised: as written}}."""
    found: dict[str, dict[str, str]] = {k: {} for k in
                                        ("email", "host", "ip", "date", "time", "id", "number")}
    work = LIST_MARKER.sub(" ", text)

    def blank_long(match):
        found["id"].setdefault(match.group(0).lower(), match.group(0)[:60] + "...")
        return " " * len(match.group(0))
    work = LONG_RUN.sub(blank_long, work)

    def take(pattern, kind, normalise, group=0, strict=False):
        nonlocal work
        def keep(match):
            key = normalise(match)
            if key:
                found[kind].setdefault(key, match.group(group))
            elif strict:
                # Not a real date: keep it as written, so only the same text in the source covers it.
                found[kind].setdefault("?" + match.group(group).lower(), match.group(group))
            return " " * len(match.group(0))
        work = pattern.sub(keep, work)

    take(EMAIL, "email", lambda m: m.group(0).lower())
    for match in URL.finditer(work):
        found["host"].setdefault(match.group(1).lower().rstrip("."), match.group(1))
    work = URL.sub(lambda m: " " * len(m.group(0)), work)
    take(IPV4, "ip", lambda m: m.group(0))
    take(IPV6, "ip", lambda m: m.group(0).lower() if m.group(0).count(":") >= 2 else None)

    def iso(match):
        date = _date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        if match.group(4):
            found["time"].setdefault(f"{match.group(4)}:{match.group(5)}", match.group(0))
        return date
    take(ISO_STAMP, "date", iso, strict=True)
    take(DAY_MONTH_YEAR, "date", lambda m: _date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1))),
         strict=True)
    take(MONTH_DAY_YEAR, "date", lambda m: _date(int(m.group(3)), MONTHS[m.group(1).lower()], int(m.group(2))),
         strict=True)
    # Written dates are read day first, as UK English writes them.
    take(SLASHED, "date", lambda m: _date(int(m.group(3)), int(m.group(2)), int(m.group(1))), strict=True)
    take(DAY_MONTH, "date", lambda m: _day_month(MONTHS[m.group(2).lower()], int(m.group(1))), strict=True)
    take(TIME, "time", lambda m: f"{int(m.group(1)):02d}:{m.group(2)}")
    take(HOST, "host", lambda m: m.group(0).lower() if not m.group(0).replace(".", "").isdigit() else None)
    take(IDENT, "id", lambda m: m.group(0).lower())
    take(NUMBER, "number", lambda m: m.group(0).replace(",", ""))
    return found


def missing(source: str, draft: str) -> list[tuple[str, str]]:
    """The facts in the draft that the source does not hold, as (kind, as written in the draft)."""
    have, want = facts(source), facts(draft)
    years = {d[:4] for d in have["date"] if not d.startswith("--")}
    month_days = {d[4:] for d in have["date"] if not d.startswith("--")}
    every_id = set(have["id"]) | set(have["host"]) | set(have["email"])
    gaps = []
    for kind, values in want.items():
        for key, written in values.items():
            if key in have[kind]:
                continue
            if kind == "date" and key.startswith("--") and key[1:] in month_days:
                continue  # "18 December" with the year left out
            if kind == "number" and key in years:
                continue
            if kind in ("id", "host") and key in every_id:
                continue
            if kind == "number" and key.lstrip("0") and any(
                    n.lstrip("0") == key.lstrip("0") and "." not in n for n in have["number"]):
                continue
            gaps.append((kind, written))
    return gaps
