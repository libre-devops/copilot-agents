"""Count incident and breach notification deadlines from the time an organisation became aware.

Reads references/regimes.json, built from each regime's own text, and for each regime asked for
prints every stage's deadline in UTC (and in a named time zone with --tz), the phrase of the text
that sets it, and its citation. A deadline already passed at --now is a FAIL. Every regime gets a
CHECK to confirm with the legal team: the script counts time, it does not decide whether a regime
applies.

Usage:
    python scripts/clock.py --aware 2026-12-20T09:30:00Z [--regime gdpr-eu --regime nis2]
        [--now 2026-12-21T10:00:00Z] [--tz Europe/London] [--classified TIME] [--determined TIME]
        [--submitted STAGE=TIME] [--holiday 2026-12-25]
    python scripts/clock.py --input run.json      # the same values as a JSON object
    python scripts/clock.py --list

Times need their zone (Z or +01:00). Prints FAIL, CHECK and INFO lines, then a Passes line.
Exit 0 with no FAIL, 1 with any FAIL, 2 when the input cannot be read.
"""
from __future__ import annotations

import argparse
import calendar
import datetime as dt
import json
import re
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "references" / "regimes.json"
UTC = dt.timezone.utc


class Report:
    """Collects findings and prints them in a fixed order: FAIL, CHECK, INFO, then Passes."""

    def __init__(self) -> None:
        self.lines: dict[str, list[str]] = {"FAIL": [], "CHECK": [], "INFO": []}
        self.clean: list[str] = []

    def add(self, level: str, where: str, message: str) -> None:
        self.lines[level].append(f"{level} {where}: {message}")

    def count(self) -> int:
        return len(self.lines["FAIL"]) + len(self.lines["CHECK"])

    def fails(self) -> int:
        return len(self.lines["FAIL"])

    def passed(self, name: str, before: int) -> None:
        if self.fails() == before:
            self.clean.append(name)

    def emit(self) -> int:
        for level in ("FAIL", "CHECK", "INFO"):
            for line in self.lines[level]:
                print(line)
        print("Passes: " + (", ".join(self.clean) if self.clean else "none"))
        return 1 if self.lines["FAIL"] else 0


class InputError(ValueError):
    pass


