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
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REFS = HERE.parent / "references"
sys.path.insert(0, str(HERE))

from safe_io import InputError, load_json, parse_json, q, read_text  # noqa: E402 (path set above)

MAX_REQUESTED = 2000
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,127}$")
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
    value = load_json(path, max_bytes=50 * 1024 * 1024)
    if not isinstance(value, dict):
        raise InputError(f"{path.name} is not a JSON object")
    return value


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


def parse_text(
    text: str, default: str | None, report: Report
) -> list[tuple[str, str | None]]:
    """Every permission on every line. A line with no name is a FAIL; a word that is neither a
    name nor a scheme is a CHECK, so nothing is passed over in silence."""
    requested = []
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.split("#", 1)[0].strip().strip("-*").strip()
        if not line:
            continue
        tokens = [t for t in re.split(r"[\s,:;()|`'\"]+", line) if t]
        codes = {SCHEME_WORDS[t.lower()] for t in tokens if t.lower() in SCHEME_WORDS}
        names = [t for t in tokens if t.lower() not in SCHEME_WORDS and ("." in t or t[:1].isupper())]
        others = [t for t in tokens if t.lower() not in SCHEME_WORDS and t not in names]
        if not names:
            report.fails.append(f"line {number} {q(line)}: no permission name found")
            continue
        if others:
            report.checks.append(
                f"line {number}: {', '.join(q(t) for t in others)} not read; write a scheme as "
                "Application or Delegated"
            )
        for name in names:
            if len(codes) > 1:
                requested += [(name, "A"), (name, "D")]
            else:
                requested.append((name, next(iter(codes)) if codes else default))
    return requested


def parse_manifest(document, data: Data, report: Report) -> list[tuple[str, str | None]]:
    """requiredResourceAccess from an app manifest, an application object, or the bare list."""
    if isinstance(document, dict):
        entries = document.get("requiredResourceAccess", document.get("required_resource_access"))
        if entries is None:
            report.fails.append("manifest: no requiredResourceAccess in it")
            return []
    else:
        entries = document
    if not isinstance(entries, list):
        report.fails.append("requiredResourceAccess: must be a list")
        return []
    requested = []
    for number, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            report.fails.append(f"requiredResourceAccess entry {number}: must be an object")
            continue
        app_id = entry.get("resourceAppId", entry.get("resource_app_id", ""))
        access = entry.get("resourceAccess", entry.get("resource_access", []))
        if not isinstance(app_id, str) or not isinstance(access, list):
            report.fails.append(
                f"requiredResourceAccess entry {number}: resourceAppId must be a string and resourceAccess a list"
            )
            continue
        if app_id.lower() != GRAPH_APP_ID:
            report.checks.append(
                f"resourceAppId {q(app_id)}: not Microsoft Graph, {len(access)} permission(s) not assessed"
            )
            continue
        for item in access:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str) \
                    or not isinstance(item.get("type"), str):
                report.fails.append(f"resourceAccess item {q(item)}: needs a string id and a string type")
                continue
            perm_id = item["id"].lower()
            kind = item["type"]
            code = {"Role": "A", "Scope": "D"}.get(kind)
            found = data.by_id.get(perm_id)
            if code is None:
                report.fails.append(f"id {q(perm_id)}: type {q(kind)} must be Role (application) or Scope (delegated)")
            elif not found:
                report.fails.append(f"id {q(perm_id)} ({kind}): not a Microsoft Graph permission in the reference")
            elif found[1] != code:
                report.fails.append(
                    f"id {q(perm_id)}: is the {LABEL[found[1]].lower()} id of {found[0]}, but the type says {kind}"
                )
            else:
                requested.append((found[0], code))
    return requested


def read_calls(path: Path, report: Report) -> list[dict]:
    """The lookup skill's JSON, checked shape by shape: a malformed call is a FAIL, never skipped."""
    document = load_json(path)
    calls = document.get("calls") if isinstance(document, dict) else None
    if not isinstance(calls, list):
        raise InputError("no calls list in it: pass the file the lookup skill wrote with --json")
    good = []
    for number, call in enumerate(calls, start=1):
        schemes = call.get("schemes") if isinstance(call, dict) else None
        if not isinstance(call, dict) or not isinstance(call.get("call"), str) or not isinstance(schemes, dict):
            report.fails.append(f"calls entry {number}: not a lookup result, not read")
            continue
        if not all(code in ("A", "D", "P") and scheme_ok(scheme) for code, scheme in schemes.items()):
            report.fails.append(
                f"calls entry {number} {q(call['call'])}: its schemes are not a lookup result, not read"
            )
            continue
        good.append(call)
    return good


