#!/usr/bin/env python3
"""Compare a custom role, or a list of operations, with every Azure built-in role.

For each built-in role it works out which of the requested Actions and DataActions the role
already grants (its wildcards matched, its NotActions subtracted), and ranks the roles that cover
the most for the least they grant in total. A built-in role that covers everything is the
answer before a custom role is: Microsoft maintains it. Prints a ranked table, then FAIL, CHECK
and INFO lines, then a Passes line. Standard library only, no network.

    python scripts/compare.py role.json
    python scripts/compare.py --action Microsoft.Web/sites/restart/action --action Microsoft.Web/sites/read
    python scripts/compare.py role.json --top 8

Exit codes: 0 no FAIL, 1 any FAIL, 2 input cannot be read.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REFS = HERE.parent / "references"
MARK = "\u0000"
MAX_STRING = 1024
MAX_STRINGS = 5000
KEYS = ("actions", "notActions", "dataActions", "notDataActions")
sys.path.insert(0, str(HERE))

from safe_io import InputError, cell, load_json, q  # noqa: E402 (path set above)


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


def compile_pattern(pattern: str) -> re.Pattern:
    return re.compile("^" + ".*".join(re.escape(p) for p in pattern.lower().split("*")) + "$", re.DOTALL)


def covers(granting: str, requested: str) -> bool:
    """True when every operation the requested string can mean is granted by the pattern.

    A requested wildcard is turned into a marker the pattern's own wildcard must absorb: a
    built-in Microsoft.Web/* covers Microsoft.Web/sites/*, and Microsoft.Web/sites/read does not.
    """
    return bool(compile_pattern(granting).match(requested.lower().replace("*", MARK)))


def overlaps(excluded: str, requested: str) -> bool:
    """True when a NotActions string removes some of what the requested string means."""
    if "*" not in requested:
        return bool(compile_pattern(excluded).match(requested.lower()))
    return covers(requested, excluded) or covers(excluded, requested)


def first(mapping: dict, *keys: str, default=None):
    lowered = {k.lower(): v for k, v in mapping.items()}
    for key in keys:
        if key.lower() in lowered:
            return lowered[key.lower()]
    return default


def read_role(document) -> tuple[dict[str, object], object]:
    """The four permission lists as given (validated later) and the name."""
    if isinstance(document, list):
        if len(document) != 1:
            raise ValueError(f"the file holds {len(document)} roles; compare one at a time")
        document = document[0]
    if not isinstance(document, dict):
        raise ValueError("the file must hold one role definition object")
    body = first(document, "properties", default=None) or document
    if not isinstance(body, dict):
        raise ValueError("properties must be an object")
    permissions = first(body, "permissions", default=None)
    lists: dict[str, object] = {}
    if permissions is not None:
        if isinstance(permissions, dict):
            permissions = [permissions]
        if not isinstance(permissions, list) or not all(isinstance(b, dict) for b in permissions):
            raise ValueError("permissions must be a list of objects")
        for key in KEYS:
            parts = [first(block, key, default=[]) for block in permissions]
            bad = next((part for part in parts if not isinstance(part, list)), None)
            lists[key] = bad if bad is not None else [item for part in parts for item in part]
    else:
        for key in KEYS:
            lists[key] = first(body, key, default=[])
    return lists, first(body, "roleName", "Name", default=None)


def clean_list(values: object, label: str, report: Report) -> list[str]:
    """The valid strings of one list. Anything else is a FAIL, never passed over."""
    if values is None:
        return []
    if not isinstance(values, list):
        report.fails.append(f"{label}: must be a list of strings")
        return []
    if len(values) > MAX_STRINGS:
        report.fails.append(f"{label}: {len(values)} strings, this comparison reads at most {MAX_STRINGS}")
        return []
    out: list[str] = []
    for value in values:
        if not isinstance(value, str) or not value.strip():
            report.fails.append(f"{label}: {q(value)} is not an operation string")
        elif len(value) > MAX_STRING:
            report.fails.append(f"{label}: {q(value)} is longer than {MAX_STRING} characters")
        elif value.count("*") > 1:
            report.fails.append(f"{label}: {q(value)} has more than one wildcard; run rbac-role-check")
        elif value.strip() not in out:
            out.append(value.strip())
    return out


def excused(excluded: str, request_not: list[str]) -> bool:
    """True when the request itself leaves out everything the built-in role's NotActions string
    removes, so that exclusion costs the request nothing."""
    return any(covers(own, excluded) for own in request_not)


def assess(role: dict, request: dict[str, list[str]]) -> tuple[int, list[str]]:
    """How many requested strings the role grants in full, after both sides' NotActions."""
    covered = 0
    missing = []
    for grant_key, not_key, want_key, own_not_key in (
        ("actions", "notActions", "actions", "notActions"),
        ("dataActions", "notDataActions", "dataActions", "notDataActions"),
    ):
        for wanted in request[want_key]:
            granted = any(covers(g, wanted) for g in role[grant_key])
            removed = [
                n for n in role[not_key]
                if overlaps(n, wanted) and not excused(n, request[own_not_key])
            ]
            if granted and not removed:
                covered += 1
            else:
                missing.append(wanted)
    return covered, missing


def combination(builtin: list[dict], request: dict[str, list[str]], size: int = 3) -> list[dict]:
    """A few non-privileged roles that together cover everything, chosen greedily: most still
    uncovered first, then the fewest operations granted in total. Empty when none does."""
    actions, data = request["actions"], request["dataActions"]
    wanted = set(actions) | {"data:" + d for d in data}
    cover: dict[str, set[str]] = {}
    for role in builtin:
        if role["privileged"]:
            continue
        _, missing = assess(role, request)
        got = {a for a in actions if a not in missing} | {"data:" + d for d in data if d not in missing}
        if got:
            cover[role["name"]] = got
    by_name = {r["name"]: r for r in builtin}
    chosen: list[dict] = []
    left = set(wanted)
    while left and len(chosen) < size:
        best = max(
            cover,
            key=lambda n: (len(cover[n] & left), -sum(by_name[n]["grants"]), n),
            default=None,
        )
        if best is None or not cover[best] & left:
            return []
        chosen.append(by_name[best])
        left -= cover.pop(best)
    return chosen if not left else []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare a custom role with the Azure built-in roles.")
    parser.add_argument("role", nargs="?", help="a role definition JSON file")
    parser.add_argument("--action", action="append", default=[], help="a control plane operation")
    parser.add_argument("--data-action", action="append", default=[], help="a data plane operation")
    parser.add_argument("--top", type=int, default=5)
    parser.add_argument("--refs", default=str(REFS), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    try:
        builtin = load_json(Path(args.refs) / "builtin-roles.json", max_bytes=50 * 1024 * 1024)
        if not isinstance(builtin, dict) or not isinstance(builtin.get("roles"), list):
            raise InputError("not the built-in roles file")
    except InputError as exc:
        print(f"FAIL data: cannot read the reference data: {exc}")
        print("Passes: none")
        return 2
    report = Report()
    given: dict[str, object] = {"actions": list(args.action), "dataActions": list(args.data_action)}
    name = None
    if args.role:
        try:
            lists, name = read_role(load_json(args.role))
        except (InputError, ValueError) as exc:
            print(f"FAIL file: cannot read a role definition from it: {exc}")
            print("Passes: none")
            return 2
        for key in KEYS:
            if isinstance(lists[key], list) and isinstance(given.get(key, []), list):
                given[key] = list(given.get(key, [])) + list(lists[key])
            else:
                given[key] = lists[key]
    labels = {"actions": "Actions", "notActions": "NotActions", "dataActions": "DataActions",
              "notDataActions": "NotDataActions"}
    request = {key: clean_list(given.get(key, []), labels[key], report) for key in KEYS}
    actions, data = request["actions"], request["dataActions"]
    if name is not None and not isinstance(name, str):
        report.fails.append("name: must be a string")
        name = None
    total = len(actions) + len(data)
    if not total:
        report.fails.append("input: no valid Actions or DataActions to compare")
        report.print()
        return 1

    ranked = []
    for role in builtin["roles"]:
        if name and role["name"].lower() == name.strip().lower():
            report.fails.append(f"name: {q(name)} is the name of a built-in role; a custom role needs its own name")
        covered, missing = assess(role, request)
        if covered:
            ranked.append((covered, role, missing))
    ranked.sort(key=lambda item: (-item[0], item[1]["privileged"], sum(item[1]["grants"]), item[1]["name"]))
    full = [item for item in ranked if item[0] == total]

    print("| Built-in role | Category | Covers | Grants in total (control, data) | Privileged | Not covered |")
    print("|---|---|---|---|---|---|")
    for covered, role, missing in ranked[: args.top]:
        not_covered = ", ".join(cell(m) for m in missing[:4]) + (" and more" if len(missing) > 4 else "")
        print(
            f"| {role['name']} (`{role['id']}`) | {role['category']} | {covered} of {total} | "
            f"{role['grants'][0]}, {role['grants'][1]} | {'yes' if role['privileged'] else 'no'} | "
            f"{not_covered or 'nothing'} |"
        )
    print()
    unprivileged = [item for item in full if not item[1]["privileged"]]

    def same(role: dict) -> bool:
        return all(sorted(x.lower() for x in role[key]) == sorted(x.lower() for x in request[key]) for key in KEYS)

    exact = [item[1] for item in full if same(item[1])]
    if exact:
        report.checks.append(
            "the request is exactly the built-in role "
            + " or ".join(r["name"] + (" (a privileged administrator role)" if r["privileged"] else "") for r in exact)
            + ": assign that instead"
        )
    if request["notActions"] or request["notDataActions"]:
        report.infos.append(
            "the request's own NotActions and NotDataActions were applied: a built-in role's exclusion counts "
            "against it only where the request does not exclude the same"
        )
    if full and not unprivileged and not exact:
        report.infos.append(
            f"only privileged administrator roles cover everything ({', '.join(i[1]['name'] for i in full[:3])}); "
            "a custom role is justified"
        )
    if unprivileged:
        best = unprivileged[0][1]
        if not exact:
            report.infos.append(
                f"{best['name']} covers everything requested and grants {best['grants'][0]} control plane and "
                f"{best['grants'][1]} data plane operations in total. Prefer it to a custom role if what it adds "
                "is acceptable; otherwise the custom role is justified"
            )
        report.infos.append(f"{best['name']}: {best['description']}")
        report.clean.append("a built-in role covers the request")
    elif full:
        pass  # only privileged roles cover it: said above
    elif ranked:
        report.infos.append(
            f"no built-in role covers all {total} operations; the closest, {ranked[0][1]['name']}, covers "
            f"{ranked[0][0]}. A custom role is justified"
        )
    else:
        report.infos.append("no built-in role grants any of the requested operations")
    if total > 1:
        combo = combination(builtin["roles"], request)
        if len(combo) > 1:
            report.infos.append(
                "these built-in roles together cover everything, none privileged: "
                + " + ".join(f"{r['name']} ({r['grants'][0]}, {r['grants'][1]})" for r in combo)
                + ". Two assignments of maintained roles can beat one custom role"
            )
    report.infos.append(
        f"data: Azure built-in roles, {builtin['source']['repository']} at {builtin['source']['commit'][:12]}, "
        f"read {builtin['source']['read']}; {len(builtin['roles'])} roles"
    )
    report.print()
    return 1 if report.fails else 0


if __name__ == "__main__":
    sys.exit(main())
