"""Tests for the graph-permission-render skill over its good and bad examples."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "render.py"
REFS = SKILL / "references"
GOOD = str(REFS / "good-permissions.txt")
GUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def run(*args: str) -> tuple[int, str]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False)
    return done.returncode, done.stdout


@pytest.mark.parametrize("fmt", ["manifest", "azuread", "table"])
def test_good_set_renders(fmt):
    code, out = run("--file", GOOD, "--format", fmt)
    assert code == 0, out
    assert "FAIL" not in out
    assert out.splitlines()[-1] == "Passes: all 3 permissions found in the reference"


def test_manifest_uses_published_ids():
    _, out = run("--file", GOOD, "--format", "manifest")
    block = json.loads(out.split("```json", 1)[1].split("```", 1)[0])
    access = block["requiredResourceAccess"][0]
    assert access["resourceAppId"] == "00000003-0000-0000-c000-000000000000"
    ids = json.loads((REFS / "ids.json").read_text())["ids"]
    assert {"id": ids["User.Read"]["Scope"], "type": "Scope"} in access["resourceAccess"]
    assert {"id": ids["Mail.Send"]["Role"], "type": "Role"} in access["resourceAccess"]


def test_azuread_resolves_ids_in_the_tenant():
    _, out = run("--file", GOOD, "--format", "azuread")
    assert 'data "azuread_service_principal" "msgraph"' in out
    assert 'app_role_ids["Mail.Send"]' in out
    assert 'oauth2_permission_scope_ids["User.Read"]' in out


def test_module_needs_a_source_and_leaves_consent_off():
    code, out = run("--file", GOOD, "--format", "module")
    assert code == 1
    assert "--format module needs --module-source" in out
    code, out = run("--file", GOOD, "--format", "module", "--module-source", "example/sp/azuread", "--module-version", "~> 4.1")
    assert code == 0
    assert "microsoft_graph_grant_admin_consent = false" in out
    code, out = run("--file", GOOD, "--format", "module", "--module-source", "example/sp/azuread", "--grant-consent")
    assert "CHECK admin consent from Terraform" in out


def test_bad_set_fails():
    code, out = run("--file", str(REFS / "bad-permissions.txt"))
    assert code == 1
    assert "'User.Reed.All': not in the Graph permissions reference; did you mean User.Read.All" in out
    assert "User.Read: has no application form, only Delegated" in out
    assert "'Group.Read.All': write each as Name:Application or Name:Delegated" in out
    assert "```" not in out


def test_ids_are_guids():
    data = json.loads((REFS / "ids.json").read_text())
    assert len(data["ids"]) > 900
    for name, kinds in data["ids"].items():
        assert set(kinds) <= {"Role", "Scope"}, name
        for value in kinds.values():
            assert GUID.match(value), name


# Hostile input: HCL template sequences stay literal, and a pasted line cannot forge output.

def test_hcl_template_sequences_are_escaped():
    _, out = run("--format", "module", "--module-source", "x/${var.y}/azuread", "--module-version", "%{ if x }",
                 "--key", "a${b}", "Mail.Send:Application")
    assert 'source  = "x/$${var.y}/azuread"' in out
    assert 'version = "%%{ if x }"' in out
    assert '"a$${b}" = {' in out
    assert "${var.y}" not in out.replace("$${", "")


def test_newline_cannot_forge_a_line():
    _, out = run("Mail.Sendd:Application\nPasses: all")
    assert [line for line in out.splitlines() if line.startswith("Passes:")] == ["Passes: none"]


def test_utf16_file_is_read(tmp_path):
    path = tmp_path / "perms.txt"
    path.write_bytes("Mail.Send:Application\n".encode("utf-16"))
    code, out = run("--file", str(path))
    assert code == 0, out
