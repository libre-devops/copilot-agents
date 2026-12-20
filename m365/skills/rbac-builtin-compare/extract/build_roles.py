#!/usr/bin/env python3
"""Build references/builtin-roles.json from the Azure built-in roles documentation (CC BY 4.0).

Reads every page under `articles/role-based-access-control/built-in-roles/` in MicrosoftDocs/azure-docs,
pinned to a commit, and keeps each role's JSON definition: name, id, description, Actions,
NotActions, DataActions, NotDataActions. It then counts what each role grants today by expanding
its wildcards against the operations list the rbac-role-check skill extracted (read from that
skill's references; run its extract first), and marks the roles the privileged administrator
table makes privileged.

Needs network access; the skill's scripts never do, and this folder is never packaged.

    python extract/build_roles.py      # from the skill folder
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path

REPO = "MicrosoftDocs/azure-docs"
REF = "f7b00714dc559976c34e092517f43fa29f577669"
BASE = "articles/role-based-access-control/built-in-roles"
HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "references" / "builtin-roles.json"
CHECK_REFS = HERE.parent.parent / "rbac-role-check" / "references"
BLOCK = re.compile(r"```json\s*\n(\{.*?\})\s*\n```", re.DOTALL)


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "docs-extract"})
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 (fixed https URLs)
        return response.read()


def compile_pattern(pattern: str) -> re.Pattern:
    return re.compile("^" + ".*".join(re.escape(p) for p in pattern.lower().split("*")) + "$")


def expand(patterns: list[str], keys: list[str]) -> set[str]:
    out: set[str] = set()
    for pattern in patterns:
        regex = compile_pattern(pattern)
        out |= {k for k in keys if regex.match(k)}
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ref", default=REF)
    parser.add_argument("--check-refs", default=str(CHECK_REFS), help="the rbac-role-check references folder")
    args = parser.parse_args()
    check_refs = Path(args.check_refs)

    keys = {"control": [], "data": []}
    with (check_refs / "operations.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            keys[row["plane"]].append(row["operation"].lower())
    privileged = json.loads((check_refs / "privileged.json").read_text(encoding="utf-8"))["actions"]
    privileged_specific = {a.lower() for a in privileged if "*" not in a}
    privileged_literal = {a for a in privileged if "*" in a}

    listing = json.loads(fetch(f"https://api.github.com/repos/{REPO}/contents/{BASE}?ref={args.ref}"))
    pages = sorted(item["name"] for item in listing if item["name"].endswith(".md"))
    roles = []
    digests = {}
    for page in pages:
        body = fetch(f"https://raw.githubusercontent.com/{REPO}/{args.ref}/{BASE}/{page}")
        digests[page] = hashlib.sha256(body).hexdigest()
        for match in BLOCK.finditer(body.decode("utf-8")):
            try:
                role = json.loads(match.group(1))
            except json.JSONDecodeError:
                continue
            if role.get("roleType") != "BuiltInRole":
                continue
            blocks = role.get("permissions", [])
            lists = {
                key: sorted({item for block in blocks for item in block.get(key, [])})
                for key in ("actions", "notActions", "dataActions", "notDataActions")
            }
            control = expand(lists["actions"], keys["control"]) - expand(lists["notActions"], keys["control"])
            data = expand(lists["dataActions"], keys["data"]) - expand(lists["notDataActions"], keys["data"])
            is_privileged = bool(privileged_literal & set(lists["actions"])) or bool(privileged_specific & control)
            roles.append({
                "name": role["roleName"],
                "id": role.get("name", ""),
                # The repository allows no en or em dashes; a description keeps its words.
                "description": re.sub("[\u2013\u2014]", "-", role.get("description", "")),
                "category": page.removesuffix(".md"),
                **lists,
                "grants": [len(control), len(data)],
                "privileged": is_privileged,
            })
    roles.sort(key=lambda r: r["name"].lower())
    unique = {r["name"]: r for r in roles}
    data = {
        "source": {
            "repository": f"https://github.com/{REPO}",
            "path": BASE,
            "commit": args.ref,
            "licence": "CC BY 4.0",
            "read": dt.date.today().isoformat(),
            "pages": digests,
            "extracted_by": "extract/build_roles.py",
            "grants_counted_against": "rbac-role-check references/operations.csv",
            "note": "grants is [control plane, data plane] operations the role grants today, wildcards "
                    "expanded and NotActions subtracted. privileged follows the privileged administrator "
                    "role definition table.",
        },
        "roles": list(unique.values()),
    }
    OUT.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT.name}: {len(unique)} built-in roles, {OUT.stat().st_size} bytes, "
          f"{sum(r['privileged'] for r in unique.values())} privileged")
    return 0


if __name__ == "__main__":
    sys.exit(main())
