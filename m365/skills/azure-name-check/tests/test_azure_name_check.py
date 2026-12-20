"""Tests for the azure-name-check skill: the check over its examples, and the rule translation."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_names.py"
REFS = SKILL / "references"


def run(*args: str) -> tuple[int, str]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False)
    return done.returncode, done.stdout


def extract_module():
    spec = importlib.util.spec_from_file_location("build_names", SKILL / "extract" / "build_names.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_good_names_pass():
    code, out = run("--file", str(REFS / "good-names.txt"))
    assert code == 0, out
    assert "FAIL" not in out and "CHECK" not in out
    assert out.splitlines()[-1] == "Passes: Microsoft rules, convention"


def test_bad_names_fail_for_each_mistake():
    code, out = run("--file", str(REFS / "bad-names.txt"))
    assert code == 1
    for line in [
        "'sa-hw-uks-prd-001': '-' not allowed (allowed: a-z0-9)",
        "'SAHWUKSPRD001': 'ADHKPRSUW' not allowed",
        "'sahwuksprodmicrosoft01': contains the reserved word MICROSOFT",
        "'kv-hw-uks-prd-001-keys-for-app': 30 characters, Microsoft allows 3 to 24",
        "'kv--hw-uks-prd': cannot contain '--'",
        "'rg-hw-uks-live-001': does not follow the convention",
        "no environment stage from",
        "'cr-hw-uks-prd-001': '-' not allowed (allowed: a-zA-Z0-9)",
        "'azurerm_storge_account' is not a known type: did you mean azurerm_storage_account?",
        "(it should start with 'sa'; it should be lower case)",
    ]:
        assert line in out, line


def test_terraform_names_and_expressions():
    code, out = run("--terraform", str(REFS / "names-terraform.txt"))
    assert code == 1
    assert "azurerm_log_analytics_workspace.this: the name starts 'law-', the convention starts 'log-'" in out
    assert "azurerm_storage_account.this 'st-hw-uks-prd-001': '-' not allowed" in out
    assert "azurerm_key_vault.this: the name is built from expressions" in out


def test_infix_and_outfix():
    code, out = run("--type", "azurerm_key_vault", "kv-hw-uks-prd-001", "--infix", "hw", "--outfix", "uks")
    assert code == 0, out
    code, out = run("--type", "azurerm_key_vault", "kv-ab-uks-prd-001", "--infix", "hw")
    assert code == 1
    assert "it follows the construct but not with infix 'hw'" in out


def test_virtual_machine_limits_are_for_the_host_name():
    code, out = run("--type", "azurerm_windows_virtual_machine", "vm-app-hw-uks-prd-001", "--os", "windows")
    assert code == 0, out
    assert "Microsoft allows 1 to 15 for windows for the host name" in out
    code, out = run("--type", "Microsoft.Compute/virtualMachines", "x" * 65)
    assert "65 characters, Microsoft allows 64 for the resource name" in out


def test_resource_group_allows_unicode_letters_and_refuses_a_trailing_period():
    code, out = run("--type", "Microsoft.Resources/resourceGroups", "rg-\u00e9t\u00e9")
    assert "not allowed" not in out
    code, out = run("--type", "Microsoft.Resources/resourceGroups", "rg-x.")
    assert "'rg-x.': cannot end with '.'" in out


def test_nothing_to_check_exits_2():
    code, out = run()
    assert code == 2


@pytest.mark.parametrize(
    ("sentence", "rules"),
    [
        ("Start with a letter.", [{"start": "a-zA-Z"}]),
        ("Start and end with alphanumeric.", [{"start": "a-zA-Z0-9"}, {"end": "a-zA-Z0-9"}]),
        ("Can't start or end with hyphen.", [{"not_start": "-"}, {"not_end": "-"}]),
        ("Can't end with period or space.", [{"not_end": ". "}]),
        ("Consecutive hyphens aren't allowed.", [{"not_contain": "--"}]),
        (
            "Start with alphanumeric; end alphanumeric or underscore.",
            [{"start": "a-zA-Z0-9"}, {"end": "a-zA-Z0-9_"}],
        ),
        ("The portal displays that name when showing the dashboard.", None),
    ],
)
def test_sentence_translation(sentence, rules):
    assert extract_module().translate_sentence(sentence) == rules


def test_references_record_their_sources():
    for name in ("microsoft-name-rules.json", "reserved-words.json", "house-convention.json"):
        data = json.loads((REFS / name).read_text(encoding="utf-8"))
        assert data["source"].startswith("https://") and data["licence"] and data["read"]
        assert len(data["sha256"]) == 64
