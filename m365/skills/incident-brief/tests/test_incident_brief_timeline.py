"""Tests for the incident-brief timeline: headers, time reading, the checks and the output order."""
from __future__ import annotations

import datetime as dt
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "timeline.py"
BRIEF = SKILL / "scripts" / "check_brief.py"
REFS = SKILL / "references"
GOOD = [str(REFS / f"timeline-good-{n}.md") for n in ("channel", "meeting", "record")]
BAD = [str(REFS / f"timeline-bad-{n}.md") for n in ("channel", "record", "note")]
HEADER = "kind: note\ntitle: Test note\nauthor: Ana Ruiz\ndate: 18 Dec 2026\n\n"

sys.path.insert(0, str(SKILL / "scripts"))
import timeline  # noqa: E402


def run(*args: str, script: Path = SCRIPT) -> tuple[int, list[str]]:
    done = subprocess.run(
        [sys.executable, str(script), *args], capture_output=True, text=True, check=False
    )
    return done.returncode, done.stdout.splitlines()


def entries(tmp_path: Path, body: str, tz: str | None = None, header: str = HEADER):
    path = tmp_path / "source.md"
    path.write_text(header + body, encoding="utf-8")
    report = timeline.Report()
    return timeline.check([path], tz, 24, report), report


def findings(lines: list[str]) -> list[str]:
    return [line for line in lines if line.startswith(("FAIL", "CHECK"))]


def test_good_sources_build_a_clean_timeline():
    code, lines = run(*GOOD)
    assert code == 0, lines
    assert not findings(lines)
    assert lines[0] == "| Time (UTC) | Event | Source | Kind | Author | Written as |"
    rows = [line for line in lines if line.startswith("| 2026")]
    assert len(rows) == 11
    assert rows == sorted(rows, key=lambda r: r.split("|")[1])
    recap = "| 2026-12-18 10:05 | Password reset and sessions revoked | Incident 4821 bridge call recap"
    assert recap in "\n".join(rows)
    assert "INFO agreement: events at the same time in more than one source: 1" in lines
    assert lines[-1].startswith("Passes: headers, time zones")


def test_bad_sources_report_each_problem():
    code, lines = run(*BAD)
    text = "\n".join(lines)
    assert code == 1
    for expected in (
        "FAIL timeline-bad-note.md: header: no 'author'",
        "CHECK timeline-bad-channel.md: no time zone on line(s) 9, 10, 11, 12: read as UTC",
        "CHECK timeline-bad-channel.md line 12: the time goes back from 23:50 to 00:15",
        "CHECK same event: 'inbox rule created' is at 2026-12-18 09:20 UTC in 'Incident 4821 record'"
        " and 2026-12-18 10:20 UTC in 'Incident 4821 channel': 1 h apart, a whole number of hours",
        "CHECK timeline-bad-record.md line 10: 2025-12-18 09:31 UTC is more than 24 hours outside",
    ):
        assert expected in text, expected
    assert "handover to the evening shift" not in text
    assert lines[-1] == "Passes: none"


def test_findings_and_passes_are_the_last_lines():
    _, lines = run(*BAD)
    first = next(i for i, line in enumerate(lines) if line.startswith(("FAIL", "CHECK", "INFO")))
    assert all(line.startswith(("FAIL", "CHECK", "INFO", "Passes:")) for line in lines[first:])
    assert not any(line.startswith("|") for line in lines[first:])


def test_out_writes_the_table_to_a_file(tmp_path):
    out = tmp_path / "timeline.md"
    code, lines = run(*GOOD, "--out", str(out))
    assert code == 0
    assert not any(line.startswith("|") for line in lines)
    assert f"INFO timeline: written to {out}" in lines
    assert out.read_text(encoding="utf-8").count("\n| 2026-12-18") == 11


def test_fixed_offset_tz_resolves_the_zone_mix_up():
    code, lines = run(BAD[0], BAD[1], "--tz", "+01:00")
    text = "\n".join(lines)
    assert code == 0
    assert "read as +01:00 from --tz" in text
    assert "CHECK same event" not in text


def test_iana_tz():
    try:
        timeline.zone_from_text("Europe/Berlin")
    except ValueError:
        pytest.skip("no time zone data in this Python")
    code, lines = run(BAD[0], BAD[1], "--tz", "Europe/Berlin")
    assert code == 0
    assert "CHECK same event" not in "\n".join(lines)


def test_unknown_tz_fails_and_reads_utc():
    code, lines = run(GOOD[0], "--tz", "Not/AZone")
    assert code == 1
    assert any(line.startswith("FAIL --tz: 'Not/AZone'") for line in lines)


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("2026-12-18T09:12:00Z sign-in", "2026-12-18 09:12"),
        ("2026-12-18T09:12:00+01:00 sign-in", "2026-12-18 08:12"),
        ("2026-12-18 09:12:30.250Z sign-in", "2026-12-18 09:12:30"),
        ("2026-12-18 09:12 UTC sign-in", "2026-12-18 09:12"),
        ("[10:12 CET] Priya Shah: sign-in", "2026-12-18 09:12"),
        ("4:12 PM EST sign-in", "2026-12-18 21:12"),
        ("12:05 am GMT sign-in", "2026-12-18 00:05"),
        ("10:12 UTC+1 sign-in", "2026-12-18 09:12"),
        ("09:12 (UTC-05:00) sign-in", "2026-12-18 14:12"),
        ("Sent: Friday, December 18, 2026 9:41 AM GMT", "2026-12-18 09:41"),
        ("19 Dec 2026 at 23:30 PST sign-in", "2026-12-20 07:30"),
        ("on 17 December at 08:00 UTC sign-in", "2026-12-17 08:00"),
    ],
)
def test_time_forms(tmp_path, line, expected):
    found, report = entries(tmp_path, line + "\n")
    assert [timeline.stamp(e.when) for e in found] == [expected], report.lines
    assert not report.lines["CHECK"], report.lines


