"""Tests for the notification-clock skill: deadline arithmetic, the data's integrity, examples."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "clock.py"
DATA = SKILL / "references" / "regimes.json"


def run(*args: str) -> tuple[int, list[str]]:
    done = subprocess.run(
        [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False
    )
    return done.returncode, done.stdout.splitlines()


def due(lines: list[str], where: str) -> str:
    for line in lines:
        if line.startswith(f"INFO {where}:") and " due by " in line:
            return line.split(" due by ", 1)[1].split(" UTC", 1)[0]
    raise AssertionError(f"no deadline for {where}: {lines}")


def test_good_run_has_no_fail():
    code, lines = run("--input", str(SKILL / "references" / "good-run.json"))
    assert code == 0, lines
    assert not [line for line in lines if line.startswith("FAIL")]
    assert lines[-1] == ("Passes: inputs read, regime data matches its source text, "
                         "no deadline passed or missed")


def test_late_run_fails_each_passed_deadline():
    code, lines = run("--input", str(SKILL / "references" / "bad-run-late.json"))
    assert code == 1
    fails = [line for line in lines if line.startswith("FAIL")]
    assert len(fails) == 3
    assert any(line.startswith("FAIL nis2 early-warning") for line in fails)


def test_bad_input_fails_without_counting():
    code, lines = run("--input", str(SKILL / "references" / "bad-run-input.json"))
    assert code == 1
    assert lines[0].startswith("FAIL input: --aware '18/12/2026 09:30' is not an ISO time")
    assert lines[-1] == "Passes: none"


def test_every_regime_carries_the_legal_check():
    code, lines = run("--aware", "2026-12-18T09:30:00Z", "--now", "2026-12-18T09:31:00Z")
    data = json.loads(DATA.read_text(encoding="utf-8"))
    for regime in data["regimes"]:
        assert any(
            line.startswith(f"CHECK {regime['id']}: Confirm with your legal team") for line in lines
        ), regime["id"]


def test_gdpr_is_72_hours_from_awareness():
    _, lines = run("--aware", "2026-12-18T09:30:00+01:00", "--regime", "gdpr-eu",
                   "--now", "2026-12-18T10:00:00Z")
    assert due(lines, "gdpr-eu authority") == "2026-12-21 08:30"


def test_nis2_final_report_counts_from_the_notification_sent():
    _, lines = run("--aware", "2026-01-31T10:00:00Z", "--regime", "nis2",
                   "--submitted", "incident-notification=2026-01-31T12:00:00Z",
                   "--now", "2026-01-31T13:00:00Z")
    assert due(lines, "nis2 early-warning") == "2026-02-01 10:00"
    # One month from 31 January is the last day of February.
    assert due(lines, "nis2 final-report") == "2026-02-28 12:00"


def test_dora_initial_takes_the_earlier_limit():
    _, lines = run("--aware", "2026-12-18T09:00:00Z", "--classified", "2026-12-18T10:00:00Z",
                   "--regime", "dora", "--now", "2026-12-18T10:30:00Z")
    assert due(lines, "dora initial-notification") == "2026-12-18 14:00"
    _, lines = run("--aware", "2026-12-18T09:00:00Z", "--classified", "2026-12-19T08:00:00Z",
                   "--regime", "dora", "--now", "2026-12-18T10:30:00Z")
    assert due(lines, "dora initial-notification") == "2026-12-19 09:00"


def test_dora_without_classification_counts_awareness_only():
    _, lines = run("--aware", "2026-12-18T09:00:00Z", "--regime", "dora",
                   "--now", "2026-12-18T10:30:00Z")
    assert due(lines, "dora initial-notification") == "2026-12-19 09:00"
    assert any("no --classified time given" in line for line in lines)


def test_hipaa_is_60_calendar_days():
    _, lines = run("--aware", "2026-11-01T00:00:00Z", "--regime", "hipaa",
                   "--now", "2026-11-02T00:00:00Z")
    assert due(lines, "hipaa individuals") == "2026-12-31 00:00"


@pytest.mark.parametrize(
    ("determined", "holidays", "expected"),
    [
        # Wednesday: four business days after is the following Tuesday.
        ("2026-12-16T15:00:00Z", [], "2026-12-22"),
        # Saturday: the period starts on, and includes, Monday.
        ("2026-12-19T15:00:00Z", [], "2026-12-24"),
        # A holiday inside the period is skipped.
        ("2026-12-21T15:00:00Z", ["2026-12-25"], "2026-12-28"),
    ],
)
def test_sec_business_days(determined, holidays, expected):
    args = ["--determined", determined, "--regime", "sec-8k-1.05", "--now", "2026-12-16T00:00:00Z"]
    for holiday in holidays:
        args += ["--holiday", holiday]
    _, lines = run(*args)
    assert due(lines, "sec-8k-1.05 form-8k") == f"{expected} 23:59"


def test_sec_without_determination_counts_nothing():
    code, lines = run("--aware", "2026-12-16T15:00:00Z", "--regime", "sec-8k-1.05",
                      "--now", "2026-12-16T16:00:00Z")
    assert code == 0
    assert any("no --determined time given" in line for line in lines)
    assert not any(" due by " in line for line in lines)


def test_time_without_zone_is_refused():
    code, lines = run("--aware", "2026-12-18T09:30:00", "--regime", "gdpr-eu")
    assert code == 1
    assert "has no zone" in lines[0]


def test_unknown_regime_is_refused():
    code, lines = run("--aware", "2026-12-18T09:30:00Z", "--regime", "pci")
    assert code == 1
    assert "unknown regime 'pci'" in lines[0]


def test_unreadable_input_exits_2(tmp_path):
    path = tmp_path / "run.json"
    path.write_text("{not json", encoding="utf-8")
    code, lines = run("--input", str(path))
    assert code == 2


def test_every_stage_phrase_is_in_its_verbatim_text():
    data = json.loads(DATA.read_text(encoding="utf-8"))
    assert {r["id"] for r in data["regimes"]} == {
        "gdpr-eu", "uk-gdpr", "nis2", "dora", "hipaa", "sec-8k-1.05"
    }
    for regime in data["regimes"]:
        text = re.sub(r"\s+", " ", regime["text"])
        for key in ("source_url", "licence", "read", "provision", "instrument"):
            assert regime[key], (regime["id"], key)
        for stage in regime["stages"]:
            assert stage["phrase"] in text, (regime["id"], stage["id"])
            for limit in stage["limits"]:
                assert limit["unit"] in ("hours", "days", "months", "business_days")


def test_damaged_data_is_caught(tmp_path, monkeypatch):
    data = json.loads(DATA.read_text(encoding="utf-8"))
    data["regimes"][0]["stages"][0]["phrase"] = "not later than 96 hours"
    damaged = tmp_path / "regimes.json"
    damaged.write_text(json.dumps(data), encoding="utf-8")
    sys.path.insert(0, str(SKILL / "scripts"))
    import clock

    monkeypatch.setattr(clock, "DATA", damaged)
    report = clock.Report()
    clock.run({"aware": "2026-12-18T09:30:00Z", "regime": ["gdpr-eu"],
               "now": "2026-12-18T10:00:00Z"}, report)
    assert any("data is damaged" in line for line in report.lines["FAIL"])


def test_list():
    code, lines = run("--list")
    assert code == 0
    assert len([line for line in lines if line.startswith("INFO")]) == 6
