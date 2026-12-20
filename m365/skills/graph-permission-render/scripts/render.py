#!/usr/bin/env python3
"""Render a reviewed set of Microsoft Graph permissions as code an admin can apply.

Formats:
  manifest   the requiredResourceAccess block of an app manifest, with the published ids
  azuread    Terraform for the azuread provider: azuread_application with required_resource_access,
             ids resolved in the tenant through the Microsoft Graph service principal
  module     a call to a service principal module that takes Graph permissions by name
             (the service_principals map with microsoft_graph_application_roles and
             microsoft_graph_delegated_scopes); needs --module-source
  table      a Markdown table of names, schemes and ids

Every name and scheme is checked against references/ids.json first; then FAIL, CHECK and INFO
lines, then a Passes line. Standard library only, no network.

    python scripts/render.py --format manifest "User.Read.All:Application" "User.Read:Delegated"
    python scripts/render.py --format module --module-source <source> --module-version "~> 4.1" ...

Exit codes: 0 no FAIL, 1 any FAIL, 2 the data cannot be read.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REFS = HERE.parent / "references"
sys.path.insert(0, str(HERE))

from safe_io import InputError, load_json, q, read_text  # noqa: E402 (path set above)

MAX_PERMISSIONS = 2000
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,127}$")
KIND = {"application": "Role", "app": "Role", "role": "Role", "delegated": "Scope", "scope": "Scope"}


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


def parse(items: list[str], report: Report) -> list[tuple[str, str]]:
    out = []
    for item in items:
        tokens = [t for t in re.split(r"[\s,:;()]+", item.strip()) if t]
        kinds = {KIND[t.lower()] for t in tokens if t.lower() in KIND}
        names = [t for t in tokens if t.lower() not in KIND]
        if len(names) != 1 or len(kinds) != 1:
            report.fails.append(f"{q(item)}: write each as Name:Application or Name:Delegated")
            continue
        out.append((names[0], kinds.pop()))
    return out


def hcl_string(value: str) -> str:
    """A quoted HCL string. JSON escapes quotes, backslashes and control characters; HCL also reads
    ${ and %{ as template sequences, so they are written as $${ and %%{ to stay literal."""
    return json.dumps(value).replace("${", "$${").replace("%{", "%%{")


def render_manifest(perms: list[tuple[str, str, str]], app_id: str) -> str:
    block = {
        "requiredResourceAccess": [
            {"resourceAppId": app_id, "resourceAccess": [{"id": pid, "type": kind} for _, kind, pid in perms]}
        ]
    }
    return "```json\n" + json.dumps(block, indent=2) + "\n```"


def render_azuread(perms: list[tuple[str, str, str]], app_id: str) -> str:
    blocks = []
    for name, kind, _ in perms:
        attribute = "app_role_ids" if kind == "Role" else "oauth2_permission_scope_ids"
        blocks.append(
            "    resource_access {\n"
            f"      id   = data.azuread_service_principal.msgraph.{attribute}[{hcl_string(name)}]\n"
            f"      type = {hcl_string(kind)}\n"
            "    }"
        )
    terraform = (
        "terraform.tf\n```hcl\nterraform {\n  required_version = \">= 1.9.0, < 2.0.0\"\n\n"
        "  required_providers {\n    azuread = {\n      source  = \"hashicorp/azuread\"\n"
        "      version = \">= 3.0.0, < 4.0.0\"\n    }\n  }\n}\n```"
    )
    variables = (
        "variables.tf\n```hcl\nvariable \"display_name\" {\n"
        "  description = \"Display name of the application registration.\"\n  type        = string\n}\n```"
    )
    main = (
        "main.tf\n```hcl\n"
        "# Microsoft Graph's service principal in the tenant. Its app_role_ids and\n"
        "# oauth2_permission_scope_ids map each published permission name to its id.\n"
        "data \"azuread_service_principal\" \"msgraph\" {\n"
        f"  client_id = {hcl_string(app_id)}\n"
        "}\n\n"
        "resource \"azuread_application\" \"this\" {\n"
        "  display_name = var.display_name\n\n"
        "  required_resource_access {\n"
        "    resource_app_id = data.azuread_service_principal.msgraph.client_id\n\n"
        + "\n\n".join(blocks)
        + "\n  }\n}\n```"
    )
    return "\n\n".join([terraform, variables, main])


def render_module(perms: list[tuple[str, str, str]], source: str, version: str | None, key: str,
                  grant: bool) -> str:
    roles = sorted(n for n, kind, _ in perms if kind == "Role")
    scopes = sorted(n for n, kind, _ in perms if kind == "Scope")

    def hcl_list(values: list[str]) -> str:
        if not values:
            return "[]"
        return "[\n" + "".join(f"        {hcl_string(v)},\n" for v in values) + "      ]"

    lines = [
        "main.tf", "```hcl", "module \"service_principal\" {", f"  source  = {hcl_string(source)}",
    ]
    if version:
        lines.append(f"  version = {hcl_string(version)}")
    lines += [
        "",
        "  service_principals = {",
        f"    {hcl_string(key)} = {{",
        f"      microsoft_graph_application_roles = {hcl_list(roles)}",
        f"      microsoft_graph_delegated_scopes  = {hcl_list(scopes)}",
        "",
        "      # Admin consent is a decision for a person who holds a role that can grant it.",
        f"      microsoft_graph_grant_admin_consent = {'true' if grant else 'false'}",
        "    }",
        "  }",
        "}",
        "```",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render Microsoft Graph permissions as code.")
    parser.add_argument("permissions", nargs="*", help='"Name:Application" or "Name:Delegated"')
    parser.add_argument("--file", help="a text file with one permission per line, # for comments")
    parser.add_argument("--format", choices=("manifest", "azuread", "module", "table"), default="table")
    parser.add_argument("--module-source", help="the module's source address, for --format module")
    parser.add_argument("--module-version", help="the module's version constraint, for --format module")
    parser.add_argument("--key", default="app", help="the service_principals map key, for --format module")
    parser.add_argument("--grant-consent", action="store_true", help="set the module to grant admin consent")
    parser.add_argument("--data", default=str(REFS / "ids.json"), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    try:
        data = load_json(args.data)
        if not isinstance(data, dict) or not isinstance(data.get("ids"), dict):
            raise InputError("not the ids reference file")
    except InputError as exc:
        print(f"FAIL data: cannot read the reference data: {exc}")
        print("Passes: none")
        return 2
    report = Report()
    if args.file:
        try:
            lines = read_text(args.file).splitlines()
        except InputError as exc:
            print(f"FAIL file: cannot read it: {exc}")
            print("Passes: none")
            return 2
        args.permissions += [x.strip() for x in lines if x.strip() and not x.strip().startswith("#")]
    if not args.permissions:
        print("FAIL input: no permissions given")
        print("Passes: none")
        return 1
    if len(args.permissions) > MAX_PERMISSIONS:
        print(f"FAIL input: {len(args.permissions)} permissions, this renderer reads at most {MAX_PERMISSIONS}")
        print("Passes: none")
        return 1
    ids = data["ids"]
    lower = {n.lower(): n for n in ids}
    perms: list[tuple[str, str, str]] = []
    for name, kind in parse(args.permissions, report):
        canonical = lower.get(name.lower())
        if not canonical:
            close = difflib.get_close_matches(name, list(ids), n=3, cutoff=0.75) if NAME_RE.match(name) else []
            report.fails.append(
                f"{q(name)}: not in the Graph permissions reference"
                + (f"; did you mean {', '.join(close)}?" if close else "")
            )
            continue
        pid = ids[canonical].get(kind)
        if not pid:
            other = "Delegated" if kind == "Role" else "Application"
            report.fails.append(f"{canonical}: has no {'application' if kind == 'Role' else 'delegated'} form, "
                                f"only {other}")
            continue
        if canonical in data["mismatches"]:
            report.checks.append(
                f"{canonical}: Microsoft's two published sources give different ids; confirm in the tenant with "
                f"az ad sp show --id {data['resource_app_id']}"
            )
        if (canonical, kind, pid) not in perms:
            perms.append((canonical, kind, pid))
    if args.format == "module" and not args.module_source:
        report.fails.append("--format module needs --module-source (and usually --module-version)")

    if perms and not report.fails:
        if args.format == "manifest":
            print(render_manifest(perms, data["resource_app_id"]))
            report.infos.append("ids from the Graph permissions reference; type Role is application, Scope delegated")
        elif args.format == "azuread":
            print(render_azuread(perms, data["resource_app_id"]))
            report.infos.append(
                "the ids resolve in the tenant at plan time through the Microsoft Graph service principal; "
                "the principal running Terraform needs Application.ReadWrite.OwnedBy or Application.ReadWrite.All for "
                "the application, and Application.Read.All or Directory.Read.All for the data source"
            )
        elif args.format == "module":
            print(render_module(perms, args.module_source, args.module_version, args.key, args.grant_consent))
            if args.grant_consent:
                report.checks.append(
                    "admin consent from Terraform: the principal running it needs AppRoleAssignment.ReadWrite.All "
                    "for application permissions and Directory.ReadWrite.All for delegated grants, both high risk"
                )
            else:
                report.infos.append("admin consent left to a person: microsoft_graph_grant_admin_consent = false")
        else:
            print("| Permission | Scheme | Type | Id |\n|---|---|---|---|")
            for name, kind, pid in perms:
                print(f"| `{name}` | {'Application' if kind == 'Role' else 'Delegated'} | {kind} | `{pid}` |")
        print()
        report.clean.append(f"all {len(perms)} permissions found in the reference")
    report.infos.append(f"data: Graph permissions reference read {data['source'].get('read')}")
    report.print()
    return 1 if report.fails else 0


if __name__ == "__main__":
    sys.exit(main())
