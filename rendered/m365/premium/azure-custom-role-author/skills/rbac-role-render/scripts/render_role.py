#!/usr/bin/env python3
"""Render a checked Azure custom role definition for the tool that will create it.

Formats:
  cli       the JSON file `az role definition create --role-definition @file.json` takes
  azurerm   Terraform for the azurerm provider: azurerm_role_definition
  module    a call to a custom roles module that takes a `roles` list (role_definition_name,
            role_definition_description, role_definition_scope, role_definition_assignable_scopes,
            role_definition_permissions) with create_role and assign_role; needs --module-source

Reads the role in any shape the rbac-role-check skill reads. It does not check operation strings:
run that skill first. Prints the files, then FAIL, CHECK and INFO lines, then a Passes line.
Standard library only, no network.

    python scripts/render_role.py role.json --format cli
    python scripts/render_role.py role.json --format module --module-source <source> --module-version 1.0.0

Exit codes: 0 no FAIL, 1 any FAIL, 2 input cannot be read.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

KEYS = ("Actions", "NotActions", "DataActions", "NotDataActions")
TF_KEYS = {"Actions": "actions", "NotActions": "not_actions", "DataActions": "data_actions",
           "NotDataActions": "not_data_actions"}


class Report:
    def __init__(self) -> None:
        self.fails: list[str] = []
        self.checks: list[str] = []
        self.infos: list[str] = []
        self.clean: list[str] = []

    def print(self) -> None:
        for prefix, lines in (("FAIL", self.fails), ("CHECK", self.checks), ("INFO", self.infos)):
            for line in lines:
                print(f"{prefix} {line}")
        print("Passes: " + (", ".join(self.clean) if self.clean else "none"))


def first(mapping: dict, *keys: str, default=None):
    lowered = {k.lower(): v for k, v in mapping.items()}
    for key in keys:
        if key.lower() in lowered:
            return lowered[key.lower()]
    return default


def read_role(document) -> dict:
    if isinstance(document, list):
        if len(document) != 1:
            raise ValueError(f"the file holds {len(document)} roles; render one at a time")
        document = document[0]
    if not isinstance(document, dict):
        raise ValueError("the file must hold one role definition object")
    body = first(document, "properties", default=None) or document
    role = {
        "Name": first(body, "roleName", "Name", default=""),
        "Description": first(body, "description", default=""),
        "AssignableScopes": list(first(body, "assignableScopes", default=[]) or []),
    }
    permissions = first(body, "permissions", default=None)
    if permissions is not None:
        if isinstance(permissions, dict):
            permissions = [permissions]
        for key in KEYS:
            role[key] = [i for block in permissions for i in (first(block, key, default=[]) or [])]
    else:
        for key in KEYS:
            role[key] = list(first(body, key, default=[]) or [])
    for key in KEYS:
        role[key] = list(dict.fromkeys(s.strip() for s in role[key] if isinstance(s, str) and s.strip()))
    return role


def hcl(value: str) -> str:
    return json.dumps(value)


def hcl_list(values: list[str], indent: int) -> str:
    if not values:
        return "[]"
    pad = " " * indent
    return "[\n" + "".join(f"{pad}  {hcl(v)},\n" for v in values) + f"{pad}]"


def render_cli(role: dict) -> str:
    document = {"Name": role["Name"], "IsCustom": True, "Description": role["Description"]}
    for key in KEYS:
        document[key] = role[key]
    document["AssignableScopes"] = role["AssignableScopes"]
    return (
        "role.json\n```json\n" + json.dumps(document, indent=2) + "\n```\n\n"
        "```bash\naz role definition create --role-definition @role.json\n```"
    )


def render_azurerm(role: dict) -> str:
    present = [key for key in KEYS if role[key]]
    width = max(len(TF_KEYS[key]) for key in present)
    permissions = "\n".join(f"    {TF_KEYS[key]:<{width}} = {hcl_list(role[key], 4)}" for key in present)
    return (
        "terraform.tf\n```hcl\nterraform {\n  required_version = \">= 1.9.0, < 2.0.0\"\n\n"
        "  required_providers {\n    azurerm = {\n      source  = \"hashicorp/azurerm\"\n"
        "      version = \">= 5.0.0, < 6.0.0\"\n    }\n  }\n}\n```\n\n"
        "main.tf\n```hcl\nresource \"azurerm_role_definition\" \"this\" {\n"
        f"  name        = {hcl(role['Name'])}\n"
        f"  scope       = {hcl(role['AssignableScopes'][0])}\n"
        f"  description = {hcl(role['Description'])}\n\n"
        f"  permissions {{\n{permissions}\n  }}\n\n"
        f"  assignable_scopes = {hcl_list(role['AssignableScopes'], 2)}\n}}\n```"
    )


def render_module(role: dict, source: str, version: str | None) -> str:
    lines = ["main.tf", "```hcl", "module \"custom_roles\" {", f"  source  = {hcl(source)}"]
    if version:
        lines.append(f"  version = {hcl(version)}")
    present = [key for key in KEYS if role[key]]
    width = max(len(TF_KEYS[key]) for key in present)
    permissions = "\n".join(f"          {TF_KEYS[key]:<{width}} = {hcl_list(role[key], 10)}" for key in present)
    lines += [
        "",
        "  create_role = true",
        "  # Assigning the role is a separate decision, made per principal and scope.",
        "  assign_role = false",
        "",
        "  roles = [",
        "    {",
        f"      role_definition_name              = {hcl(role['Name'])}",
        f"      role_definition_description       = {hcl(role['Description'])}",
        f"      role_definition_scope             = {hcl(role['AssignableScopes'][0])}",
        f"      role_definition_assignable_scopes = {hcl_list(role['AssignableScopes'], 6)}",
        "      role_definition_permissions = [",
        "        {",
        permissions,
        "        }",
        "      ]",
        "    }",
        "  ]",
        "}",
        "```",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render an Azure custom role definition.")
    parser.add_argument("role", help="the role definition JSON file")
    parser.add_argument("--format", choices=("cli", "azurerm", "module"), default="cli")
    parser.add_argument("--module-source", help="the module's source address, for --format module")
    parser.add_argument("--module-version", help="the module's version, for --format module")
    args = parser.parse_args(argv)

    try:
        role = read_role(json.loads(Path(args.role).read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, ValueError, AttributeError) as exc:
        print(f"FAIL file: cannot read a role definition from it: {exc}")
        print("Passes: none")
        return 2
    report = Report()
    if not str(role["Name"]).strip():
        report.fails.append("name: missing")
    if not str(role["Description"]).strip():
        report.fails.append("description: missing")
    if not role["AssignableScopes"]:
        report.fails.append("AssignableScopes: missing; the first one is also the Terraform scope")
    elif any(s.strip() == "/" or "*" in s for s in role["AssignableScopes"]):
        report.fails.append("AssignableScopes: the root scope and wildcards are not allowed; run rbac-role-check")
    if not role["Actions"] and not role["DataActions"]:
        report.fails.append("permissions: no Actions and no DataActions")
    if any(re.search(r"[{}<>]", s) for s in role["AssignableScopes"]):
        report.checks.append("AssignableScopes: holds a placeholder; fill in the real ids before creating the role")
    if args.format == "module" and not args.module_source:
        report.fails.append("--format module needs --module-source (and usually --module-version)")

    if not report.fails:
        if args.format == "cli":
            print(render_cli(role))
        elif args.format == "azurerm":
            print(render_azurerm(role))
            report.infos.append(
                "scope is the first assignable scope, as the azurerm_role_definition documentation recommends; "
                "changing scope or role_definition_id later forces a new role"
            )
        else:
            print(render_module(role, args.module_source, args.module_version))
            report.infos.append("assign_role = false: the module only defines the role")
        print()
        report.clean.append(f"rendered as {args.format}")
        report.infos.append("rendered from the definition as given; operation strings were not checked here")
    report.print()
    return 1 if report.fails else 0


if __name__ == "__main__":
    sys.exit(main())
