"""Tests for the kql-column-check skill: the check over its good and bad examples."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_columns.py"
REFS = SKILL / "references"


def run(*args: str) -> tuple[int, str]:
    done = subprocess.run(
        [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False
    )
    return done.returncode, done.stdout


@pytest.mark.parametrize(
    ("name", "target"),
    [("good-hunt.txt", "defender"), ("good-sentinel.txt", "sentinel"),
     ("good-cases.yaml", "defender")],
)
def test_good_examples_pass(name, target):
    code, out = run(str(REFS / name), "--target", target)
    assert code == 0, out
    assert "FAIL" not in out and "CHECK" not in out
    assert out.splitlines()[-1].startswith("Passes: ")


def test_bad_hunt_fails_for_each_mistake():
    code, out = run(str(REFS / "bad-hunt.txt"), "--target", "defender")
    assert code == 1
    assert "AADSignInEventsBeta is renamed or removed: use EntraIdSignInEvents" in out
    assert "TimeGenerated is not a column of Defender advanced hunting tables" in out
    assert "ProcessCommandline is spelt ProcessCommandLine" in out
    assert "ReportID is spelt ReportId" in out
    assert '"UsbDriveMount" is an old ActionType value' in out


def test_bad_cases_fail_for_each_mistake():
    code, out = run(str(REFS / "bad-cases.yaml"), "--target", "defender")
    assert code == 1
    assert "DeviceProcessEvent is not a defender table: did you mean DeviceProcessEvents?" in out
    assert "'yesterday' is not a time" in out
    assert "ReportId (long): '4001' is not a whole number" in out
    assert "has no column 'ProcessCommandline': it is spelt ProcessCommandLine" in out
    assert "42.5 is not a whole number" in out
    assert "write JSON held in a text column as text" in out
    assert "AADSignInEventsBeta is renamed or removed" in out


def test_defender_query_in_a_workspace_flags_timestamp():
    code, out = run(str(REFS / "good-hunt.txt"), "--target", "sentinel")
    assert code == 0
    assert "CHECK query: Timestamp is not in the Azure Monitor reference" in out


def test_custom_table_is_a_check_until_given(tmp_path):
    query = tmp_path / "q.kql"
    query.write_text("Tickets_CL | where TicketState == 'Open' | project TicketId", encoding="utf-8")
    code, out = run(str(query), "--target", "sentinel")
    assert code == 0 and "CHECK query: Tickets_CL is a custom table" in out
    extra = tmp_path / "tables.json"
    extra.write_text(json.dumps({"tables": {"Tickets_CL": {"TicketId": "string"}}}), encoding="utf-8")
    code, out = run(str(query), "--target", "sentinel", "--tables", str(extra))
    assert code == 1 and "TicketState is not a column of Tickets_CL" in out


def test_rule_file_query_is_found(tmp_path):
    rule = tmp_path / "rule.yaml"
    rule.write_text(
        "display_name: x\nquery: |\n  DeviceProcessEvents\n  | project Timestamp, ReportId, "
        "DeviceId, FileNme\nalert:\n  custom_details:\n    Template: FileName\n",
        encoding="utf-8",
    )
    code, out = run(str(rule), "--target", "defender")
    assert code == 1
    assert "FileNme is not a column of DeviceProcessEvents" in out and "did you mean FileName" in out
    assert "Template" not in out


def test_names_the_query_makes_are_not_columns(tmp_path):
    query = tmp_path / "q.kql"
    query.write_text(
        "let Admins = dynamic(['a']);\n"
        "DeviceLogonEvents\n| where AccountName in (Admins)\n"
        "| parse AdditionalFields with * 'Logon:' LogonKind ' ' *\n"
        "| extend Hour = hourofday(Timestamp)\n"
        "| summarize Logons = count() by AccountName, Hour, LogonKind\n"
        "| as Result\n| project Logons, Hour, LogonKind",
        encoding="utf-8",
    )
    code, out = run(str(query), "--target", "defender")
    assert code == 0, out


def test_references_record_source_and_date():
    for name in ("tables-defender.json", "tables-sentinel.json", "renames.json"):
        data = json.loads((REFS / name).read_text(encoding="utf-8"))
        assert data["source"].startswith("https://learn.microsoft.com/")
        assert len(data["read"]) == 10
    defender = json.loads((REFS / "tables-defender.json").read_text(encoding="utf-8"))["tables"]
    assert len(defender) >= 60
    assert defender["DeviceProcessEvents"]["columns"]["Timestamp"] == "datetime"
    assert "LatestDeliveryLocation" in defender["EmailEvents"]["columns"]


def test_unreadable_file_exits_2(tmp_path):
    code, out = run(str(tmp_path / "missing.kql"), "--target", "defender")
    assert code == 2 and out.startswith("FAIL file: cannot read it")