def parse_time(text: str, label: str) -> dt.datetime:
    value = str(text).strip()
    if value.endswith(("Z", "z")):
        value = value[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(value)
    except ValueError:
        raise InputError(f"{label} {text!r} is not an ISO time such as 2026-12-20T09:30:00Z") from None
    if parsed.tzinfo is None:
        raise InputError(f"{label} {text!r} has no zone: add Z or an offset such as +01:00")
    return parsed.astimezone(UTC)


def parse_date(text: str) -> dt.date:
    try:
        return dt.date.fromisoformat(str(text).strip())
    except ValueError:
        raise InputError(f"--holiday {text!r} is not a date such as 2026-12-25") from None


def add_months(moment: dt.datetime, months: int) -> dt.datetime:
    month0 = moment.month - 1 + months
    year, month = moment.year + month0 // 12, month0 % 12 + 1
    day = min(moment.day, calendar.monthrange(year, month)[1])
    return moment.replace(year=year, month=month, day=day)


def business_day(day: dt.date, holidays: set[dt.date]) -> bool:
    return day.weekday() < 5 and day not in holidays


def add_business_days(moment: dt.datetime, days: int, holidays: set[dt.date], zone) -> dt.datetime:
    """Count business days as Form 8-K General Instruction B.1 does: from the day after the event,
    or, when the event falls on a day that is not a business day, starting on and including the
    first business day after it. Returns the end of the last day, in `zone`."""
    local = moment.astimezone(zone).date()
    if business_day(local, holidays):
        count, day = 0, local
    else:
        day = local + dt.timedelta(days=1)
        while not business_day(day, holidays):
            day += dt.timedelta(days=1)
        count = 1
    while count < days:
        day += dt.timedelta(days=1)
        if business_day(day, holidays):
            count += 1
    end = dt.datetime.combine(day, dt.time(23, 59, 59), tzinfo=zone)
    return end.astimezone(UTC)


def stamp(moment: dt.datetime, zone) -> str:
    text = moment.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")
    if zone is not None and zone is not UTC:
        text += f" ({moment.astimezone(zone).strftime('%Y-%m-%d %H:%M %Z')})"
    return text


def span(delta: dt.timedelta) -> str:
    seconds = int(abs(delta.total_seconds()))
    days, seconds = divmod(seconds, 86400)
    hours, seconds = divmod(seconds, 3600)
    minutes = seconds // 60
    parts = [f"{days}d"] if days else []
    parts.append(f"{hours}h {minutes:02d}m")
    return " ".join(parts)


def load_data() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def run(values: dict, report: Report) -> None:
    data = load_data()
    regimes = {r["id"]: r for r in data["regimes"]}

    before = report.fails()
    try:
        aware = parse_time(values["aware"], "--aware") if values.get("aware") else None
        anchors = {"aware": aware}
        for key in ("classified", "determined"):
            anchors[key] = parse_time(values[key], f"--{key}") if values.get(key) else None
        now = parse_time(values["now"], "--now") if values.get("now") else dt.datetime.now(UTC)
        holidays = {parse_date(d) for d in values.get("holiday") or []}
        submitted: dict[str, dt.datetime] = {}
        for item in values.get("submitted") or []:
            stage, sep, when = str(item).partition("=")
            if not sep:
                raise InputError(f"--submitted {item!r}: write STAGE=TIME, for example "
                                 "initial-notification=2026-12-20T12:00:00Z")
            submitted[stage.strip()] = parse_time(when, f"--submitted {stage}")
    except InputError as exc:
        report.add("FAIL", "input", str(exc))
        return
    zone = UTC
    if values.get("tz"):
        try:
            from zoneinfo import ZoneInfo

            zone = ZoneInfo(values["tz"])
        except Exception:  # noqa: BLE001 (ZoneInfoNotFoundError, missing tzdata)
            report.add("FAIL", "input", f"--tz {values['tz']!r} is not a time zone this system knows")
            return
    wanted = values.get("regime") or list(regimes)
    unknown = [r for r in wanted if r not in regimes]
    if unknown:
        report.add("FAIL", "input", f"unknown regime {', '.join(unknown)}: known regimes are "
                   f"{', '.join(regimes)}")
        return
    if aware is None and any(
        limit["from"] == "aware" for r in wanted for s in regimes[r]["stages"] for limit in s["limits"]
    ):
        report.add("FAIL", "input", "no --aware time: give the time the organisation became aware "
                   "(discovered the breach or incident)")
        return
    if values.get("now") is None:
        report.add("INFO", "input", f"now taken as {stamp(now, zone)}")
    report.passed("inputs read", before)

    before = report.fails()
    for regime_id in wanted:
        regime = regimes[regime_id]
        text = norm(regime["text"])
        for stage in regime["stages"]:
            if norm(stage["phrase"]) not in text:
                report.add("FAIL", regime_id, f"stage {stage['id']}: its phrase is not in the "
                           "regime's text, so the data is damaged: rebuild it with the extract")
    report.passed("regime data matches its source text", before)
    if report.fails() > before:
        return

    before_deadlines = report.fails()
    for regime_id in wanted:
        regime = regimes[regime_id]
        where = regime_id
        report.add("INFO", where, f"{regime['name']}. {regime['instrument']}, {regime['provision']}. "
                   f"Source: {regime['source_url']} (read {regime['read']}; {regime['licence']})")
        report.add("CHECK", where, "Confirm with your legal team whether this regime applies, who "
                   "the notification goes to, and how it counts time. These are counted deadlines, "
                   "not legal advice.")
        for note in regime.get("notes", []):
            report.add("CHECK", where, note)
        deadlines: dict[str, dt.datetime] = {}
        for stage in regime["stages"]:
            sw = f"{regime_id} {stage['id']}"
            candidates = []
            for limit in stage["limits"]:
                source = limit["from"]
                if source.startswith("stage:"):
                    previous = source.split(":", 1)[1]
                    if previous in submitted:
                        start, label = submitted[previous], f"{previous} sent {stamp(submitted[previous], zone)}"
                    else:
                        start = deadlines.get(previous)
                        label = f"the latest time {previous} may be sent"
                        report.add("CHECK", sw, f"counted from {label}; once {previous} is sent, "
                                   f"run again with --submitted {previous}=TIME")
                else:
                    start = anchors.get(source)
                    label = f"{source} {stamp(start, zone)}" if start else source
                    if start is None:
                        report.add("CHECK", sw, f"no --{source} time given, so the limit "
                                   f"{limit['after']} {limit['unit'].replace('_', ' ')} from {source} "
                                   "is not counted")
                        continue
                if start is None:
                    continue
                unit, after = limit["unit"], limit["after"]
                if unit == "hours":
                    due = start + dt.timedelta(hours=after)
                elif unit == "days":
                    due = start + dt.timedelta(days=after)
                elif unit == "months":
                    due = add_months(start, after)
                    report.add("CHECK", sw, "a month is counted to the same day of the next month "
                               "(the last day when that day does not exist): confirm how the "
                               "regime counts it")
                elif unit == "business_days":
                    due = add_business_days(start, after, holidays, zone)
                    report.add("CHECK", sw, "business days skip weekends and the --holiday dates "
                               f"given ({len(holidays)}), counted on the calendar of "
                               f"{getattr(zone, 'key', 'UTC')}; the filing cut-off time of day is "
                               "not counted")
                else:
                    report.add("FAIL", sw, f"unknown unit {unit!r} in the data")
                    continue
                noun = unit.replace("_", " ")
                if after == 1:
                    noun = noun[:-1]
                candidates.append((due, f"{after} {noun} from {label}"))
            if not candidates:
                report.add("CHECK", sw, f"{stage['name']}: no deadline counted, for want of a start time")
                continue
            due, why = min(candidates)
            deadlines[stage["id"]] = due
            report.add("INFO", sw, f"{stage['name']} due by {stamp(due, zone)}: {why}. "
                       f"Text: \"{stage['phrase']}\"")
            if stage["id"] in submitted:
                report.add("INFO", sw, f"sent {stamp(submitted[stage['id']], zone)}")
            elif due < now:
                report.add("FAIL", sw, f"{stage['name']} deadline passed {span(now - due)} ago, at "
                           f"{stamp(due, zone)}")
            else:
                report.add("INFO", sw, f"{span(due - now)} left at {stamp(now, zone)}")
    report.passed("no deadline passed", before_deadlines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--input", help="a JSON file with the values below as keys")
    parser.add_argument("--aware", help="when the organisation became aware (ISO time with zone)")
    parser.add_argument("--classified", help="when the incident was classified as major (DORA)")
    parser.add_argument("--determined", help="when the incident was determined material (SEC)")
    parser.add_argument("--now", help="the time to measure against (default: the clock)")
    parser.add_argument("--regime", action="append", help="a regime id; repeat for several")
    parser.add_argument("--submitted", action="append", help="STAGE=TIME for a stage already sent")
    parser.add_argument("--holiday", action="append", help="a non-business day, YYYY-MM-DD")
    parser.add_argument("--tz", help="also show times in this zone, for example Europe/London")
    parser.add_argument("--list", action="store_true", help="list the regimes and stop")
    args = parser.parse_args(argv)

    if args.list:
        for regime in load_data()["regimes"]:
            stages = ", ".join(s["id"] for s in regime["stages"])
            print(f"INFO {regime['id']}: {regime['name']} ({regime['provision']}); stages: {stages}")
        print("Passes: regime list read")
        return 0

    values = {k: v for k, v in vars(args).items() if k not in ("input", "list") and v is not None}
    if args.input:
        try:
            loaded = json.loads(Path(args.input).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"FAIL input: cannot read {args.input}: {exc}")
            print("Passes: none")
            return 2
        if not isinstance(loaded, dict):
            print("FAIL input: the JSON input must be an object")
            print("Passes: none")
            return 2
        for key in ("regime", "submitted", "holiday"):
            if isinstance(loaded.get(key), str):
                loaded[key] = [loaded[key]]
        values = {**loaded, **values}
    report = Report()
    run(values, report)
    return report.emit()


if __name__ == "__main__":
    sys.exit(main())
