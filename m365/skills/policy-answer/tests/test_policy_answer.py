"""Tests for the policy-answer skill: search, exact clause lookup and the library check."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "find_clause.py"
REFS = SKILL / "references"
EXAMPLE = REFS / "policy-example-information-security.md"


def run(*args: str) -> tuple[int, list[str]]:
    done = subprocess.run(
        [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False
    )
    return done.returncode, done.stdout.splitlines()


def clauses(lines: list[str]) -> list[str]:
    return [line.split(": ", 1)[1].split(" (", 1)[0] for line in lines if line.startswith("INFO clause")]


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("can I use a USB stick on my laptop", "ISP 4.2"),
        ("someone emailed asking for my password", "ISP 2.3"),
        ("I lost my phone", "ISP 4.3"),
        ("a supplier wants to change their bank details", "ISP 3.2"),
        ("can I paste confidential information into ChatGPT", "ISP 6.2"),
        ("how do I get an exception", "ISP 7.1"),
    ],
)
def test_search_finds_the_clause_first(question, expected):
    code, lines = run(question, "--today", "2026-12-20")
    assert code == 0
    assert clauses(lines)[0] == expected, lines


def test_search_carries_the_example_warning():
    _, lines = run("USB stick", "--today", "2026-12-20")
    assert any("EXAMPLE policy" in line and line.startswith("CHECK") for line in lines)


def test_question_with_no_match():
    code, lines = run("what is on the canteen menu")
    assert code == 0
    assert any("no clause shares a word" in line for line in lines)
    assert not clauses(lines)


def test_clause_lookup_is_exact():
    code, lines = run("--clause", "isp", "3.2")
    assert code == 0
    assert lines[0] == (
        "INFO clause: ISP 3.2 (policy-example-information-security.md, version 1.0): A request to "
        "change payment or bank details is confirmed by phone, using a number already on record, "
        "before any payment is made."
    )


def test_unknown_clause_fails():
    code, lines = run("--clause", "ISP", "9.9")
    assert code == 1
    assert lines[0] == "FAIL clause: 'ISP 9.9' is not in the library: never cite it"


def test_example_library_is_well_formed():
    code, lines = run("--check-library", "--today", "2026-12-20")
    assert code == 0
    assert not [line for line in lines if line.startswith("FAIL")]
    assert any("19 clause(s)" in line for line in lines)


def test_bad_policy_fails_the_check():
    code, lines = run("--check-library", "--file", str(REFS / "example-bad-policy.md"),
                      "--today", "2026-12-20")
    text = "\n".join(lines)
    assert code == 1
    assert "FAIL example-bad-policy.md: no `Policy id:` line in the header" in text
    assert "FAIL example-bad-policy.md: clause 1.1 on line 9 repeats line 7" in text
    assert "CHECK example-bad-policy.md: line 11 is outside any numbered clause" in text
    assert "review date 2024-01-01 has passed" in text


def test_duplicate_policy_id(tmp_path):
    copy = tmp_path / "policy-copy.md"
    copy.write_text(EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
    code, lines = run("--check-library", "--file", str(EXAMPLE), "--file", str(copy),
                      "--today", "2026-12-20")
    assert code == 1
    assert any("policy id ISP is also used by" in line for line in lines)


def test_wrapped_clause_is_read_whole():
    _, lines = run("--clause", "ISP", "1.1")
    assert lines[0].endswith("including staff, contractors and guests.")


def test_no_library_exits_2(tmp_path):
    code, lines = run("anything", "--file", str(tmp_path / "missing.md"))
    assert code == 2


def test_source_header_is_cited(tmp_path):
    policy = tmp_path / "policy-remote.md"
    policy.write_text(
        "# Remote working policy\n\nPolicy id: RWP\nVersion: 3.0\nOwner: IT\nReview by: 2099-01-31\n"
        "Source: Remote working policy, Policies library\n\n## 2. Devices\n\n"
        "2.1 Staff use a managed laptop for remote work.\n",
        encoding="utf-8",
    )
    code, out = run("--file", str(policy), "can I work remotely on my own laptop")
    assert code == 0
    assert any("RWP 2.1 (Remote working policy, Policies library, version 3.0)" in line for line in out)
    code, out = run("--check-library", "--file", str(policy))
    assert code == 0 and not any(line.startswith("FAIL") for line in out)
