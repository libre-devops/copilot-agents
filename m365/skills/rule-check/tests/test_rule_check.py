"""Tests for the rule-check skill: the check over its good and bad examples and its templates."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_rule.py"
REFS = SKILL / "references"
sys.path.insert(0, str(SKILL / "scripts"))

from schema_lite import validate  # noqa: E402


def run(*args: str) -> tuple[int, str]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False)
    return done.returncode, done.stdout


@pytest.mark.parametrize("path", [
    REFS / "good-xdr-rule.yaml", REFS / "good-sentinel-rule.yaml", REFS / "good-sentinel-arm.json",
    SKILL / "assets" / "xdr-rule.yaml", SKILL / "assets" / "sentinel-rule.yaml",
])
def test_good_rules_pass(path):
    code, out = run(str(path))
    assert code == 0, out
    assert "FAIL" not in out and "CHECK" not in out
    assert out.splitlines()[-1].startswith("Passes: ")


def test_bad_xdr_rule():
    code, out = run(str(REFS / "bad-xdr-rule.yaml"))
    assert code == 1
    for text in ("'critical' is not one of", "recomended_actions: is not a key here: did you mean recommended_actions?",
                 "has a comment", "cannot use join, union or externaldata", "reads 2 tables",
                 "AccountName is not in the query's output", "no metadata block", "the output has no ReportId",
                 "T1105 sits under CommandAndControl"):
        assert text in out, text


def test_bad_sentinel_template():
    code, out = run(str(REFS / "bad-sentinel-rule.yaml"))
    assert code == 1
    for text in ("'password-spray' must be a GUID", "format X.Y.Z", "'Critical' must be one of",
                 "'queryPeriod' should be greater than or equal to 'queryFrequency'", "triggerOperator: must be one of",
                 "search * or union *", "'UPN' is not an identifier of Account", "Account needs one of",
                 "customDetails.Failed-Count", "has 4 {{column}} placeholders", "T1059 needs one of its tactics"):
        assert text in out, text


def test_bad_sentinel_arm():
    code, out = run(str(REFS / "bad-sentinel-arm.json"))
    assert code == 1
    for text in ("suppressionDuration is required", "'Critical' is not one of", "did you mean AllEntities?",
                 "'1h' is not an ISO 8601 duration", "lastModifiedUtc: is read-only",
                 "queryFrequncy: is not a property", "AccountUpn is not in the query's output"):
        assert text in out, text


def test_long_lookback_needs_hourly_runs(tmp_path):
    rule = (REFS / "good-sentinel-rule.yaml").read_text(encoding="utf-8")
    rule = rule.replace("queryFrequency: 1h", "queryFrequency: 30m").replace("queryPeriod: 1h", "queryPeriod: 2d")
    path = tmp_path / "rule.yaml"
    path.write_text(rule, encoding="utf-8")
    code, out = run(str(path))
    assert code == 1 and "the 'queryFrequency' should be greater than or equal to 1 hour" in out


def test_schedule_out_of_range(tmp_path):
    rule = (REFS / "good-sentinel-rule.yaml").read_text(encoding="utf-8")
    path = tmp_path / "rule.yaml"
    path.write_text(rule.replace("queryFrequency: 1h", "queryFrequency: 1m"), encoding="utf-8")
    code, out = run(str(path))
    assert code == 1 and "from 5 minutes to 14 days" in out


def test_nrt_table_must_be_supported(tmp_path):
    rule = (REFS / "good-xdr-rule.yaml").read_text(encoding="utf-8")
    rule = rule.replace("frequency: PT1H", "frequency: PT0S").replace("DeviceProcessEvents", "DeviceTvmSoftwareInventory")
    path = tmp_path / "rule.yaml"
    path.write_text(rule, encoding="utf-8")
    code, out = run(str(path))
    assert code == 1 and "DeviceTvmSoftwareInventory is not a table Continuous (NRT) frequency supports" in out


def test_time_filter_longer_than_lookback(tmp_path):
    rule = (REFS / "good-xdr-rule.yaml").read_text(encoding="utf-8")
    rule = rule.replace('| where FileName =~ "certutil.exe"', '| where Timestamp > ago(1d) and FileName =~ "certutil.exe"')
    path = tmp_path / "rule.yaml"
    path.write_text(rule, encoding="utf-8")
    code, out = run(str(path))
    assert code == 0 and "filters back 24 hours but the lookback is four hours" in out


def test_arm_expressions_are_not_checked(tmp_path):
    data = json.loads((REFS / "good-sentinel-arm.json").read_text(encoding="utf-8"))
    data["resources"][0]["properties"]["severity"] = "[parameters('severity')]"
    path = tmp_path / "rule.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    code, out = run(str(path))
    assert code == 0 and "severity: an ARM expression" in out


def test_unknown_layout_and_unreadable_file(tmp_path):
    path = tmp_path / "x.yaml"
    path.write_text("hello: world\n", encoding="utf-8")
    code, out = run(str(path))
    assert code == 1 and "cannot tell the layout" in out
    code, out = run(str(tmp_path / "missing.yaml"))
    assert code == 2 and out.startswith("FAIL file: cannot read it")


@pytest.mark.parametrize(("data", "schema", "message"), [
    (5, {"type": "string"}, "must be string"),
    ({"a": 1}, {"type": "object", "required": ["b"]}, "b is required"),
    ({"colour": 1}, {"type": "object", "properties": {"color": {}}, "additionalProperties": False}, "did you mean color?"),
    ([1, 1], {"type": "array", "uniqueItems": True}, "listed twice"),
    ("x", {"$ref": "#/$defs/n", "$defs": {"n": {"type": "integer"}}}, "must be integer"),
    ({}, {"anyOf": [{"required": ["a"]}, {"required": ["b"]}]}, "a is required"),
    ("T1", {"oneOf": [{"pattern": "^T\\d{4}$"}, {"type": "object"}]}, "does not match"),
])
def test_schema_lite(data, schema, message):
    assert any(message in text for _, text in validate(data, schema))


def test_references_record_their_source():
    for path in REFS.glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        if path.name.startswith(("good-", "bad-")):
            continue
        assert "source" in data or "$comment" in data, path.name


def test_every_copy_of_shared_scripts_is_the_same():
    skills = SKILL.parent
    for name in ("yamlish.py", "schema_lite.py"):
        copies = list(skills.glob(f"*/scripts/{name}"))
        assert copies, name
        digests = {hashlib.sha256(p.read_bytes()).hexdigest() for p in copies}
        assert len(digests) == 1, f"{name} copies differ: {[str(p) for p in copies]}"
