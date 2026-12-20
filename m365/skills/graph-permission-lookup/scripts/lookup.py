#!/usr/bin/env python3
"""Least privileged Microsoft Graph permissions for a list of calls.

Reads references/graph-paths.json (Microsoft's published permission data) and, for every call
(`METHOD /path`), prints the least privileged permission for each scheme (delegated work or school,
delegated personal account, application), whether it needs admin consent, the higher privileged
permissions that also work, and narrower options. Then FAIL, CHECK and INFO lines, then a Passes
line. Standard library only, no network.

    python scripts/lookup.py "GET /users/{id}/manager" "POST /users/{id}/sendMail"
    python scripts/lookup.py --file code.txt          # finds METHOD /path and Graph URLs in text
    python scripts/lookup.py --find-path users manager # lists the published paths that match words
    python scripts/lookup.py ... --json result.json    # also writes the result for the review skill

Exit codes: 0 no FAIL, 1 any FAIL, 2 input cannot be read.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
REFS = HERE.parent / "references"
sys.path.insert(0, str(HERE))

from safe_io import InputError, cell, load_json, q, read_text  # noqa: E402 (path set above)

MAX_CALLS = 1000
MAX_CALL_LENGTH = 2048
METHOD_LIKE = re.compile(r"^\s*([A-Z]{3,10})\s+(?:https://\S+|/\S*)")
SCHEME_NAMES = {"D": "Delegated (work or school)", "P": "Delegated (personal account)", "A": "Application"}
METHODS = ("GET", "POST", "PATCH", "PUT", "DELETE")
CALL_RE = re.compile(
    r"\b(GET|POST|PATCH|PUT|DELETE)\s+[`'\"]?((?:https://[a-z0-9.-]+)?/(?:\('[^'\s]*'\)|[^\s`'\"<>])*)",
    re.IGNORECASE,
)
URL_RE = re.compile(r"https://(?:graph\.microsoft\.com|graph\.microsoft\.us|dod-graph\.microsoft\.us|"
                    r"microsoftgraph\.chinacloudapi\.cn)(/[^\s`'\"<>)]*)", re.IGNORECASE)
KEY_SEGMENT = re.compile(r"^([A-Za-z0-9_.]+)\('?([^'=()]*)'?\)$")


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
        raise InputError("the reference file is not a JSON object")
    return value


def normalise(raw: str) -> tuple[str, list[str]]:
    """A request path in the published template style, and notes on what was changed."""
    notes = []
    path = urllib.parse.unquote(raw.strip())
    path = re.sub(r"^https://[^/]+", "", path, flags=re.IGNORECASE)
    path = path.split("#", 1)[0]
    if "?" in path:
        path, _ = path.split("?", 1)
        notes.append("query string left out")
    match = re.match(r"^/(v1\.0|beta)(/|$)", path, flags=re.IGNORECASE)
    if match:
        path = path[len(match.group(1)) + 1 :] or "/"
    # Path-based addressing (drive items, sites by server-relative path): the published templates
    # hold the whole path between the colons as one {id}.
    addressed = re.sub(r":/[^:]*:", ":/{id}:", path)
    if addressed == path:
        addressed = re.sub(r":/[^:]+$", ":/{id}", path)
    if addressed != path:
        notes.append("path-based addressing read as {id}")
        path = addressed
    segments = []
    for segment in path.strip("/").split("/"):
        if not segment:
            continue
        key = KEY_SEGMENT.match(segment)
        if key and key.group(2):
            segments += [key.group(1), "{id}"]
            notes.append(f"key syntax {q(segment)} read as {q(key.group(1) + '/{id}')}")
        else:
            segments.append(segment)
    return "/" + "/".join(segments), notes


PLACEHOLDER = re.compile(r"^\{[^}]*\}:?$")


def segment_pattern(segment: str) -> tuple[re.Pattern, str]:
    """The segment as a regex, and its kind: literal, placeholder (only a {name}) or mixed."""
    kind = "literal" if "{" not in segment else ("placeholder" if PLACEHOLDER.match(segment) else "mixed")
    parts = re.split(r"(\{[^}]*\})", segment.lower())
    regex = "".join("[^/]+" if p.startswith("{") and p.endswith("}") else re.escape(p) for p in parts)
    return re.compile("^" + regex + "$"), kind


class Index:
    def __init__(self, data: dict) -> None:
        self.data = data
        self.permissions = data["permissions"]
        self.by_length: dict[int, list[tuple[str, list]]] = {}
        for template in data["paths"]:
            segments = [s for s in template.strip("/").split("/") if s]
            compiled = [segment_pattern(s) for s in segments]
            self.by_length.setdefault(len(segments), []).append((template, compiled))

    def match(self, path: str) -> list[str]:
        segments = [s.lower() for s in path.strip("/").split("/") if s]
        best: list[str] = []
        best_score = -1
        for template, compiled in self.by_length.get(len(segments), []):
            score = 0
            for value, (pattern, kind) in zip(segments, compiled, strict=True):
                if PLACEHOLDER.match(value):
                    if kind != "placeholder" or value.endswith(":") != pattern.pattern.endswith(":$"):
                        break
                elif not pattern.match(value):
                    break
                score += 1 if kind == "literal" else 0
            else:
                if score > best_score:
                    best, best_score = [template], score
                elif score == best_score:
                    best.append(template)
        return best

    def level(self, name: str, code: str) -> int:
        value = self.permissions.get(name, {}).get(code)
        return value[0] if value and value[0] is not None else 99

    def consent(self, name: str, code: str) -> bool | None:
        value = self.permissions.get(name, {}).get(code)
        return value[1] if value else None


def writes(name: str) -> int:
    """1 when the operation part of the name writes. The Graph naming pattern is
    {resource}.{operation}.{constraint}, and ReadWrite is "read, create, update, and delete"."""
    parts = name.split(".")
    return 1 if len(parts) > 1 and "Write" in parts[1] else 0


def constraint(name: str) -> str:
    return name.rsplit(".", 1)[-1] if "." in name else ""


def resolve(
    index: Index, narrower: dict, method: str, raw_path: str, report: Report, ambiguous: set[str]
) -> dict:
    path, notes = normalise(raw_path)
    call = f"{method} {path}"
    shown = q(call)
    for note in notes:
        report.checks.append(f"{shown}: {note}")
    templates = index.match(path)
    if not templates:
        report.fails.append(
            f"{shown}: no published path matches. Check the path against the Graph API reference, or "
            "run --find-path with words from it. Do not treat this as needing no permission."
        )
        return {"call": call, "matched": None, "schemes": {}}
    if len(templates) > 1:
        report.checks.append(f"{shown}: matches {len(templates)} published paths equally: {', '.join(templates)}")
    rows: dict[str, list] = {}
    for template in templates:
        for row in index.data["paths"][template].get(method, []):
            rows.setdefault(row[0], row)
    if not rows:
        methods = sorted({m for t in templates for m in index.data["paths"][t]})
        report.fails.append(f"{shown}: the path is published for {', '.join(methods)}, not {method}")
        return {"call": call, "matched": templates[0], "schemes": {}}

    result = {"call": call, "matched": templates[0], "schemes": {}}
    is_me = path.lower() == "/me" or path.lower().startswith("/me/")
    for code, label in SCHEME_NAMES.items():
        allowed = [r for r in rows.values() if code in r[1]]
        if not allowed:
            continue
        if is_me and code == "A" and narrower.get("me_endpoint"):
            report.checks.append(
                f"{shown}: the data lists application permissions for this path, but "
                f"{narrower['me_endpoint']['sentence']} For an app without a signed-in user, call the "
                "/users/{id} form of the path instead"
            )
            continue
        def rank(row: list, code: str = code) -> tuple:
            return (index.level(row[0], code), writes(row[0]), row[0])

        least = sorted((r for r in allowed if code in r[2]), key=rank)
        others = sorted((r for r in allowed if code not in r[2]), key=rank)
        unranked = [r[0] for r in least if index.level(r[0], code) == 99]
        if unranked and len(unranked) < len(least):
            least = [r for r in least if r[0] not in unranked]
            ambiguous.add(call)
            report.checks.append(
                f"{shown} {label}: the data also marks {', '.join(unranked)} as least privileged but publishes no "
                f"privilege level for it in this scheme. Compare it with {least[0][0]} by its description"
            )
        if least:
            pick = least[0]
            ties = [r[0] for r in least[1:] if rank(r)[:2] == rank(pick)[:2]]
            writers = [r[0] for r in least[1:] if rank(r)[0] == rank(pick)[0] and r[0] not in ties]
            if ties:
                ambiguous.add(call)
                report.checks.append(
                    f"{shown} {label}: the data marks {pick[0]} and {', '.join(ties)} as least privileged at "
                    "the same privilege level. Choose by what the app does."
                )
            if writers:
                report.infos.append(
                    f"{shown} {label}: the data also marks {', '.join(writers)} as least privileged at the same "
                    f"level; {pick[0]} is listed first because a ReadWrite operation also writes"
                )
            higher = [r[0] for r in least[1:] if r[0] not in ties] + [r[0] for r in others]
        else:
            pick = others[0]
            ties = []
            higher = [r[0] for r in others[1:]]
            ambiguous.add(call)
            report.checks.append(
                f"{shown} {label}: no permission is marked least privileged; {pick[0]} has the lowest "
                "privilege level of those allowed"
            )
        if pick[3]:
            report.checks.append(f"{shown} {label}: {pick[0]} also requires, as published: {pick[3]}")
        if pick[4]:
            report.checks.append(f"{shown} {label}: {pick[0]} is published for this path with query {pick[4]}")
        narrow = [
            r[0] for r in allowed
            if r[0] != pick[0] and (constraint(r[0]) in narrower["narrow_constraints"]
                                    or index.permissions.get(r[0], {}).get("type") == "RSC")
        ]
        exchange = code == "A" and pick[0] in narrower["exchange_scoped_permissions"]
        resource = pick[0].split(".", 1)[0]
        selected = (
            resource in {"Sites", "Files", "Lists", "ListItems"} and constraint(pick[0]) == "All"
        )
        admin_unit = code == "A" and resource in narrower["administrative_unit_resources"] and writes(pick[0])
        result["schemes"][code] = {
            "least": pick[0],
            "tied": ties,
            "unranked_least": unranked if unranked and pick[0] not in unranked else [],
            "admin_consent": index.consent(pick[0], code),
            "privilege_level": None if index.level(pick[0], code) == 99 else index.level(pick[0], code),
            "higher": higher,
            "narrower": sorted(narrow),
            "exchange_rbac": exchange,
            "selected_scopes": narrower["sharepoint_selected_scopes"] if selected else [],
            "administrative_unit": admin_unit,
            "also_requires": pick[3],
        }
        if narrow:
            report.infos.append(f"{shown} {label}: narrower options in the data: {', '.join(sorted(narrow))}")
        if selected:
            report.infos.append(
                f"{shown} {label}: {pick[0]} reaches every site; the Selected scopes "
                f"({', '.join(narrower['sharepoint_selected_scopes'])}) reach only the sites, lists, items or "
                "files the app is then granted one by one"
            )
        if admin_unit:
            report.infos.append(
                f"{shown} {label}: instead of {pick[0]} across the tenant, a Microsoft Entra role assigned to the "
                "service principal at administrative unit scope limits it to the objects in that unit"
            )
        if exchange:
            report.infos.append(
                f"{shown} {label}: {pick[0]} can be scoped to a set of mailboxes with RBAC for Applications in "
                "Exchange Online; the Entra grant must then be removed, or the scope has no effect"
            )
    return result


def yes_no(value: bool | None) -> str:
    return "unknown" if value is None else ("yes" if value else "no")


def table(results: list[dict]) -> list[str]:
    lines = [
        "| Call | Scheme | Least privileged | Admin consent | Level | Higher privileged that also work |",
        "|---|---|---|---|---|---|",
    ]
    for item in results:
        if not item["schemes"]:
            lines.append(f"| {cell(item['call'])} | none | not found | | | |")
            continue
        for code, value in item["schemes"].items():
            higher = ", ".join(value["higher"][:6]) + (" and more" if len(value["higher"]) > 6 else "")
            level = value["privilege_level"] if value["privilege_level"] is not None else "unknown"
            lines.append(
                f"| {cell(item['call'])} | {SCHEME_NAMES[code]} | `{value['least']}` | "
                f"{yes_no(value['admin_consent'])} | {level} of 5 | {higher or 'none'} |"
            )
    return lines


def extract_calls(text: str) -> list[tuple[str, str, bool]]:
    """(method, path, method_assumed) for every call written as METHOD /path or as a Graph URL."""
    found: list[tuple[str, str, bool]] = []
    spans = []
    for match in CALL_RE.finditer(text):
        found.append((match.group(1).upper(), match.group(2), False))
        spans.append(match.span(2))
    for match in URL_RE.finditer(text):
        if any(start <= match.start() < end for start, end in spans):
            continue
        found.append(("GET", match.group(0), True))
    seen = set()
    unique = []
    for item in found:
        if (item[0], item[1]) not in seen:
            seen.add((item[0], item[1]))
            unique.append(item)
    return unique


def find_paths(index: Index, words: list[str], limit: int = 40) -> int:
    needles = [w.lower() for w in words]
    hits = [t for t in index.data["paths"] if all(n in t.lower() for n in needles)]
    for template in sorted(hits, key=lambda t: (len(t), t))[:limit]:
        print(f"{', '.join(sorted(index.data['paths'][template]))} {template}")
    print(f"INFO {len(hits)} published paths contain {' and '.join(q(n) for n in needles)}"
          + (f"; the first {limit} by length are shown" if len(hits) > limit else ""))
    print("Passes: none" if not hits else "Passes: path search")
    return 0 if hits else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Least privileged Microsoft Graph permissions for calls.")
    parser.add_argument("calls", nargs="*", help='calls such as "GET /users/{id}/manager"')
    parser.add_argument("--file", help="a text or code file to read calls from")
    parser.add_argument("--find-path", nargs="+", metavar="WORD", help="list published paths containing words")
    parser.add_argument("--json", help="also write the result as JSON to this file")
    parser.add_argument("--data", default=str(REFS / "graph-paths.json"), help=argparse.SUPPRESS)
    parser.add_argument("--narrower", default=str(REFS / "narrower.json"), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    try:
        index = Index(load(Path(args.data)))
        narrower = load(Path(args.narrower))
    except (InputError, KeyError, TypeError) as exc:
        print(f"FAIL data: cannot read the reference data: {exc}")
        print("Passes: none")
        return 2
    if args.find_path:
        return find_paths(index, args.find_path)

    report = Report()
    calls: list[tuple[str, str, bool]] = []
    if len(args.calls) > MAX_CALLS:
        print(f"FAIL input: {len(args.calls)} calls, this lookup reads at most {MAX_CALLS} at a time")
        print("Passes: none")
        return 1
    for item in args.calls:
        if len(item) > MAX_CALL_LENGTH:
            report.fails.append(f"{q(item)}: longer than {MAX_CALL_LENGTH} characters, not read")
            continue
        parts = item.strip().split(None, 1)
        if len(parts) == 2 and parts[0].upper() in METHODS:
            calls.append((parts[0].upper(), parts[1], False))
        elif parts:
            calls.append(("GET", parts[-1], True))
    if args.file:
        try:
            text = read_text(args.file)
        except InputError as exc:
            print(f"FAIL file: cannot read it: {exc}")
            print("Passes: none")
            return 2
        from_file = extract_calls(text)
        for number, line in enumerate(text.splitlines(), start=1):
            match = METHOD_LIKE.match(line)
            if match and match.group(1) not in METHODS:
                report.checks.append(
                    f"line {number}: {q(match.group(1))} is not a method Graph takes "
                    f"({', '.join(METHODS)}); the line was not read"
                )
        if not from_file:
            report.fails.append("file: no METHOD /path call or Graph URL found in it")
        else:
            lines = sum(1 for line in text.splitlines() if line.strip())
            report.infos.append(
                f"file: {len(from_file)} call(s) found in {lines} line(s) with text; a line with no "
                "METHOD /path call or Graph URL in it was not read"
            )
        calls += from_file[: MAX_CALLS]
        if len(from_file) > MAX_CALLS:
            report.fails.append(f"file: {len(from_file)} calls, only the first {MAX_CALLS} were read")
    if not calls:
        if not report.fails:
            report.fails.append(
                "input: no calls given. Write each as METHOD /path, for example GET /users/{id}/manager"
            )
        report.print()
        return 1

    results = []
    ambiguous: set[str] = set()
    for method, raw, assumed in calls:
        if assumed:
            report.checks.append(f"{q(raw)}: no method given, GET assumed")
        results.append(resolve(index, narrower, method, raw, report, ambiguous))

    source = index.data.get("source", {})
    report.infos.append(
        f"data: Microsoft Graph permission data, {source.get('repository', '')} at "
        f"{str(source.get('commit', ''))[:12]}, read {source.get('read', 'unknown')}"
    )
    resolved = sum(1 for r in results if r["schemes"])
    if resolved == len(results):
        report.clean.append(f"all {resolved} calls matched a published path")
    if resolved and not ambiguous:
        report.clean.append("one least privileged permission per scheme")

    print("\n".join(table(results)))
    print()
    report.print()
    if args.json:
        Path(args.json).write_text(
            json.dumps({"source": source, "calls": results}, indent=1) + "\n", encoding="utf-8"
        )
    return 1 if report.fails else 0


if __name__ == "__main__":
    sys.exit(main())
