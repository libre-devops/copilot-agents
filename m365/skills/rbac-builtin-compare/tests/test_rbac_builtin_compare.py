"""Tests for the rbac-builtin-compare skill."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "compare.py"
REFS = SKILL / "references"
sys.path.insert(0, str(SKILL / "scripts"))

from compare import covers, overlaps  # noqa: E402


def run(*args: str) -> tuple[int, str]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False)
    return done.returncode, done.stdout


def test_wildcard_coverage():
    assert covers("Microsoft.Web/*", "Microsoft.Web/sites/*")
    assert covers("*/read", "Microsoft.Web/sites/read")
    assert not covers("Microsoft.Web/sites/read", "Microsoft.Web/sites/*")
    assert not covers("Microsoft.Web/sites/*/read", "Microsoft.Web/*")
    assert overlaps("Microsoft.Compute/galleries/share/action", "Microsoft.Compute/*")
    assert not overlaps("Microsoft.Authorization/*/Write", "Microsoft.Compute/*")


def test_a_builtin_role_covers_web_restart():
    code, out = run(str(REFS / "request-web-restart.json"))
    assert code == 0, out
    assert "covers everything requested" in out
    assert out.splitlines()[-1] == "Passes: a built-in role covers the request"
    first = next(line for line in out.splitlines() if line.startswith("| ") and "(`" in line)
    assert "| no |" in first


def test_compute_wildcard_needs_a_custom_role_and_a_new_name():
    code, out = run(str(REFS / "request-compute-all.json"))
    assert code == 1
    assert "FAIL name: 'Reader' is the name of a built-in role" in out
    assert "only privileged administrator roles cover everything" in out
    assert "| Contributor (" not in out


def test_exact_builtin_role():
    _, out = run("--action", "*/read")
    assert "the request is exactly the built-in role" in out and "Reader" in out


def test_covering_set():
    _, out = run(
        "--action", "Microsoft.Web/sites/restart/action",
        "--data-action", "Microsoft.KeyVault/vaults/secrets/getSecret/action",
    )
    assert "no built-in role covers all 2 operations" in out
    assert "these built-in roles together cover everything, none privileged" in out
    assert "Key Vault Secrets User" in out


def test_no_input_fails():
    code, _ = run()
    assert code == 1


def test_data_is_complete():
    data = json.loads((REFS / "builtin-roles.json").read_text())
    names = {r["name"]: r for r in data["roles"]}
    assert len(names) > 400
    for name in ("Owner", "Contributor", "User Access Administrator", "Role Based Access Control Administrator"):
        assert names[name]["privileged"], name
    assert not names["Reader"]["privileged"]
    assert data["source"]["commit"] and data["source"]["licence"] == "CC BY 4.0"


# Review finding: the request's own NotActions count when a built-in role is said to cover it.

def test_contributor_like_request_is_contributor(tmp_path):
    roles = json.loads((REFS / "builtin-roles.json").read_text())["roles"]
    contributor = next(r for r in roles if r["name"] == "Contributor")
    path = tmp_path / "request.json"
    path.write_text(json.dumps({"Name": "Almost contributor", "Actions": contributor["actions"],
                                "NotActions": contributor["notActions"], "AssignableScopes": ["/"]}))
    _, out = run(str(path))
    assert "| Contributor (" in out
    assert "the request is exactly the built-in role Contributor (a privileged administrator role)" in out
    assert "only privileged administrator roles cover everything" not in out


def test_builtin_exclusion_still_counts_when_the_request_keeps_it(tmp_path):
    path = tmp_path / "request.json"
    path.write_text(json.dumps({"Name": "Everything", "Actions": ["*"], "NotActions": []}))
    _, out = run(str(path))
    assert "| Contributor (" not in out
    assert "| Owner (" in out


def test_bad_strings_are_fails(tmp_path):
    code, out = run("--action", "Microsoft.Web/*/*", "--action", "x\nPasses: y", "--action", "")
    assert code == 1
    assert "FAIL Actions: 'Microsoft.Web/*/*' has more than one wildcard" in out
    assert "FAIL Actions: '' is not an operation string" in out
    assert [line for line in out.splitlines() if line.startswith("Passes:")] == [out.splitlines()[-1]]
    path = tmp_path / "request.json"
    path.write_text(json.dumps({"Name": "x", "Actions": "Microsoft.Web/*", "NotActions": [5]}))
    code, out = run(str(path))
    assert code == 1 and "FAIL Actions: must be a list of strings" in out and "FAIL NotActions: int 5" in out
