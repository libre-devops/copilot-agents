"""Tests for the stakeholder-messages skill: audience rules and the fact check over the examples."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_messages.py"
REFS = SKILL / "references"
SOURCE = ["--source", str(REFS / "source-triage-note.md")]


def run(*args: str) -> tuple[int, list[str]]:
    done = subprocess.run(
        [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False
    )
    return done.returncode, done.stdout.splitlines()


@pytest.mark.parametrize(
    ("audience", "draft"),
    [("staff", "good-staff.md"), ("executive", "good-executive.md"), ("customer", "good-customer.md")],
)
def test_good_drafts_pass(audience, draft):
    code, lines = run("--audience", audience, *SOURCE, "--draft", str(REFS / draft))
    assert code == 0, lines
    assert not [line for line in lines if line.startswith(("FAIL", "CHECK"))]


def test_bad_customer_statement():
    code, lines = run("--audience", "customer", *SOURCE, "--draft", str(REFS / "bad-customer.md"))
    text = "\n".join(lines)
    assert code == 1
    for expected in (
        "FAIL marker: the first line must start 'Draft for legal review'",
        "FAIL placeholder:",
        "FAIL fact number: '40'",
        "FAIL technical detail: '203.0.113.45' (ip)",
        "FAIL wording (speculation): 'probably'",
        "FAIL wording (blame): 'human error'",
        "FAIL wording (minimising): 'no customer data', 'fully contained'",
        "CHECK technical detail: 'j.doe@example.com' is an email address",
    ):
        assert expected in text, expected


def test_bad_staff_message():
    code, lines = run("--audience", "staff", *SOURCE, "--draft", str(REFS / "bad-staff.md"))
    text = "\n".join(lines)
    assert code == 1
    assert "FAIL sections: no '## What it means for you' section" in text
    assert "FAIL fact date: '19 December 2026'" in text
    assert "FAIL fact number: '200'" in text
    assert "FAIL wording (blame): 'fell for'" in text


def test_templates_fail_until_filled():
    rules = json.loads((REFS / "audience-rules.json").read_text(encoding="utf-8"))
    for audience, rule in rules["audiences"].items():
        code, lines = run("--audience", audience, *SOURCE, "--draft", str(SKILL / "assets" / rule["template"]))
        assert code == 1
        assert any(line.startswith("FAIL placeholder") for line in lines)
        assert not any(line.startswith(("FAIL sections", "FAIL marker")) for line in lines), audience


def test_word_limit(tmp_path):
    draft = tmp_path / "long.md"
    draft.write_text((REFS / "good-customer.md").read_text(encoding="utf-8")
                     + "\n" + "We are still investigating. " * 40, encoding="utf-8")
    code, lines = run("--audience", "customer", *SOURCE, "--draft", str(draft))
    assert code == 1
    assert any(line.startswith("FAIL length:") and "house limit of 150" in line for line in lines)


def test_minimising_words_pass_when_the_source_says_so(tmp_path):
    source = tmp_path / "note.md"
    source.write_text("Incident 9. Forensics found no data was taken.\n", encoding="utf-8")
    draft = tmp_path / "staff.md"
    draft.write_text(
        "Subject: Update\n\n## What happened\n\nIncident 9 is closed. No data was taken.\n\n"
        "## What it means for you\n\nNothing.\n\n## What you need to do\n\n- Nothing.\n\n"
        "## Where to ask\n\nThe service desk.\n",
        encoding="utf-8",
    )
    code, lines = run("--audience", "staff", "--source", str(source), "--draft", str(draft))
    assert code == 0, lines


def test_rules_are_complete():
    rules = json.loads((REFS / "audience-rules.json").read_text(encoding="utf-8"))
    assert set(rules["audiences"]) == {"staff", "executive", "customer"}
    assert rules["audiences"]["customer"]["marker"] == "Draft for legal review"
    for rule in rules["audiences"].values():
        assert (SKILL / "assets" / rule["template"]).is_file()
        assert rule["max_words"] > 0 and rule["sections"]


def test_factcheck_copies_match():
    sibling = SKILL.parent / "incident-brief" / "scripts" / "factcheck.py"
    if sibling.exists():
        assert sibling.read_bytes() == (SKILL / "scripts" / "factcheck.py").read_bytes()


def test_unreadable_file_exits_2(tmp_path):
    code, _ = run("--audience", "staff", "--source", str(tmp_path / "x.md"), "--draft", str(REFS / "good-staff.md"))
    assert code == 2
