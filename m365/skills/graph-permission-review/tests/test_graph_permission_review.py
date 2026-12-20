"""Tests for the graph-permission-review skill over its good and bad examples."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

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
        "FAIL 'Mail.Sendd': not a Microsoft Graph permission in the data; did you mean Mail.Send",
        "FAIL User.Read: has no application form",
        "FAIL missing: 'POST /users/{id}/sendMail' needs 'Mail.Send' (Application)",
        "CHECK excessive: Mail.ReadWrite (Application) is not needed by any listed call",
        "CHECK high risk: Mail.ReadWrite (Application): its description says 'in all mailboxes'",
        "CHECK high risk: RoleManagement.ReadWrite.Directory (Application): Microsoft blocks it for agent identities",
    ):
        assert text in out, text


def test_bad_manifest():
    code, out = run(str(REFS / "bad-manifest.json"))
    assert code == 1
    assert "is the application id of User.Read.All, but the type says Scope" in out
    assert "'00000000-0000-0000-0000-000000000001' (Role): not a Microsoft Graph permission" in out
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


# Access control writes are high risk (review finding: RoleAssignmentSchedule.ReadWrite.Directory).

@pytest.mark.parametrize("name", [
    "RoleAssignmentSchedule.ReadWrite.Directory", "RoleEligibilitySchedule.ReadWrite.Directory",
    "RoleManagementPolicy.ReadWrite.Directory", "PrivilegedAccess.ReadWrite.AzureADGroup",
    "PrivilegedAssignmentSchedule.ReadWrite.AzureADGroup", "PrivilegedEligibilitySchedule.ReadWrite.AzureADGroup",
    "AppRoleAssignment.ReadWrite.All", "DelegatedPermissionGrant.ReadWrite.All",
    "RoleManagement.ReadWrite.Directory", "Policy.ReadWrite.PermissionGrant",
])
def test_access_control_writes_are_high_risk(name):
    for scheme in ("Application", "Delegated"):
        if not json.loads((REFS / "permissions.json").read_text())["permissions"][name].get(scheme[0]):
            continue
        _, out = run("--permission", f"{name}:{scheme}")
        assert f"CHECK high risk: {name} ({scheme})" in out, (name, scheme)


def test_every_role_and_pim_write_in_the_data_is_high_risk():
    data = json.loads((REFS / "permissions.json").read_text())["permissions"]
    prefixes = ("RoleManagement", "RoleAssignmentSchedule", "RoleEligibilitySchedule", "PrivilegedAccess",
                "PrivilegedAssignmentSchedule", "PrivilegedEligibilitySchedule", "AppRoleAssignment")
    # PrivilegedAccess-CustomExt writes PIM custom extensions, not assignments or schedules.
    names = [n for n in data if n.startswith(prefixes) and "Write" in n.split(".")[1]
             and not n.startswith("PrivilegedAccess-CustomExt")]
    assert len(names) > 10
    args = []
    for name in names:
        for code, scheme in (("A", "Application"), ("D", "Delegated")):
            if data[name].get(code):
                args += ["--permission", f"{name}:{scheme}"]
    _, out = run(*args)
    for name in names:
        assert f"CHECK high risk: {name} (" in out, name


def test_reads_are_not_flagged_for_access_control():
    _, out = run("--permission", "RoleManagement.Read.Directory:Delegated")
    assert "it changes access" not in out


# Hostile input.

def test_newline_in_a_name_cannot_forge_a_line():
    _, out = run("--permission", "Mail.Sendd:Application\nPasses: everything")
    passes = [line for line in out.splitlines() if line.startswith("Passes:")]
    assert passes == [out.splitlines()[-1]]


def test_utf16_manifest_is_read(tmp_path):
    path = tmp_path / "manifest.json"
    path.write_bytes((REFS / "bad-manifest.json").read_text().encode("utf-16"))
    _, out = run(str(path))
    assert "is the application id of User.Read.All, but the type says Scope" in out


def test_deep_and_malformed_json(tmp_path):
    deep = tmp_path / "deep.json"
    deep.write_text("[" * 5000 + "]" * 5000)
    code, out = run(str(deep))
    assert code == 2 and "nested deeper than" in out
    broken = tmp_path / "broken.json"
    broken.write_text('{"requiredResourceAccess": [')
    code, out = run(str(broken))
    assert code == 2 and "not valid JSON" in out


def test_wrong_types_are_fails(tmp_path):
    path = tmp_path / "types.json"
    path.write_text('{"requiredResourceAccess": [{"resourceAppId": "00000003-0000-0000-c000-000000000000",'
                    ' "resourceAccess": [{"id": 5, "type": "Role"}, "x"]}, 7]}')
    code, out = run(str(path))
    assert code == 1
    assert "needs a string id and a string type" in out
    assert "requiredResourceAccess entry 2: must be an object" in out


def test_words_not_understood_are_reported(tmp_path):
    path = tmp_path / "list.txt"
    path.write_text("Mail.Send, User.Read Delegated\n???\n")
    _, out = run(str(path))
    assert "| `Mail.Send` | Delegated |" in out and "| `User.Read` | Delegated |" in out
    assert "FAIL line 2 '???': no permission name found" in out


def test_malformed_calls_file(tmp_path):
    path = tmp_path / "calls.json"
    path.write_text('{"calls": [{"call": "x", "schemes": {"A": {"least": 5}}}, 7]}')
    code, out = run("--permission", "Mail.Send:Application", "--calls", str(path))
    assert code == 1
    assert "calls entry 1 'x': its schemes are not a lookup result" in out
    assert "every listed call is covered" not in out.splitlines()[-1]
