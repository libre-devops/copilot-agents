#!/usr/bin/env python3
"""Review a requested set of Microsoft Graph permissions.

Reads the permissions an app requests (an app manifest or application object with
`requiredResourceAccess`, or a plain list of `Name Application` or `Name Delegated` lines), checks
every name and identifier against Microsoft's published data, and prints a table of what each
needs (admin consent, privilege level, the roles that can grant it) with the reasons a permission
is high risk. Given the lookup skill's JSON for the calls the app makes, it also lists what is
excessive and what is missing. Then FAIL, CHECK and INFO lines, then a Passes line. Standard
library only, no network.

    python scripts/review.py requested.txt
    python scripts/review.py manifest.json --calls lookup.json
    python scripts/review.py --permission "Mail.Send:Application" --permission "User.Read:Delegated"

Exit codes: 0 no FAIL, 1 any FAIL, 2 input cannot be read.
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
GRAPH_APP_ID = "00000003-0000-0000-c000-000000000000"
LABEL = {"A": "Application", "D": "Delegated"}
SCHEME_WORDS = {
    "application": "A", "app": "A", "role": "A", "approle": "A", "apponly": "A",
    "delegated": "D", "scope": "D", "delegatedwork": "D", "delegatedpersonal": "D",
}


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


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


class Data:
    def __init__(self, refs: Path) -> None:
        self.permissions = load(refs / "permissions.json")
        self.risk = load(refs / "risk.json")
        self.consent = load(refs / "consent.json")
        self.limits = load(refs / "limits.json")
        self.by_name = self.permissions["permissions"]
        self.lower = {n.lower(): n for n in self.by_name}
        self.by_id: dict[str, tuple[str, str]] = {}
        for name, entry in self.by_name.items():
            for code, value in entry.get("ids", {}).items():
                self.by_id[value.lower()] = (name, code)
        self.mismatched = {
            item.rsplit(" ", 1)[0] for item in self.permissions["source"].get("id_mismatches_with_provisioning", [])
        }

    def scheme(self, name: str, code: str) -> list | None:
        """[level, admin consent, description] for the scheme; delegated falls back to personal."""
        entry = self.by_name.get(name, {})
        if code == "A":
            return entry.get("A")
        return entry.get("D") or entry.get("P")


def parse_text(text: str, default: str | None) -> tuple[list[tuple[str, str | None]], list[str]]:
    requested, problems = [], []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip().strip("-*").strip()
        if not line:
            continue
        tokens = [t for t in re.split(r"[\s,:;()|`]+", line) if t]
        name = next((t for t in tokens if "." in t or t[:1].isupper() and t.lower() not in SCHEME_WORDS), None)
        codes = {SCHEME_WORDS[t.lower()] for t in tokens if t.lower() in SCHEME_WORDS}
        if not name:
            problems.append(line)
            continue
        if len(codes) > 1:
            requested += [(name, "A"), (name, "D")]
        else:
            requested.append((name, codes.pop() if codes else default))
    return requested, problems


def parse_manifest(document, data: Data, report: Report) -> list[tuple[str, str | None]]:
    if isinstance(document, dict):
        entries = document.get("requiredResourceAccess") or document.get("required_resource_access") or []
    else:
        entries = document
    requested = []
    for entry in entries:
        app_id = str(entry.get("resourceAppId", entry.get("resource_app_id", ""))).lower()
        access = entry.get("resourceAccess", entry.get("resource_access", []))
        if app_id != GRAPH_APP_ID:
            report.checks.append(
                f"resourceAppId {app_id}: not Microsoft Graph, {len(access)} permission(s) not assessed"
            )
            continue
        for item in access:
            perm_id = str(item.get("id", "")).lower()
            kind = str(item.get("type", ""))
            code = {"Role": "A", "Scope": "D"}.get(kind)
            found = data.by_id.get(perm_id)
            if code is None:
                report.fails.append(f"id {perm_id}: type {kind!r} must be Role (application) or Scope (delegated)")
            elif not found:
                report.fails.append(f"id {perm_id} ({kind}): not a Microsoft Graph permission in the reference")
            elif found[1] != code:
                report.fails.append(
                    f"id {perm_id}: is the {LABEL[found[1]].lower()} id of {found[0]}, but the type says {kind}"
                )
            else:
                requested.append((found[0], code))
    return requested


def risk_reasons(name: str, code: str, value: list, data: Data) -> list[str]:
    reasons = []
    blocked = data.risk["blocked_for_agents"].get(name)
    if blocked and blocked["application" if code == "A" else "delegated"]:
        reasons.append("Microsoft blocks it for agent identities as a high-risk permission")
    if name in data.risk["use_with_caution"]:
        reasons.append("named under Permissions to use with caution in the Graph permissions overview")
    level = value[0]
    if isinstance(level, int) and level >= data.risk["high_privilege_level"]:
        reasons.append(f"privilege level {level} of 5 in Microsoft's permission data")
    if code == "A":
        description = value[2].lower()
        hits = [p for p in data.risk["tenant_wide_phrases"] if p in description]
        if hits:
            reasons.append(
                f"its description says {', '.join(repr(h) for h in hits)}: full access to all mailboxes or "
                "all sites, or user impersonation, is the grant admin consent page's example of a highly "
                "privileged operation"
            )
    return reasons


def consent_roles(code: str, needs_admin: bool, data: Data) -> str:
    if not needs_admin:
        return "user consent, if the tenant's consent policy allows it"
    rules = data.consent["rules"]
    if code == "A":
        roles = rules[0]["roles"]
    else:
        roles = rules[0]["roles"] + rules[1]["roles"]
    return ", ".join(roles)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Review a requested set of Microsoft Graph permissions.")
    parser.add_argument("requested", nargs="?", help="a manifest JSON file or a text list of permissions")
    parser.add_argument("--permission", action="append", default=[], help='"Name:Application" or "Name:Delegated"')
    parser.add_argument("--scheme", choices=("application", "delegated"), help="scheme for names given without one")
    parser.add_argument("--calls", help="the JSON the lookup skill wrote with --json, for excessive and missing")
    parser.add_argument("--call-scheme", choices=("application", "delegated", "both"),
                        help="the scheme the calls run under (default: the schemes requested)")
    parser.add_argument("--audience", default="AzureADMyOrg", help="the app's signInAudience, for the limits")
    parser.add_argument("--refs", default=str(REFS), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    try:
        data = Data(Path(args.refs))
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        print(f"FAIL data: cannot read the reference data: {exc}")
        print("Passes: none")
        return 2
    report = Report()
    default = {"application": "A", "delegated": "D"}.get(args.scheme or "")
    requested: list[tuple[str, str | None]] = []
    if args.requested:
        try:
            text = Path(args.requested).read_text(encoding="utf-8")
        except OSError as exc:
            print(f"FAIL file: cannot read it: {exc}")
            print("Passes: none")
            return 2
        try:
            requested += parse_manifest(json.loads(text), data, report)
        except json.JSONDecodeError:
            items, problems = parse_text(text, default)
            requested += items
            for line in problems:
                report.fails.append(f"line {line!r}: no permission name found")
    items, problems = parse_text("\n".join(args.permission), default)
    requested += items
    if not requested and not report.fails:
        print("FAIL input: no permissions given")
        print("Passes: none")
        return 1

    # Resolve names and schemes.
    resolved: list[tuple[str, str]] = []
    for name, code in requested:
        canonical = data.lower.get(name.lower())
        if not canonical:
            close = difflib.get_close_matches(name, list(data.by_name), n=3, cutoff=0.75)
            report.fails.append(
                f"{name}: not a Microsoft Graph permission in the data"
                + (f"; did you mean {', '.join(close)}?" if close else "")
            )
            continue
        if canonical != name:
            report.checks.append(f"{name}: the published name is {canonical}")
        codes = [code] if code else [c for c in ("A", "D") if data.scheme(canonical, c)]
        if not code:
            report.checks.append(
                f"{canonical}: no scheme given, assessed as {' and '.join(LABEL[c] for c in codes)}"
            )
        for c in codes:
            if not data.scheme(canonical, c):
                offered = [LABEL[x] for x in ("A", "D") if data.scheme(canonical, x)]
                report.fails.append(
                    f"{canonical}: has no {LABEL[c].lower()} form; it is offered as {', '.join(offered) or 'RSC only'}"
                )
                continue
            if (canonical, c) not in resolved:
                resolved.append((canonical, c))

    # Excessive and missing, from the lookup output.
    needed_by: dict[tuple[str, str], list[str]] = {}
    if args.calls:
        try:
            calls = load(Path(args.calls))["calls"]
        except (OSError, json.JSONDecodeError, KeyError) as exc:
            print(f"FAIL calls: cannot read the lookup JSON: {exc}")
            print("Passes: none")
            return 2
        app_codes = {c for _, c in resolved}
        if args.call_scheme:
            app_codes = {"application": {"A"}, "delegated": {"D"}, "both": {"A", "D"}}[args.call_scheme]
        elif len(app_codes) > 1:
            report.checks.append(
                "the request mixes application and delegated permissions, so every call was assessed under "
                "both; pass --call-scheme application or delegated if the calls run under one"
            )
        held = set(resolved)
        for call in calls:
            for code in sorted(app_codes):
                scheme = call["schemes"].get(code)
                if not scheme:
                    if call["schemes"]:
                        report.checks.append(f"{call['call']}: has no {LABEL[code].lower()} permission in the data")
                    continue
                acceptable = [scheme["least"], *scheme.get("tied", []), *scheme.get("unranked_least", []),
                              *scheme.get("higher", [])]
                have = [p for p in acceptable if (p, code) in held]
                if not have:
                    report.fails.append(
                        f"missing: {call['call']} needs {scheme['least']} ({LABEL[code]}), and no requested "
                        "permission covers it"
                    )
                    continue
                for p in have:
                    least = p in (scheme["least"], *scheme.get("tied", []), *scheme.get("unranked_least", []))
                    needed_by.setdefault((p, code), []).append(call["call"] + ("" if least else " (higher)"))
        for name, code in resolved:
            uses = needed_by.get((name, code), [])
            if not uses:
                report.checks.append(f"excessive: {name} ({LABEL[code]}) is not needed by any listed call")
            elif all(u.endswith("(higher)") for u in uses):
                report.checks.append(
                    f"excessive: {name} ({LABEL[code]}) is higher than any listed call needs: "
                    f"{', '.join(u.removesuffix(' (higher)') for u in uses)}"
                )
        if not any(f.startswith("missing") for f in report.fails):
            report.clean.append("every listed call is covered")
        if not any(c.startswith("excessive") for c in report.checks):
            report.clean.append("nothing excessive")
    else:
        report.infos.append("no --calls given: excessive and missing permissions are not assessed")

    # The table and risk.
    rows = ["| Permission | Scheme | Admin consent | Level | Who can grant | High risk because |", "|---|---|---|---|---|---|"]
    high = 0
    for name, code in resolved:
        value = data.scheme(name, code)
        reasons = risk_reasons(name, code, value, data)
        if reasons:
            high += 1
            report.checks.append(f"high risk: {name} ({LABEL[code]}): " + "; ".join(reasons))
        if name in data.mismatched:
            report.checks.append(
                f"{name}: Microsoft's two published sources give different ids; confirm the id in the tenant"
            )
        level = value[0] if value[0] is not None else "unknown"
        rows.append(
            f"| `{name}` | {LABEL[code]} | {'yes' if value[1] else 'no'} | {level} of 5 | "
            f"{consent_roles(code, value[1], data)} | {'; '.join(reasons) or 'none found'} |"
        )
    if resolved and not high:
        report.clean.append("no high-risk permission")
    if any(code == "A" for _, code in resolved):
        report.infos.append(
            f"application permissions: {consent_roles('A', True, data)} can grant admin consent for Microsoft "
            f"Graph application permissions; {', '.join(data.consent['rules'][1]['roles'])} cannot"
        )

    # Limits.
    limit = next((r for r in data.limits["limits"] if r["sign_in_audience"] == args.audience), None)
    if limit is None:
        report.checks.append(f"audience {args.audience}: not in the limits table, limits not assessed")
    elif len(resolved) > limit["max_graph_permissions"]:
        report.fails.append(
            f"limits: {len(resolved)} Microsoft Graph permissions, {args.audience} allows "
            f"{limit['max_graph_permissions']}"
        )
    else:
        report.clean.append(f"within the {limit['max_graph_permissions']} permission limit for {args.audience}")

    src = data.permissions["source"]
    report.infos.append(
        f"data: Graph permission data and reference read {src.get('read')}; consent roles from the grant admin "
        f"consent page read {data.consent['source'].get('read')}"
    )
    print("\n".join(rows))
    print()
    report.print()
    return 1 if report.fails else 0


if __name__ == "__main__":
    sys.exit(main())
