"""Tests for the terraform-standard-check skill: the check over its good and bad examples."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_terraform.py"
REFS = SKILL / "references"
sys.path.insert(0, str(SKILL / "scripts"))

from hcl_lite import HclError, parse, walk  # noqa: E402


def run(*args: str) -> tuple[int, str]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False)
    return done.returncode, done.stdout


def write(folder: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8")
    return folder


TERRAFORM_TF = """terraform {
  required_version = ">= 1.9.0, < 2.0.0"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = ">= 4.0.0, < 5.0.0"
    }
  }
}
"""


def test_good_module_passes():
    code, out = run(str(REFS / "good-module.txt"))
    assert code == 0, out
    assert "FAIL" not in out and "CHECK" not in out
    assert out.splitlines()[-1].startswith("Passes: file split, providers, labels")


def test_bad_module_fails_for_each_mistake():
    code, out = run(str(REFS / "bad-module.txt"))
    assert code == 1
    expected = [
        "FAIL main.tf:1 variable.location: a variable in main.tf",
        "FAIL terraform.tf:1 terraform: no required_version",
        "azapi is used but not declared with a source and a version",
        "'>= 4.0.0' has no upper bound [upper-bound",
        "a provider block in a reusable module",
        "provider.azurerm.client_secret: a stored credential in the provider",
        "resource.azurerm_resource_group.resource_group: the label echoes the type",
        'resource.azurerm_storage_account.sa: the only resource of its type: label it "this"',
        "count = length(var.storage_accounts) makes a collection: use for_each",
        "count after other arguments: meta-arguments come first",
        'an argument after dynamic "identity"',
        "lifecycle is not the last item in the block",
        "variable.storage_accounts: no description",
        "variable.admin_password.default: a secret with a literal default",
        "output.primary_access_key: the value reads primary_access_key but is not sensitive = true",
        "CHECK main.tf:38 resource.azapi_resource.this: an azapi resource with no comment",
        "local.region: only wraps var.location",
        "connection_string: a literal secret in code",
        "connection_string: a storage key or SAS signature in a literal",
        "variable.sku: usually a fixed set of values, but no validation block",
        "variable.versioning: a bool without an enable_, create_ or is_ prefix",
        "https_only is declared optional() with a default, so it is never null",
    ]
    for line in expected:
        assert line in out, line
    assert out.splitlines()[-1] == "Passes: none"


def test_every_finding_quotes_a_rule_from_the_standard():
    rules = json.loads((REFS / "standard-rules.json").read_text(encoding="utf-8"))
    assert rules["sha256"] and rules["licence"] and rules["read"]
    code, out = run(str(REFS / "bad-module.txt"))
    for line in out.splitlines():
        if line.startswith(("FAIL", "CHECK")) and "[" in line and "]" in line:
            rule = line.rsplit("[", 1)[1].split(":", 1)[0]
            assert rule in rules["rules"], line


def test_folder_input_and_root_kind(tmp_path):
    write(
        tmp_path,
        {
            "terraform.tf": TERRAFORM_TF.replace(
                'required_version = ">= 1.9.0, < 2.0.0"',
                'required_version = "~> 1.9.0"\n\n  backend "azurerm" {}',
            ),
            "main.tf": 'provider "azurerm" {\n  features {}\n}\n\nmodule "storage" {\n  source  = "x/y/z"\n'
            '  version = "5.0.0"\n\n  name = "example"\n}\n',
            "variables.tf": "",
            "outputs.tf": "",
        },
    )
    code, out = run(str(tmp_path))
    assert "INFO kind: root" in out
    assert "terraform.backend: the backend belongs in backend.tf" in out
    assert "a provider block in main.tf: it belongs in providers.tf" in out
    assert "for_each over count" in out.splitlines()[-1]


def test_count_as_a_switch_is_allowed(tmp_path):
    write(
        tmp_path,
        {
            "terraform.tf": TERRAFORM_TF,
            "variables.tf": "",
            "outputs.tf": "",
            "main.tf": 'resource "azurerm_resource_group" "this" {\n  count = var.create ? 1 : 0\n\n'
            '  name     = "rg-x"\n  location = "uksouth"\n}\n',
        },
    )
    code, out = run(str(tmp_path))
    assert "makes a collection" not in out
    assert "for_each over count" in out.splitlines()[-1]


def test_markdown_paste_with_fences(tmp_path):
    paste = tmp_path / "answer.md"
    paste.write_text(
        "Here is the module.\n\n**terraform.tf**\n\n```hcl\n" + TERRAFORM_TF + "```\n\n"
        '`main.tf`:\n\n```hcl\nresource "azurerm_resource_group" "group" {\n'
        '  name     = "rg-x"\n  location = "uksouth"\n}\n```\n',
        encoding="utf-8",
    )
    code, out = run(str(paste))
    assert "INFO files: main.tf, terraform.tf" in out
    assert 'label it "this"' in out
    assert "no variables.tf, outputs.tf given" in out


def test_unnamed_paste_skips_the_file_split(tmp_path):
    paste = tmp_path / "snippet.txt"
    paste.write_text(
        'variable "x" {\n  description = "An input."\n  type        = string\n}\n', encoding="utf-8"
    )
    code, out = run(str(paste))
    assert "the file split was not assessed" in out


def test_unreadable_hcl_is_a_fail(tmp_path):
    paste = tmp_path / "main.tf"
    paste.write_text('resource "x" "y" {\n  name = "open\n}\n', encoding="utf-8")
    code, out = run(str(paste))
    assert code == 1
    assert "cannot read it as HCL" in out


def test_reader_handles_templates_heredocs_and_comments():
    text = (
        'locals {\n  a = "${var.x}-${upper("b}")}" # trailing\n  b = <<-EOT\n    {"not": "hcl"}\n'
        "    EOT\n  /* block\n  comment */\n  c = { for k, v in var.m : k => v }\n}\n"
    )
    items = parse(text, "locals.tf")
    block = next(walk(items))
    assert list(block.attrs()) == ["a", "b", "c"]
    with pytest.raises(HclError):
        parse('locals {\n  a = "x\n}\n')
