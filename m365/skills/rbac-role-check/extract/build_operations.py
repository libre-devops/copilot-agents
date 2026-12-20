#!/usr/bin/env python3
"""Build the rbac-role-check references from the Azure RBAC documentation (CC BY 4.0).

| Output | Read from |
|---|---|
| `references/operations.csv` | every page under `articles/role-based-access-control/permissions/`: each operation string, its plane (control for an Action table, data for a DataAction table) and its description |
| `references/privileged.json` | the "Privileged administrator role definition" table in `role-definitions.md` |
| `references/limits.json` | the custom role limits and property limits in `custom-roles.md`, each kept only when its quoted sentence is on the page |

Pinned to a commit of MicrosoftDocs/azure-docs. Needs network access; the skill's scripts never do,
and this folder is never packaged.

    python extract/build_operations.py                 # from the skill folder
    python extract/build_operations.py --ref <commit>  # another commit
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import re
import sys
import urllib.request
from pathlib import Path

REPO = "MicrosoftDocs/azure-docs"
REF = "f7b00714dc559976c34e092517f43fa29f577669"
BASE = "articles/role-based-access-control"
HERE = Path(__file__).resolve().parent
REFS = HERE.parent / "references"
ROW = re.compile(r"^>\s*\|\s*`([^`]+)`\s*\|\s*(.*?)\s*\|\s*$")

# Each limit is written only when its sentence is on custom-roles.md at the pinned commit.
LIMITS = [
    ("custom_roles_per_tenant", 5000, "Each tenant can have up to **5000** custom roles."),
    ("custom_roles_per_tenant_21vianet", 2000,
     "Microsoft Azure operated by 21Vianet can have up to 2000 custom roles for each tenant."),
    ("assignable_scopes_root_allowed", False, "You cannot set `AssignableScopes` to the root scope (`\"/\"`)."),
    ("assignable_scopes_wildcards_allowed", False, "You cannot use wildcards (`*`) in `AssignableScopes`."),
    ("wildcards_per_action_string", 1, "You can have only one wildcard in an action string."),
    ("management_groups_in_assignable_scopes", 1,
     "You can define only one management group in `AssignableScopes` of a custom role."),
    ("data_actions_assignable_at_management_group", False,
     "Custom roles with `DataActions` can't be assigned at the management group scope."),
    ("max_assignable_scopes", 2000, "Maximum number of `AssignableScopes` is 2,000."),
    ("role_name_max", 512, "Recommended maximum: 256 characters. Maximum: 512 characters."),
    ("role_name_recommended_max", 256, "Recommended maximum: 256 characters. Maximum: 512 characters."),
    ("description_max", 2048, "Recommended maximum: 512 characters. Maximum: 2,048 characters."),
    ("description_recommended_max", 512, "Recommended maximum: 512 characters. Maximum: 2,048 characters."),
    ("permission_strings_case_insensitive", True, "Permission strings are case-insensitive."),
]


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "docs-extract"})
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 (fixed https URLs)
        return response.read()


def raw(ref: str, path: str) -> bytes:
    return fetch(f"https://raw.githubusercontent.com/{REPO}/{ref}/{path}")


def parse_operations(text: str) -> list[tuple[str, str, str]]:
    rows = []
    plane = "control"
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            plane = "control"
        elif stripped.startswith("> | Action |"):
            plane = "control"
        elif stripped.startswith("> | **DataAction** |"):
            plane = "data"
        match = ROW.match(stripped)
        if match:
            description = " ".join(match.group(2).replace("\\|", "/").split())
            rows.append((match.group(1).strip(), plane, description))
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ref", default=REF)
    args = parser.parse_args()
    today = dt.date.today().isoformat()

    listing = json.loads(fetch(
        f"https://api.github.com/repos/{REPO}/contents/{BASE}/permissions?ref={args.ref}"
    ))
    pages = sorted(item["name"] for item in listing if item["name"].endswith(".md"))
    seen: dict[tuple[str, str], int] = {}
    rows: list[list[str]] = []
    digests = {}
    for page in pages:
        body = raw(args.ref, f"{BASE}/permissions/{page}")
        digests[page] = hashlib.sha256(body).hexdigest()
        for operation, plane, description in parse_operations(body.decode("utf-8")):
            key = (operation.lower(), plane)
            if key in seen:
                existing = rows[seen[key]]
                if description and description not in existing[2]:
                    existing[2] = f"{existing[2]} / {description}" if existing[2] else description
                continue
            seen[key] = len(rows)
            rows.append([operation, plane, description, page.removesuffix(".md")])
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["operation", "plane", "description", "category"])
    writer.writerows(sorted(rows, key=lambda r: (r[0].lower(), r[1])))
    (REFS / "operations.csv").write_text(buffer.getvalue(), encoding="utf-8")

    definitions = raw(args.ref, f"{BASE}/role-definitions.md")
    section = definitions.decode("utf-8").split("## Privileged administrator role definition", 1)[1]
    section = section.split("\n## ", 1)[0]
    privileged = [m.group(1) for m in map(ROW.match, (s.strip() for s in section.splitlines())) if m]
    if not privileged:
        print("privileged action table not found: the page layout changed, nothing written")
        return 1

    custom = raw(args.ref, f"{BASE}/custom-roles.md")
    custom_text = custom.decode("utf-8")
    limits = {}
    for key, value, sentence in LIMITS:
        if sentence not in custom_text:
            print(f"limit {key}: sentence not on the page, review LIMITS, nothing written")
            return 1
        limits[key] = {"value": value, "sentence": sentence}

    def source(path: str, body: bytes) -> dict:
        return {
            "url": f"https://github.com/{REPO}/blob/{args.ref}/{path}",
            "licence": "CC BY 4.0",
            "sha256": hashlib.sha256(body).hexdigest(),
            "read": today,
            "extracted_by": "extract/build_operations.py",
        }

    (REFS / "privileged.json").write_text(json.dumps({
        "source": {**source(f"{BASE}/role-definitions.md", definitions),
                   "page": "https://learn.microsoft.com/en-us/azure/role-based-access-control/role-definitions"
                           "#privileged-administrator-role-definition"},
        "actions": privileged,
    }, indent=1) + "\n", encoding="utf-8")
    (REFS / "limits.json").write_text(json.dumps({
        "source": {**source(f"{BASE}/custom-roles.md", custom),
                   "page": "https://learn.microsoft.com/en-us/azure/role-based-access-control/custom-roles"},
        "limits": limits,
    }, indent=1) + "\n", encoding="utf-8")
    (REFS / "operations-source.json").write_text(json.dumps({
        "repository": f"https://github.com/{REPO}",
        "path": f"{BASE}/permissions/",
        "commit": args.ref,
        "licence": "CC BY 4.0",
        "read": today,
        "extracted_by": "extract/build_operations.py",
        "pages": digests,
        "operations_csv_sha256": hashlib.sha256((REFS / "operations.csv").read_bytes()).hexdigest(),
        "changes": "Operation strings, plane and description taken from the tables; nothing else kept. "
                   "Case-insensitive duplicates within a plane merged into one row.",
    }, indent=1) + "\n", encoding="utf-8")
    control = sum(1 for r in rows if r[1] == "control")
    print(f"operations.csv: {control} control plane, {len(rows) - control} data plane, "
          f"{(REFS / 'operations.csv').stat().st_size} bytes; privileged {len(privileged)}; limits {len(limits)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
