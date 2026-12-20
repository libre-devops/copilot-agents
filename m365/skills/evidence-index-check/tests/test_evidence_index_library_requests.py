"""Tests for the evidence-index-check skill: the evidence library and auditor request checks."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_index.py"
REFS = SKILL / "references"
SCOPE = ["--today", "2026-12-20", "--control", "AC-2", "AC-2(1)", "IA-2", "AU-2"]
INDEX_HEAD = "control_id,evidence_item,owner,location,collected\n"


def run(*args: str) -> tuple[int, list[str]]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True,
                          check=False)
    return done.returncode, done.stdout.splitlines()


def findings(lines: list[str]) -> list[str]:
    return [line for line in lines if line.startswith(("FAIL", "CHECK"))]


def test_good_library_and_requests_pass():
    code, lines = run(str(REFS / "good-index.csv"), *SCOPE, "--library",
                      str(REFS / "good-library.csv"), "--requests", str(REFS / "good-requests.csv"))
    assert code == 0, lines
    assert not findings(lines), lines
    assert "library listing matches the index" in lines[-1]
    assert "every requested control has current evidence" in lines[-1]
    assert any(line.startswith("INFO request 1 (AC-2)") and "auditor@example.com on 2026-12-15"
               in line for line in lines)


def test_bad_library_findings():
    code, lines = run(str(REFS / "good-index.csv"), *SCOPE, "--library",
                      str(REFS / "bad-library.csv"))
    text = "\n".join(lines)
    assert code == 1
    for expected in (
        "FAIL row 6 (AU-2): 'evidence/AU-2/audit-config.txt' is not in the evidence library",
        "CHECK row 5 (IA-2): the library file was modified on 2026-12-14 by 'Sam Taylor', after "
        "the evidence date 2026-12-02",
        "CHECK library row 6: 'AU-2 audit retention settings.xlsx' is named for AU-2 and is not "
        "in the index",
        "5 index location(s) compared, 4 found",
    ):
        assert expected in text, expected


def test_bad_requests_findings():
    code, lines = run(str(REFS / "good-index.csv"), *SCOPE, "--requests",
                      str(REFS / "bad-requests.csv"))
    text = "\n".join(lines)
    assert code == 1
    for expected in (
        "FAIL request 1 (SC-7): no evidence in the index (requested by auditor@example.com on "
        "2026-12-15), due 2027-01-29",
        "FAIL request 5 (ZZ-9): ZZ-9 is not a control id",
        "CHECK request 2 (AC-2): due 2026-12-22, in 2 day(s)",
        "CHECK request 3 (AU-2): due 2026-12-10 has passed",
        "CHECK request 4: names no control id",
    ):
        assert expected in text, expected


def test_file_name_match_and_header_case(tmp_path):
    index = tmp_path / "i.csv"
    index.write_text(INDEX_HEAD + "AC-2,Users,Identity,C:\\evidence\\users.json,2026-12-01\n"
                     "AC-2,Review,Identity,Jira SEC-12,2026-12-01\n"
                     "IA-2,CA,Identity,https://wiki.example.org/ca,2026-12-01\n", encoding="utf-8")
    listing = tmp_path / "l.csv"
    listing.write_text("NAME,Path,MODIFIED,Modified By,Size\n"
                       "users.json,/sites/Audit/other/users.json,2026-11-30,Ann,10\n"
                       "AC-2,/sites/Audit/AC-2,2026-12-10,Ann,0\n", encoding="utf-8")
    code, lines = run(str(index), "--today", "2026-12-20", "--library", str(listing))
    assert code == 0, lines
    assert not findings(lines), lines
    assert any("1 index location(s) compared, 1 found, 2 kept elsewhere" in line for line in lines)


def test_unindexed_file_needs_a_control_in_scope(tmp_path):
    index = tmp_path / "i.csv"
    index.write_text(INDEX_HEAD + "AC-2,Users,Identity,evidence/users.json,2026-12-01\n",
                     encoding="utf-8")
    listing = tmp_path / "l.csv"
    listing.write_text("name,url,modified\nusers.json,evidence/users.json,2026-12-01\n"
                       "SC-7 firewall rules.xlsx,evidence/SC-7 firewall rules.xlsx,2026-12-01\n"
                       "IA-2 MFA report.pdf,evidence/IA-2 MFA report.pdf,2026-12-01\n",
                       encoding="utf-8")
    code, lines = run(str(index), "--today", "2026-12-20", "--control", "AC-2", "IA-2",
                      "--library", str(listing))
    checks = [line for line in lines if line.startswith("CHECK library")]
    assert len(checks) == 1, lines
    assert "'IA-2 MFA report.pdf' is named for IA-2" in checks[0]
    assert "the index has no row for IA-2" in checks[0]
    assert code == 1  # IA-2 is in scope with no row


def test_stale_and_base_only_evidence_and_text_requests(tmp_path):
    index = tmp_path / "i.csv"
    index.write_text(INDEX_HEAD + "AC-2,Users,Identity,evidence/u.json,2025-01-01\n"
                     "IA-2,CA,Identity,evidence/ca.json,2026-12-01\n", encoding="utf-8")
    requests = tmp_path / "r.txt"
    requests.write_text("# from auditor@example.com, 2026-12-15\nac-02\nIA-2(1)\nAC-13\n"
                        "the incident plan\n", encoding="utf-8")
    code, lines = run(str(index), "--today", "2026-12-20", "--requests", str(requests))
    text = "\n".join(lines)
    assert code == 1
    for expected in ("CHECK request 1 (AC-2): every evidence item is stale or undated "
                     "(newest 2025-01-01)",
                     "CHECK request 2 (IA-2(1)): evidence only through its base control IA-2",
                     "FAIL request 3 (AC-13): AC-13 is withdrawn",
                     "CHECK request 4: names no control id"):
        assert expected in text, expected


def test_due_days_option(tmp_path):
    requests = tmp_path / "r.csv"
    requests.write_text("Control,Request,Requested By,Received,Due\n"
                        "AC-2,Accounts,auditor@example.com,2026-12-15,2027-01-05\n",
                        encoding="utf-8")
    index = str(REFS / "good-index.csv")
    code, lines = run(index, "--today", "2026-12-20", "--requests", str(requests))
    assert code == 0 and not findings(lines), lines
    code, lines = run(index, "--today", "2026-12-20", "--requests", str(requests),
                      "--due-days", "20")
    assert code == 0
    assert any("CHECK request 1 (AC-2): due 2027-01-05, in 16 day(s)" in line for line in lines)


def test_unreadable_listing_exits_2(tmp_path):
    code, lines = run(str(REFS / "good-index.csv"), "--today", "2026-12-20", "--library",
                      str(tmp_path / "missing.csv"))
    assert code == 2
    assert lines[0].startswith("FAIL input: cannot read it")
    assert lines[-1] == "Passes: none"
