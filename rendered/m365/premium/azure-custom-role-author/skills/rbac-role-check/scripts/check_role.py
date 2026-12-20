#!/usr/bin/env python3
"""Check an Azure custom role definition against the published operations list and the rules.

Takes a role definition as JSON: the `az role definition create` shape (Name, Actions,
NotActions, DataActions, NotDataActions, AssignableScopes), the REST or ARM shape (roleName,
permissions, assignableScopes, at the top or under properties), or a list holding one of those.

It checks that every operation string exists in the plane its list belongs to, expands every
wildcard to what it grants today, subtracts NotActions, flags escalation paths in what is left,
and checks AssignableScopes and the custom role limits. Prints a summary table, then FAIL, CHECK
and INFO lines, then a Passes line. Standard library only, no network.

    python scripts/check_role.py role.json
    python scripts/check_role.py role.json --expand     # list every operation each wildcard grants

Exit codes: 0 no FAIL, 1 any FAIL, 2 input cannot be read.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rbac_ops import REFS, Operations  # noqa: E402 (path set above)
from safe_io import InputError, cell, load_json, q  # noqa: E402 (path set above)

MAX_STRING = 1024
MAX_STRINGS = 5000

LISTS = (
    ("Actions", "control", False),
    ("NotActions", "control", True),
    ("DataActions", "data", False),
    ("NotDataActions", "data", True),
)
GUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
# Matched with fullmatch: a trailing newline never passes as part of an id.
SUBSCRIPTION = re.compile(rf"/subscriptions/{GUID}")
RESOURCE_GROUP = re.compile(rf"/subscriptions/{GUID}/resourceGroups/[^/]+", re.IGNORECASE)
RESOURCE = re.compile(rf"/subscriptions/{GUID}/resourceGroups/[^/]+/providers/.+", re.IGNORECASE)
MANAGEMENT_GROUP = re.compile(r"/providers/Microsoft\.Management/managementGroups/[^/]+", re.IGNORECASE)
UNPRINTABLE = re.compile(r"[\s\x00-\x1f\x7f-\x9f\u2028\u2029]")
PLACEHOLDER = re.compile(r"[{}<>]|\[.*\]")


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


def normalise(document) -> tuple[dict, str]:
    """The role as {name, description, Actions..., AssignableScopes, shape}."""
    if isinstance(document, list):
        if len(document) != 1:
            raise ValueError(f"the file holds {len(document)} roles; check one at a time")
        document = document[0]
    if not isinstance(document, dict):
        raise ValueError("the file must hold one role definition object")
    body = first(document, "properties", default=None) or document
    if not isinstance(body, dict):
        raise ValueError("properties must be an object")
    role = {
        "name": first(body, "roleName", "Name", default=None),
        "description": first(body, "description", default=None),
        "AssignableScopes": first(body, "assignableScopes", default=None),
    }
    permissions = first(body, "permissions", default=None)
    if permissions is not None:
        shape = "REST"
        if isinstance(permissions, dict):
            permissions = [permissions]
        if not isinstance(permissions, list) or not all(isinstance(b, dict) for b in permissions):
            raise ValueError("permissions must be a list of objects")
        for key, _, _ in LISTS:
            parts = [first(block, key, default=[]) for block in permissions]
            bad = next((part for part in parts if not isinstance(part, list)), None)
            # A non-list stays as it is, so check_strings reports it as a FAIL.
            role[key] = bad if bad is not None else [item for part in parts for item in part]
        role["blocks"] = len(permissions)
    else:
        shape = "CLI"
        for key, _, _ in LISTS:
            role[key] = first(body, key, default=None)
        role["blocks"] = 1
    role["shape"] = shape
    return role, shape


def suggest(ops: Operations, text: str, plane: str) -> list[str]:
    provider = text.lower().split("/", 1)[0]
    pool = ops.by_provider[plane].get(provider) or list(ops.rows[plane])
    return [ops.published(k, plane) for k in difflib.get_close_matches(text.lower(), pool, n=3, cutoff=0.8)]


def check_strings(role: dict, ops: Operations, report: Report, expand: bool, limit: int) -> tuple[dict, list]:
    """Validate every string; return the expansion of each list and the table rows."""
    expanded: dict[str, set[str]] = {key: set() for key, _, _ in LISTS}
    rows = []
    for key, plane, _negative in LISTS:
        values = role.get(key)
        if values is None:
            if key == "Actions":
                report.fails.append("Actions: missing; it is required, even as an empty list")
            continue
        if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
            report.fails.append(f"{key}: must be a list of strings")
            continue
        if len(values) > MAX_STRINGS:
            report.fails.append(f"{key}: {len(values)} strings, this check reads at most {MAX_STRINGS}")
            continue
        other = "data" if plane == "control" else "control"
        seen = set()
        for value in values:
            text = value.strip()
            if not text:
                report.fails.append(f"{key}: an empty string")
                continue
            if len(text) > MAX_STRING:
                report.fails.append(f"{key}: {q(text)} is longer than {MAX_STRING} characters")
                rows.append((text, key, plane, "0", "too long"))
                continue
            if text.lower() in seen:
                report.checks.append(f"{key}: {q(text)} is listed twice")
                continue
            seen.add(text.lower())
            stars = text.count("*")
            if stars > 1:
                report.fails.append(f"{key}: {q(text)} has {stars} wildcards; an action string may have one")
                rows.append((text, key, plane, "0", "too many wildcards"))
                continue
            provider = text.split("/", 1)[0].lower()
            if "*" not in provider and provider not in ops.providers:
                report.fails.append(
                    f"{key}: {q(text)}: no resource provider {q(text.split('/', 1)[0])} in the operations list"
                )
                rows.append((text, key, plane, "0", "unknown provider"))
                continue
            granted = ops.expand(text, plane)
            if not granted:
                elsewhere = ops.expand(text, other)
                if elsewhere:
                    target = "DataActions" if other == "data" else "Actions"
                    if key.startswith("Not"):
                        target = "Not" + target
                    report.fails.append(
                        f"{key}: {q(text)} is a {other} plane operation; move it to {target}"
                    )
                    rows.append((text, key, plane, "0", f"belongs in {target}"))
                else:
                    close = suggest(ops, text, plane) if "*" not in text else []
                    report.fails.append(
                        f"{key}: {q(text)} is not in the operations list"
                        + (f"; did you mean {', '.join(close)}?" if close else "")
                    )
                    rows.append((text, key, plane, "0", "not found"))
                continue
            expanded[key] |= set(granted)
            if "*" in text:
                sample = sorted(ops.published(k, plane) for k in granted)
                shown = sample if expand else sample[:limit]
                report.checks.append(
                    f"{key}: {q(text)} is a wildcard: it grants {len(granted)} {plane} plane operation(s) today and "
                    "any added later. Listing them explicitly is the documented recommendation"
                    + (": " + ", ".join(shown) + (" and more" if len(shown) < len(sample) else "") if shown else "")
                )
                rows.append((text, key, plane, str(len(granted)), "wildcard"))
            else:
                published = ops.published(text, plane)
                if published != text:
                    report.infos.append(f"{key}: {q(text)} is published as {published} (strings are case-insensitive)")
                rows.append((published, key, plane, "1", ""))
    return expanded, rows


def check_scopes(role: dict, report: Report, limits: dict) -> None:
    scopes = role.get("AssignableScopes")
    if not scopes:
        report.fails.append("AssignableScopes: missing or empty; it is required")
        return
    if not isinstance(scopes, list) or not all(isinstance(s, str) for s in scopes):
        report.fails.append("AssignableScopes: must be a list of strings")
        return
    max_scopes = limits["max_assignable_scopes"]["value"]
    if any(len(scope) > MAX_STRING for scope in scopes):
        report.fails.append(f"AssignableScopes: a scope is longer than {MAX_STRING} characters")
        return
    if len(scopes) > max_scopes:
        report.fails.append(f"AssignableScopes: {len(scopes)} scopes, the maximum is {max_scopes}")
    management_groups = 0
    clean = True
    for scope in scopes:
        if UNPRINTABLE.search(scope):
            report.fails.append(f"AssignableScopes: {q(scope)} holds spaces or control characters")
            clean = False
        elif scope.strip() == "/":
            report.fails.append("AssignableScopes: the root scope (/) is not allowed for a custom role")
            clean = False
        elif "*" in scope:
            report.fails.append(f"AssignableScopes: {q(scope)}: wildcards are not allowed")
            clean = False
        elif PLACEHOLDER.search(scope):
            report.checks.append(f"AssignableScopes: {q(scope)} holds a placeholder; fill in the real id")
            clean = False
        elif MANAGEMENT_GROUP.fullmatch(scope):
            management_groups += 1
        elif RESOURCE.fullmatch(scope):
            report.checks.append(
                f"AssignableScopes: {q(scope)} is a single resource. Not recommended: it uses up the tenant's "
                "custom roles; make the role assignable at a resource group and assign it narrowly"
            )
            clean = False
        elif not (SUBSCRIPTION.fullmatch(scope) or RESOURCE_GROUP.fullmatch(scope)):
            report.checks.append(
                f"AssignableScopes: {q(scope)} is not a subscription, resource group or management group id"
            )
            clean = False
    allowed_mgs = limits["management_groups_in_assignable_scopes"]["value"]
    if management_groups > allowed_mgs:
        report.fails.append(
            f"AssignableScopes: {management_groups} management groups; a custom role may name {allowed_mgs}"
        )
        clean = False
    if management_groups and role.get("DataActions"):
        report.checks.append(
            "AssignableScopes: the role has DataActions and a management group. It can be defined there but "
            "not assigned at the management group itself: assign it at the subscriptions beneath"
        )
        clean = False
    if clean:
        report.clean.append("assignable scopes")


def check_text(role: dict, report: Report, limits: dict) -> None:
    for field, maximum, recommended in (
        ("name", limits["role_name_max"]["value"], limits["role_name_recommended_max"]["value"]),
        ("description", limits["description_max"]["value"], limits["description_recommended_max"]["value"]),
    ):
        value = role.get(field)
        if not isinstance(value, str) or not value.strip():
            report.fails.append(f"{field}: missing or not a string; a custom role needs one")
        elif len(value) > maximum:
            report.fails.append(f"{field}: {len(value)} characters, the maximum is {maximum}")
        elif len(value) > recommended:
            report.checks.append(f"{field}: {len(value)} characters, over the recommended {recommended}")


def escalation(effective: set[str], role: dict, ops: Operations, report: Report, refs: Path) -> int:
    rules = json.loads((refs / "escalation.json").read_text(encoding="utf-8"))["rules"]
    privileged = json.loads((refs / "privileged.json").read_text(encoding="utf-8"))
    flags = 0
    actions = role.get("Actions") if isinstance(role.get("Actions"), list) else []
    literal_privileged = [a for a in actions if isinstance(a, str) and a.strip() in ("*", "*/write", "*/delete")]
    specific = [a.lower() for a in privileged["actions"] if "*" not in a]
    hit = sorted(ops.published(k, "control") for k in effective if k in specific)
    if literal_privileged or hit:
        flags += 1
        report.checks.append(
            "escalation: privileged administrator role: it includes "
            + ", ".join(literal_privileged + hit)
            + ". A role with any of these is privileged (role-definitions, Privileged administrator role definition)"
        )
    for rule in rules:
        pattern = re.compile(rule["regex"], re.IGNORECASE) if rule.get("regex") else None
        literals = {x.lower() for x in rule.get("literal", [])}
        matched = sorted(
            ops.published(k, "control") for k in effective if k in literals or (pattern and pattern.search(k))
        )
        if not matched:
            continue
        flags += 1
        shown = matched[:10]
        report.checks.append(
            f"escalation: {rule['label']}: {', '.join(shown)}"
            + (f" and {len(matched) - len(shown)} more" if len(matched) > len(shown) else "")
            + f". {rule['reason']} Source: {rule['source']}"
        )
    return flags


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check an Azure custom role definition.")
    parser.add_argument("role", help="the role definition JSON file")
    parser.add_argument("--expand", action="store_true", help="list every operation each wildcard grants")
    parser.add_argument("--limit", type=int, default=12, help="operations shown per wildcard without --expand")
    parser.add_argument("--refs", default=str(REFS), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    refs = Path(args.refs)

    try:
        ops = Operations(refs)
        limits = json.loads((refs / "limits.json").read_text(encoding="utf-8"))["limits"]
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        print(f"FAIL data: cannot read the reference data: {exc}")
        print("Passes: none")
        return 2
    try:
        role, shape = normalise(load_json(args.role))
    except (InputError, ValueError) as exc:
        print(f"FAIL file: cannot read a role definition from it: {exc}")
        print("Passes: none")
        return 2

    report = Report()
    check_text(role, report, limits)
    expanded, rows = check_strings(role, ops, report, args.expand, args.limit)
    if role.get("NotActions") or role.get("NotDataActions"):
        report.infos.append(
            "NotActions and NotDataActions only subtract from this role. They are not a deny: another role "
            "assignment can still grant the same operations"
        )
    for key, base in (("NotActions", "Actions"), ("NotDataActions", "DataActions")):
        unused = expanded[key] - expanded[base]
        if unused and expanded[key]:
            report.checks.append(f"{key}: {len(unused)} operation(s) it removes are not granted by {base} anyway")
    effective = expanded["Actions"] - expanded["NotActions"]
    effective_data = expanded["DataActions"] - expanded["NotDataActions"]
    flags = escalation(effective, role, ops, report, refs)
    if not flags:
        report.clean.append("no escalation path found")
    check_scopes(role, report, limits)
    if role.get("blocks", 1) > 1:
        report.checks.append(f"permissions: {role['blocks']} blocks; the CLI and Terraform outputs merge them into one")
    if not any(f.startswith(("Actions", "NotActions", "DataActions", "NotDataActions")) for f in report.fails):
        report.clean.append("every operation string exists in its plane")
    if not any(" wildcard" in c for c in report.checks):
        report.clean.append("no wildcards")

    print("| Operation | List | Plane | Grants | Note |")
    print("|---|---|---|---|---|")
    for operation, key, plane, count, note in rows:
        shown = f"`{operation}`" if not note else cell(operation)
        print(f"| {shown} | {key} | {plane} | {count} | {note} |")
    print()
    print(f"Effective: {len(effective)} control plane and {len(effective_data)} data plane operation(s) today.")
    print()
    report.infos.append(
        f"read as the {shape} shape; custom roles per tenant: {limits['custom_roles_per_tenant']['value']}"
    )
    report.infos.append(
        f"data: Azure resource provider operations, {ops.source['repository']} at {ops.source['commit'][:12]}, "
        f"read {ops.source['read']}"
    )
    report.print()
    return 1 if report.fails else 0


if __name__ == "__main__":
    sys.exit(main())
