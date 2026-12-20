"""Tests for the rbac-role-render skill."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "render_role.py"
REFS = SKILL / "references"
GOOD = str(REFS / "good-role.json")


def run(*args: str) -> tuple[int, str]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False)
    return done.returncode, done.stdout


def test_cli_round_trips():
    code, out = run(GOOD, "--format", "cli")
    assert code == 0, out
    document = json.loads(out.split("```json", 1)[1].split("```", 1)[0])
    source = json.loads((REFS / "good-role.json").read_text())
    for key in ("Name", "Description", "Actions", "AssignableScopes"):
        assert document[key] == source[key]
    assert document["IsCustom"] is True
    assert "az role definition create --role-definition @role.json" in out


def test_azurerm():
    code, out = run(GOOD, "--format", "azurerm")
    assert code == 0
    assert 'resource "azurerm_role_definition" "this"' in out
    assert '"Microsoft.Web/sites/restart/Action",' in out
    assert 'scope       = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-app-prd-001"' in out
    assert "not_actions" not in out


def test_module_defines_only():
    code, out = run(GOOD, "--format", "module")
    assert code == 1
    assert "needs --module-source" in out
    code, out = run(GOOD, "--format", "module", "--module-source", "example/custom-roles/azurerm", "--module-version", "1.0.0")
    assert code == 0
    assert "create_role = true" in out and "assign_role = false" in out
    assert "role_definition_permissions = [" in out


def test_rest_shape_is_read():
    code, out = run(
        str(SKILL.parent / "rbac-role-check" / "references" / "data-role-at-management-group.json"), "--format", "cli"
    )
    assert code == 0
    assert '"Microsoft.Storage/storageAccounts/blobServices/containers/blobs/read"' in out


def test_bad_role():
    code, out = run(str(REFS / "bad-role.json"))
    assert code == 1
    for text in ("FAIL name: missing", "the root scope and wildcards are not allowed", "no Actions and no DataActions"):
        assert text in out
    assert "```" not in out


# Review finding: HCL template sequences in user text must stay literal.

def test_hcl_template_sequences_are_escaped(tmp_path):
    role = json.loads((REFS / "good-role.json").read_text())
    role["Name"] = "R ${var.x}"
    role["Description"] = "d %{ if true }x%{ endif }"
    path = tmp_path / "role.json"
    path.write_text(json.dumps(role))
    for fmt in ("azurerm", "module"):
        _, out = run(str(path), "--format", fmt, "--module-source", "a/${x}/azurerm")
        assert '"R $${var.x}"' in out
        assert "${var.x}" not in out.replace("$${", "")
        assert "%{ if" not in out.replace("%%{", "")
    _, out = run(str(path), "--format", "cli")
    assert '"R ${var.x}"' in out


def test_non_strings_are_fails_not_dropped(tmp_path):
    path = tmp_path / "role.json"
    path.write_text(json.dumps({"Name": "x", "Description": "y", "Actions": ["Microsoft.Web/sites/read", 5, ""],
                                "AssignableScopes": "/subscriptions/0"}))
    code, out = run(str(path))
    assert code == 1
    assert "FAIL Actions: int 5 is not a string with text in it" in out
    assert "FAIL AssignableScopes: must be a list of strings" in out
