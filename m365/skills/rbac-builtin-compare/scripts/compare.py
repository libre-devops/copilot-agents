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
import json
import re
import sys
from pathlib import Path

REFS = Path(__file__).resolve().parent.parent / "references"
MARK = "\u0000"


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


def read_role(document) -> tuple[list[str], list[str], str | None]:
    if isinstance(document, list):
        if len(document) != 1:
            raise ValueError(f"the file holds {len(document)} roles; compare one at a time")
        document = document[0]
    body = first(document, "properties", default=None) or document
    permissions = first(body, "permissions", default=None)
    if permissions is not None:
        if isinstance(permissions, dict):
            permissions = [permissions]
        actions = [a for block in permissions for a in first(block, "actions", default=[]) or []]
        data = [a for block in permissions for a in first(block, "dataActions", default=[]) or []]
    else:
        actions = first(body, "Actions", default=[]) or []
        data = first(body, "DataActions", default=[]) or []
    return actions, data, first(body, "roleName", "Name", default=None)


def assess(role: dict, actions: list[str], data: list[str]) -> tuple[int, list[str]]:
    covered = 0
    missing = []
    for wanted, grants, excludes in (
        *((a, role["actions"], role["notActions"]) for a in actions),
        *((d, role["dataActions"], role["notDataActions"]) for d in data),
    ):
        if any(covers(g, wanted) for g in grants) and not any(overlaps(n, wanted) for n in excludes):
            covered += 1
        else:
            missing.append(wanted)
    return covered, missing


def combination(builtin: list[dict], actions: list[str], data: list[str], size: int = 3) -> list[dict]:
    """A few non-privileged roles that together cover everything, chosen greedily: most still
    uncovered first, then the fewest operations granted in total. Empty when none does."""
    wanted = set(actions) | {"data:" + d for d in data}
    cover: dict[str, set[str]] = {}
    for role in builtin:
        if role["privileged"]:
            continue
        _, missing = assess(role, actions, data)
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
        builtin = json.loads((Path(args.refs) / "builtin-roles.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"FAIL data: cannot read the reference data: {exc}")
        print("Passes: none")
        return 2
    actions, data, name = list(args.action), list(args.data_action), None
    if args.role:
        try:
            more_actions, more_data, name = read_role(json.loads(Path(args.role).read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError, ValueError, AttributeError) as exc:
            print(f"FAIL file: cannot read a role definition from it: {exc}")
            print("Passes: none")
            return 2
        actions += more_actions
        data += more_data
    actions = list(dict.fromkeys(a.strip() for a in actions if a.strip()))
    data = list(dict.fromkeys(d.strip() for d in data if d.strip()))
    report = Report()
    total = len(actions) + len(data)
    if not total:
        print("FAIL input: no Actions or DataActions to compare")
        print("Passes: none")
        return 1

    ranked = []
    for role in builtin["roles"]:
        if name and role["name"].lower() == name.lower():
            report.fails.append(f"name: {name} is the name of a built-in role; a custom role needs its own name")
        covered, missing = assess(role, actions, data)
        if covered:
            ranked.append((covered, role, missing))
    ranked.sort(key=lambda item: (-item[0], item[1]["privileged"], sum(item[1]["grants"]), item[1]["name"]))
    full = [item for item in ranked if item[0] == total]

    print("| Built-in role | Category | Covers | Grants in total (control, data) | Privileged | Not covered |")
    print("|---|---|---|---|---|---|")
    for covered, role, missing in ranked[: args.top]:
        not_covered = ", ".join(missing[:4]) + (" and more" if len(missing) > 4 else "")
        print(
            f"| {role['name']} (`{role['id']}`) | {role['category']} | {covered} of {total} | "
            f"{role['grants'][0]}, {role['grants'][1]} | {'yes' if role['privileged'] else 'no'} | "
            f"{not_covered or 'nothing'} |"
        )
    print()
    unprivileged = [item for item in full if not item[1]["privileged"]]
    if full and not unprivileged:
        report.infos.append(
            f"only privileged administrator roles cover everything ({', '.join(i[1]['name'] for i in full[:3])}); "
            "a custom role is justified"
        )
    if unprivileged:
        best = unprivileged[0][1]

        def same(role: dict) -> bool:
            return (
                sorted(x.lower() for x in role["actions"]) == sorted(x.lower() for x in actions)
                and sorted(x.lower() for x in role["dataActions"]) == sorted(x.lower() for x in data)
                and not role["notActions"] and not role["notDataActions"]
            )

        exact = [item[1]["name"] for item in unprivileged if same(item[1])]
        if exact:
            report.checks.append(
                f"the request is exactly the built-in role {' or '.join(exact)}: assign that instead"
            )
        else:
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
        combo = combination(builtin["roles"], actions, data)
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