def scheme_ok(scheme: object) -> bool:
    """One scheme as the lookup writes it: a least name and lists of names."""
    if not isinstance(scheme, dict) or not isinstance(scheme.get("least"), str):
        return False
    lists = [scheme.get(k, []) for k in ("tied", "unranked_least", "higher")]
    return all(isinstance(x, list) and all(isinstance(n, str) for n in x) for x in lists)


def writes(name: str) -> bool:
    """The operation part writes. Graph names are {resource}.{operation}.{constraint}."""
    parts = name.split(".")
    return len(parts) > 1 and "Write" in parts[1]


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
    description = (value[2] or "").lower()
    access = [p for p in data.risk.get("access_control_phrases", []) if p in description]
    if access and writes(name):
        reasons.append(
            f"it changes access: its description mentions {', '.join(repr(p) for p in access)}. Role management "
            "is the grant admin consent page's first example of a highly privileged operation"
            + ("; delegated, it is limited to what the signed-in user may do" if code == "D" else "")
        )
    if code == "A":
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
    except (InputError, KeyError, TypeError, AttributeError) as exc:
        print(f"FAIL data: cannot read the reference data: {exc}")
        print("Passes: none")
        return 2
    report = Report()
    default = {"application": "A", "delegated": "D"}.get(args.scheme or "")
    requested: list[tuple[str, str | None]] = []
    if args.requested:
        try:
            text = read_text(args.requested)
            if text.lstrip()[:1] in ("{", "["):
                requested += parse_manifest(parse_json(text), data, report)
            else:
                requested += parse_text(text, default, report)
        except InputError as exc:
            print(f"FAIL file: cannot read it: {exc}")
            print("Passes: none")
            return 2
    requested += parse_text("\n".join(args.permission), default, report)
    if len(requested) > MAX_REQUESTED:
        print(f"FAIL input: {len(requested)} permissions, this review reads at most {MAX_REQUESTED}")
        print("Passes: none")
        return 1
    if not requested and not report.fails:
        print("FAIL input: no permissions given")
        print("Passes: none")
        return 1

    # Resolve names and schemes.
    resolved: list[tuple[str, str]] = []
    for name, code in requested:
        canonical = data.lower.get(name.lower())
        if not canonical:
            close = difflib.get_close_matches(name, list(data.by_name), n=3, cutoff=0.75) if NAME_RE.match(name) else []
            report.fails.append(
                f"{q(name)}: not a Microsoft Graph permission in the data"
                + (f"; did you mean {', '.join(close)}?" if close else "")
            )
            continue
        if canonical != name:
            report.checks.append(f"{q(name)}: the published name is {canonical}")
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
            calls = read_calls(Path(args.calls), report)
        except InputError as exc:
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
                        report.checks.append(f"{q(call['call'])}: has no {LABEL[code].lower()} permission in the data")
                    continue
                acceptable = [scheme["least"], *scheme.get("tied", []), *scheme.get("unranked_least", []),
                              *scheme.get("higher", [])]
                have = [p for p in acceptable if (p, code) in held]
                if not have:
                    report.fails.append(
                        f"missing: {q(call['call'])} needs {q(scheme['least'])} ({LABEL[code]}), and no requested "
                        "permission covers it"
                    )
                    continue
                for p in have:
                    least = p in (scheme["least"], *scheme.get("tied", []), *scheme.get("unranked_least", []))
                    needed_by.setdefault((p, code), []).append(q(call["call"]) + ("" if least else " (higher)"))
        for name, code in resolved:
            uses = needed_by.get((name, code), [])
            if not uses:
                report.checks.append(f"excessive: {name} ({LABEL[code]}) is not needed by any listed call")
            elif all(u.endswith("(higher)") for u in uses):
                report.checks.append(
                    f"excessive: {name} ({LABEL[code]}) is higher than any listed call needs: "
                    f"{', '.join(u.removesuffix(' (higher)') for u in uses)}"
                )
        unread = any(f.startswith("calls entry") for f in report.fails)
        if not unread and not any(f.startswith("missing") for f in report.fails):
            report.clean.append("every listed call is covered")
        if not unread and not any(c.startswith("excessive") for c in report.checks):
            report.clean.append("nothing excessive")
    else:
        report.infos.append("no --calls given: excessive and missing permissions are not assessed")

    # The table and risk.
    rows = [
        "| Permission | Scheme | Admin consent | Level | Who can grant | High risk because |",
        "|---|---|---|---|---|---|",
    ]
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
        report.checks.append(f"audience {q(args.audience)}: not in the limits table, limits not assessed")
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
