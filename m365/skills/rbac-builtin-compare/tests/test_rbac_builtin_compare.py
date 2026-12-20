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
    assert "FAIL name: Reader is the name of a built-in role" in out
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
