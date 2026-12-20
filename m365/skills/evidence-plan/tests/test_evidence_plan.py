"""Tests for the evidence-plan skill: the plan over NIST's lists, the map and its bad example."""
from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "plan.py"
REFS = SKILL / "references"

sys.path.insert(0, str(SKILL / "scripts"))
import yamlish  # noqa: E402


def run(*args: str) -> tuple[int, list[str]]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True,
                          check=False)
    return done.returncode, done.stdout.splitlines()


def test_named_controls_give_plan_rows():
    code, lines = run("--control", "AC-2", "ia-02")
    assert code == 0, lines
    text = "\n".join(lines)
    assert "INFO AC-2: Account Management: [graph]" in text
    assert "INFO IA-2:" in text
    assert "does not show that any control is met" in text
    assert lines[-1].startswith("Passes: ")


def test_enhancement_points_at_its_base_control():
    code, lines = run("--control", "AC-2(1)")
    assert code == 0
    assert any("start from the AC-2 evidence" in line for line in lines)


def test_unknown_and_withdrawn_controls_fail():
    code, lines = run("--control", "XX-9", "AC-13")
    text = "\n".join(lines)
    assert code == 1
    assert "FAIL XX-9: not an SP 800-53 Rev 5 control" in text
    assert "FAIL AC-13: withdrawn" in text


def test_baseline_lists_unmapped_controls_by_family():
    code, lines = run("--baseline", "moderate")
    assert code == 0
    assert any(line.startswith("CHECK AC:") and "no mapped evidence" in line for line in lines)
    assert any("287 control(s) in scope" in line for line in lines)


def test_scope_must_fit_the_framework():
    assert run("--framework", "csf", "--baseline", "low")[0] == 1
    assert run("--framework", "800-53", "--function", "Protect")[0] == 1
    assert run("--framework", "800-53")[0] == 1
    assert run("--framework", "csf", "--function", "Nonsense")[0] == 1


def test_csf_function_writes_an_index(tmp_path):
    out = tmp_path / "plan.csv"
    code, lines = run("--framework", "csf", "--function", "Protect", "--csv", str(out))
    assert code == 0, lines
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    assert rows and rows[0]["control_id"].startswith("PR.")
    assert list(rows[0]) == ["control_id", "evidence_item", "owner", "location", "collected",
                             "method", "collect", "source", "notes"]


def test_bad_map_fails_for_each_mistake():
    code, lines = run("--control", "IA-2", "--map", str(REFS / "bad-evidence-map.yaml"))
    text = "\n".join(lines)
    assert code == 1
    for expected in ("AC-13: not a current", "'PR.AA-99' is not a current", "method 'email'",
                     "must be an https URL", "`verified` must be a date", "no `verify` term",
                     "needs an `evidence` list"):
        assert expected in text


def test_map_is_complete_and_verified():
    emap = yamlish.load((REFS / "evidence-map.yaml").read_text(encoding="utf-8"))
    controls = json.loads((REFS / "controls.json").read_text(encoding="utf-8"))["frameworks"]
    for control, entry in emap["controls"].items():
        assert control in controls["800-53"]["controls"]
        for sub in entry["csf"]:
            assert sub in controls["csf"]["controls"]
        for item in entry["evidence"]:
            assert str(item["verified"]) != "UNVERIFIED" or item["method"] == "record", item


def test_controls_data_records_its_sources():
    raw = (REFS / "controls.json").read_text(encoding="utf-8")
    assert "\u2014" not in raw and "\u2013" not in raw
    data = json.loads(raw)
    assert data["read"] and "Public domain" in data["licence"]
    assert all(s["url"].startswith("https://") and len(s["sha256"]) == 64 for s in data["sources"])
    fw = data["frameworks"]["800-53"]["controls"]
    assert sum(1 for v in fw.values() if "moderate" in v["baselines"]) == 287


def test_yamlish_matches_pyyaml_on_the_maps():
    yaml = pytest.importorskip("yaml")
    for name in ("evidence-map.yaml", "bad-evidence-map.yaml"):
        text = (REFS / name).read_text(encoding="utf-8")
        assert yamlish.load(text) == yaml.safe_load(text), name
