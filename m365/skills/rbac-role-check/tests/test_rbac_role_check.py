"""Tests for the rbac-role-check skill over its good and bad examples and its rules."""
from __future__ import annotations

import csv
import json
import re
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
CHECK = SKILL / "scripts" / "check_role.py"
FIND = SKILL / "scripts" / "find_operations.py"
REFS = SKILL / "references"


def run(script: Path, *args: str) -> tuple[int, str]:
    done = subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True, check=False)
    return done.returncode, done.stdout


def operations() -> dict[str, set[str]]:
    planes: dict[str, set[str]] = {"control": set(), "data": set()}
    with (REFS / "operations.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            planes[row["plane"]].add(row["operation"].lower())
    return planes


def test_good_role_passes():
    code, out = run(CHECK, str(REFS / "good-role.json"))
    assert code == 0, out
    assert "FAIL" not in out and "CHECK" not in out
    last = out.splitlines()[-1]
    for text in ("no escalation path found", "assignable scopes", "every operation string exists in its plane"):
        assert text in last


def test_bad_role_compute_wildcard_and_misspelling():
    code, out = run(CHECK, str(REFS / "bad-role.json"))
    assert code == 1
    for text in (
        "FAIL Actions: Microsoft.Web/sites/restrat/action is not in the operations list; did you mean "
        "Microsoft.Web/sites/restart/Action",
        "FAIL Actions: Microsoft.Storage/storageAccounts/blobServices/containers/blobs/read is a data plane "
        "operation; move it to DataActions",
        "FAIL Actions: Microsoft.Web/*/*/read has 2 wildcards",
        "FAIL AssignableScopes: the root scope (/) is not allowed",
        "FAIL AssignableScopes: 2 management groups",
        "CHECK Actions: Microsoft.Compute/* is a wildcard",
        "CHECK escalation: privileged administrator role: it includes Microsoft.Authorization/roleAssignments/write",
        "CHECK escalation: assigns a managed identity",
        "CHECK escalation: runs code on a resource: ",
        "Microsoft.Compute/virtualMachines/runCommand/action",
        "CHECK escalation: returns or changes a key, secret or credential",
        "Microsoft.Storage/storageAccounts/listkeys/action",
        "CHECK AssignableScopes: /subscriptions/{subscriptionId} holds a placeholder",
        "They are not a deny",
    ):
        assert text in out, text


def test_wildcard_count_is_today_s_list():
    _, out = run(CHECK, str(REFS / "bad-role.json"))
    count = int(re.search(r"Microsoft\.Compute/\* is a wildcard: it grants (\d+) ", out).group(1))
    expected = sum(1 for op in operations()["control"] if op.startswith("microsoft.compute/"))
    assert count == expected


def test_data_actions_at_management_group():
    code, out = run(CHECK, str(REFS / "data-role-at-management-group.json"))
    assert code == 0, out
    assert "the role has DataActions and a management group" in out
    assert "read as the REST shape" in out


def test_expand_lists_every_operation(tmp_path):
    role = json.loads((REFS / "good-role.json").read_text())
    role["Actions"] = ["Microsoft.Web/sites/slots/*"]
    path = tmp_path / "role.json"
    path.write_text(json.dumps(role))
    _, out = run(CHECK, str(path), "--expand")
    assert " and more" not in out


def test_unreadable_input_exits_2(tmp_path):
    bad = tmp_path / "role.json"
    bad.write_text("{not json")
    code, out = run(CHECK, str(bad))
    assert code == 2
    assert out.splitlines()[-1] == "Passes: none"


def test_find_operations():
    code, out = run(FIND, "restart", "--provider", "Microsoft.Web")
    assert code == 0
    assert "Microsoft.Web/sites/restart/Action" in out
    code, out = run(FIND, "blobs", "read", "--plane", "data", "--provider", "Microsoft.Storage")
    assert "Microsoft.Storage/storageAccounts/blobServices/containers/blobs/read" in out
    code, _ = run(FIND, "nosuchwordanywhere")
    assert code == 1


def test_escalation_literals_are_published():
    control = operations()["control"]
    rules = json.loads((REFS / "escalation.json").read_text())["rules"]
    for rule in rules:
        assert rule["source"].startswith("https://"), rule["id"]
        for literal in rule.get("literal", []):
            assert literal.lower() in control, literal
            if rule.get("regex"):
                assert re.search(rule["regex"], literal.lower()), literal
    for action in json.loads((REFS / "privileged.json").read_text())["actions"]:
        if "*" not in action:
            assert action.lower() in control, action


def test_limits_keep_their_sentences():
    limits = json.loads((REFS / "limits.json").read_text())["limits"]
    assert limits["custom_roles_per_tenant"]["value"] == 5000
    assert limits["data_actions_assignable_at_management_group"]["value"] is False
    for key, value in limits.items():
        assert value["sentence"], key
