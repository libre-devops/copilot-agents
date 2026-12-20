"""Tests for the hunt-file skill: the check over its good and bad examples and its template."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_hunt.py"
REFS = SKILL / "references"


def run(*args: str) -> tuple[int, str]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False)
    return done.returncode, done.stdout


def test_good_hunt_and_template_pass():
    for path in (REFS / "good-hunt.yaml", SKILL / "assets" / "hunt.yaml"):
        code, out = run(str(path))
        assert code == 0, out
        assert "FAIL" not in out and "CHECK" not in out
        assert out.splitlines()[-1] == "Passes: schema, tables, time range, tactics match techniques"


def test_bad_hunt_fails_for_each_mistake():
    code, out = run(str(REFS / "bad-hunt.yaml"))
    assert code == 1
    for text in ("triage is required", "'T110' does not match", "severity: is not a key here",
                 "reads EntraIdSignInEvents but tables does not list it", "lists 'IdentityLogonEvent'",
                 "reads back 120 days", "T1110.003 sits under CredentialAccess", "promote: not given"):
        assert text in out, text


def test_more_than_thirty_days_needs_isoc(tmp_path):
    hunt = (REFS / "good-hunt.yaml").read_text(encoding="utf-8").replace("let window = 7d;", "let window = 60d;")
    path = tmp_path / "hunt.yaml"
    path.write_text(hunt, encoding="utf-8")
    code, out = run(str(path))
    assert code == 0 and "reads back 60 days: that needs the eligible ISOC licence" in out


def test_no_time_filter_is_a_check(tmp_path):
    hunt = (REFS / "good-hunt.yaml").read_text(encoding="utf-8").replace("Timestamp > ago(window) and ", "")
    path = tmp_path / "hunt.yaml"
    path.write_text(hunt, encoding="utf-8")
    code, out = run(str(path))
    assert code == 0 and "no ago() time filter" in out


def test_facts_record_their_source():
    facts = json.loads((REFS / "hunt-facts.json").read_text(encoding="utf-8"))
    assert facts["days"]["default"] == 30 and facts["days"]["fact"].startswith("Advanced hunting")
    assert "quote" not in facts["days"]
    assert facts["technique_tactics"]["map"]["T1110"] == ["CredentialAccess"]
    assert "MIT" in json.loads((REFS / "hunt.schema.json").read_text(encoding="utf-8"))["$comment"]


def test_unreadable_file_exits_2(tmp_path):
    code, out = run(str(tmp_path / "missing.yaml"))
    assert code == 2 and out.startswith("FAIL file: cannot read it")
