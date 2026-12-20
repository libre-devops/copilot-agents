"""Tests for the evidence-index-check skill: the check over its good and bad indexes."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_index.py"
REFS = SKILL / "references"


def run(*args: str) -> tuple[int, list[str]]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True,
                          check=False)
    return done.returncode, done.stdout.splitlines()


def test_good_index_passes():
    code, lines = run(str(REFS / "good-index.csv"), "--today", "2026-12-20", "--control",
                      "AC-2", "AC-2(1)", "IA-2", "AU-2")
    assert code == 0, lines
    assert not [line for line in lines if line.startswith(("FAIL", "CHECK"))]
    assert lines[-1].startswith("Passes: ")


def test_bad_index_fails_for_each_defect():
    code, lines = run(str(REFS / "bad-index.csv"), "--today", "2026-12-20", "--control",
                      "AC-2", "IA-2", "AU-2", "CM-6", "SI-4")
    text = "\n".join(lines)
    assert code == 1
    for expected in ("row 2 (AC-2): no owner", "row 3 (AC-2): no location",
                     "the same evidence item is listed on row 2", "'ZZ-1' is not a control id",
                     "AC-13 is withdrawn", "stale: collected 2025-06-01",
                     "collected is '01/12/2026'", "is after 2026-12-20",
                     "FAIL SI: no evidence for 1 control(s) in scope: SI-4"):
        assert expected in text, expected


def test_item_close_to_the_limit_is_a_check(tmp_path):
    index = tmp_path / "i.csv"
    index.write_text("control_id,evidence_item,owner,location,collected\n"
                     "AC-2,Users,Identity,evidence/u.json,2026-01-10\n", encoding="utf-8")
    code, lines = run(str(index), "--today", "2026-12-20")
    assert code == 0
    assert any(line.startswith("CHECK") and "goes stale on 2027-01-11" in line for line in lines)


def test_enhancement_covered_by_its_base_only(tmp_path):
    index = tmp_path / "i.csv"
    index.write_text("control_id,evidence_item,owner,location,collected\n"
                     "AC-2,Users,Identity,evidence/u.json,2026-12-01\n", encoding="utf-8")
    code, lines = run(str(index), "--today", "2026-12-20", "--control", "AC-2", "AC-2(1)")
    assert code == 0
    assert any("evidence only through their base control: AC-2(1)" in line for line in lines)


def test_missing_columns_and_semicolons(tmp_path):
    index = tmp_path / "i.csv"
    index.write_text("control_id;evidence_item;owner\nAC-2;Users;Identity\n", encoding="utf-8")
    code, lines = run(str(index), "--today", "2026-12-20")
    assert code == 1
    assert any("missing column(s) location, collected" in line for line in lines)


def test_csf_scope(tmp_path):
    index = tmp_path / "i.csv"
    index.write_text("control_id,evidence_item,owner,location,collected\n"
                     "PR.AA-01,Users,Identity,evidence/u.json,2026-12-01\n", encoding="utf-8")
    code, lines = run(str(index), "--today", "2026-12-20", "--framework", "csf", "--control",
                      "PR.AA-01", "PR.AA-03")
    assert code == 1
    assert any("PR.AA-03" in line and line.startswith("FAIL") for line in lines)


def test_template_is_a_valid_empty_index():
    code, lines = run(str(SKILL / "assets" / "evidence-index.csv"), "--today", "2026-12-20")
    assert code == 0, lines


def test_control_list_matches_the_evidence_plan_copy():
    other = SKILL.parent / "evidence-plan" / "references" / "controls.json"
    assert (REFS / "controls.json").read_bytes() == other.read_bytes()
