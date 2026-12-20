"""Tests for the graph-permission-review skill over its good and bad examples."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "review.py"
REFS = SKILL / "references"


def run(*args: str) -> tuple[int, str]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False)
    return done.returncode, done.stdout


def test_good_request_covers_its_calls():
    code, out = run(str(REFS / "good-request.txt"), "--calls", str(REFS / "good-calls.json"))
    assert code == 0, out
    assert "FAIL" not in out
    last = out.splitlines()[-1]
    assert "every listed call is covered" in last and "nothing excessive" in last
    assert "Privileged Role Administrator" in out


def test_bad_request():
    code, out = run(str(REFS / "bad-request.txt"), "--calls", str(REFS / "good-calls.json"))
    assert code == 1
    for text in (
        "FAIL Mail.Sendd: not a Microsoft Graph permission in the data; did you mean Mail.Send",
        "FAIL User.Read: has no application form",
        "FAIL missing: POST /users/{id}/sendMail needs Mail.Send (Application)",
        "CHECK excessive: Mail.ReadWrite (Application) is not needed by any listed call",
        "CHECK high risk: Mail.ReadWrite (Application): its description says 'in all mailboxes'",
        "CHECK high risk: RoleManagement.ReadWrite.Directory (Application): Microsoft blocks it for agent identities",
    ):
        assert text in out, text


def test_bad_manifest():
    code, out = run(str(REFS / "bad-manifest.json"))
    assert code == 1
    assert "is the application id of User.Read.All, but the type says Scope" in out
    assert "00000000-0000-0000-0000-000000000001 (Role): not a Microsoft Graph permission" in out
    assert "not Microsoft Graph, 1 permission(s) not assessed" in out
    assert "no --calls given" in out


def test_permission_arguments_and_audience_limit():
    args = []
    for name, value in json.loads((REFS / "permissions.json").read_text())["permissions"].items():
        if len(args) == 62:
            break
        if value.get("D"):
            args += ["--permission", f"{name}:Delegated"]
    code, out = run(*args, "--audience", "PersonalMicrosoftAccount")
    assert code == 1
    assert "PersonalMicrosoftAccount allows 30" in out


def test_delegated_consent_roles():
    code, out = run("--permission", "User.Read:Delegated")
    assert code == 0
    assert "| `User.Read` | Delegated | no |" in out


def test_unreadable_input_exits_2(tmp_path):
    code, _ = run(str(tmp_path / "missing.txt"))
    assert code == 2


def test_reference_data_records_sources():
    for name in ("permissions.json", "risk.json", "consent.json", "limits.json"):
        assert json.loads((REFS / name).read_text())["source"], name
    consent = json.loads((REFS / "consent.json").read_text())
    assert consent["rules"][0]["roles"] == ["Privileged Role Administrator"]
    risk = json.loads((REFS / "risk.json").read_text())
    assert len(risk["blocked_for_agents"]) > 40