def test_event_text_drops_the_time_and_date(tmp_path):
    found, _ = entries(tmp_path, "- Sent: Friday, December 18, 2026 9:41 AM GMT to the finance manager\n"
                                 "- Priya Shah reset the password at 10:05 UTC, and revoked sessions\n")
    assert [e.event for e in found] == ["Sent: to the finance manager",
                                        "Priya Shah reset the password, and revoked sessions"]


def test_date_line_sets_the_day(tmp_path):
    found, _ = entries(tmp_path, "## 19 Dec 2026\n\n- 01:10 UTC rule removed\n")
    assert timeline.stamp(found[0].when) == "2026-12-19 01:10"
    assert "date from the line above" in found[0].notes


def test_not_times(tmp_path):
    found, report = entries(tmp_path, "- from 203.0.113.45 and fe80::1:23\n- ratio 3:1\n- 25:00 UTC\n")
    assert found == []
    assert any("no line holds a clock time" in line for line in report.lines["CHECK"])


def test_ambiguous_zone_is_not_guessed(tmp_path):
    found, report = entries(tmp_path, "09:12 CST sign-in\n")
    assert timeline.stamp(found[0].when) == "2026-12-18 09:12"
    assert any("CST can mean more than one zone: read as UTC" in line for line in report.lines["CHECK"])


def test_header_zone_is_used_without_a_check(tmp_path):
    header = HEADER.replace("\n\n", "\nzone: CET\n\n")
    found, report = entries(tmp_path, "10:12 sign-in\n", header=header)
    assert timeline.stamp(found[0].when) == "2026-12-18 09:12"
    assert not report.lines["CHECK"]


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("# Notes\n\n09:12 UTC sign-in\n", "no header block"),
        ("kind: chat\ntitle: T\nauthor: A\ndate: 18 Dec 2026\n\n09:12 UTC x\n", "kind 'chat' is not one of"),
        ("kind: note\ntitle: T\nauthor: A\ndate: last Friday\n\n09:12 UTC x\n", "date 'last Friday'"),
        ("kind: note\ntitle: T\nauthor: A\ndate: 18 Dec 2026\nzone: IST\n\n09:12 x\n", "'IST' can mean more"),
        ("kind: note\nauthor: A\ndate: 18 Dec 2026\n\n09:12 UTC x\n", "no 'title'"),
    ],
)
def test_header_problems_fail(tmp_path, text, problem):
    path = tmp_path / "source.md"
    path.write_text(text, encoding="utf-8")
    code, lines = run(str(path))
    assert code == 1
    assert any(line.startswith("FAIL source.md") and problem in line for line in lines), lines


def test_header_between_rules():
    text = "---\nkind: mail\ntitle: T\nauthor: A\ndate: 2026-12-18\n---\n09:00 UTC x\n"
    header, body = timeline.read_header(text)
    assert header == {"kind": "mail", "title": "T", "author": "A", "date": "2026-12-18"}
    assert body == [(7, "09:00 UTC x")]


def test_unreadable_file_exits_2(tmp_path):
    code, lines = run(str(tmp_path / "missing.md"))
    assert code == 2
    assert lines[-1] == "Passes: none"


def test_brief_cites_a_header_source(tmp_path):
    out = tmp_path / "timeline.md"
    run(*GOOD, "--out", str(out))
    draft = tmp_path / "brief.md"
    draft.write_text(
        "# Incident brief\n\n## What happened\n\nAt 09:12 UTC on 18 Dec 2026 someone signed in as "
        "j.doe@example.com from 203.0.113.45.\n\n## What we know\n\n- An inbox rule was created at "
        "09:20 UTC.\n- The password was reset and sessions revoked at 10:05 UTC.\n\n"
        "## What we do not know yet\n\n- Whether the 14 recipients acted on the messages.\n\n"
        "## What we are doing\n\n- Ana Ruiz is updating the finance manager.\n\n"
        "## What we need from you\n\n- Nothing at this time.\n\n## Who reached each conclusion\n\n"
        "| Conclusion | Reached by | Where |\n|---|---|---|\n"
        "| Reset and revoke agreed | Tom Okafor "
        "| Incident 4821 bridge call recap, Tom Okafor, 18 Dec 2026 |\n",
        encoding="utf-8",
    )
    sources = [a for path in GOOD for a in ("--source", path)]
    code, lines = run(*sources, "--source", str(out), "--draft", str(draft), script=BRIEF)
    assert code == 0, lines
    assert ("INFO source timeline-good-meeting.md: 'meeting': 'Incident 4821 bridge call recap', "
            "'Tom Okafor', '18 Dec 2026'") in lines


def test_duration_wording():
    assert timeline.duration(dt.timedelta(hours=1)) == "1 h"
    assert timeline.duration(dt.timedelta(days=2, minutes=5)) == "2 days 5 min"
