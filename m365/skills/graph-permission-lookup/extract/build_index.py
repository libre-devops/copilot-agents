#!/usr/bin/env python3
"""Build references/graph-paths.json from Microsoft's published Graph permission data.

Source: microsoftgraph/microsoft-graph-devx-content, permissions/new/permissions.json (MIT licence),
pinned to a commit so a rerun gives the same file. It is the data behind Graph Explorer's
permissions tab and follows the kibali permissions schema: every permission lists its schemes
(DelegatedWork, DelegatedPersonal, Application) and the method and path pairs it allows, with
`least=` marking the least privileged permission for a scheme.

Needs network access. The skill's scripts never do, and this folder is never packaged.

    python extract/build_index.py                 # from the skill folder
    python extract/build_index.py --ref <commit>  # another commit
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

REPO = "microsoftgraph/microsoft-graph-devx-content"
PATH = "permissions/new/permissions.json"
REF = "bcb5be07d6edd0a30357c0bac2cb0fe7134d8a15"
SCHEMES = {"DelegatedWork": "D", "DelegatedPersonal": "P", "Application": "A"}
HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "references" / "graph-paths.json"
LICENCE_OUT = HERE.parent / "references" / "LICENSE-graph-data.txt"


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "docs-extract"})
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 (fixed https URL)
        return response.read()


def codes(schemes: list[str]) -> str:
    return "".join(SCHEMES[s] for s in SCHEMES if s in schemes)


def parse_value(value: str) -> tuple[list[str], str]:
    """`least=DelegatedWork,Application;AlsoRequires=X,Y` into (least schemes, also requires)."""
    least: list[str] = []
    also = ""
    for part in value.split(";"):
        key, _, rest = part.strip().partition("=")
        if key.lower() == "least":
            least = [s.strip() for s in rest.split(",") if s.strip()]
        elif key.lower() == "alsorequires":
            also = rest.strip()
    return least, also


def build(raw: dict) -> dict:
    permissions = {}
    paths: dict[str, dict] = {}
    display: dict[str, str] = {}
    for name, item in sorted(raw["permissions"].items()):
        entry = {"type": item.get("authorizationType", "")}
        for scheme, code in SCHEMES.items():
            data = item.get("schemes", {}).get(scheme)
            if data is not None:
                entry[code] = [data.get("privilegeLevel"), bool(data.get("requiresAdminConsent", False))]
        permissions[name] = entry
        for path_set in item.get("pathSets", []):
            scheme_codes = codes(path_set.get("schemeKeys", []))
            for full_path, value in path_set.get("paths", {}).items():
                path, _, query = full_path.partition("?")
                key = path.lower()
                display.setdefault(key, path)
                least, also = parse_value(value)
                least_codes = codes([s for s in least if s in SCHEMES])
                for method in path_set.get("methods", []):
                    rows = paths.setdefault(key, {}).setdefault(method.upper(), {})
                    row = rows.setdefault(name, [set(), set(), set(), set()])
                    row[0] |= set(scheme_codes)
                    row[1] |= set(least_codes)
                    if also:
                        row[2].add(also)
                    if query:
                        row[3].add(query)

    def ordered(chars: set[str]) -> str:
        return "".join(c for c in "DPA" if c in chars)

    out_paths = {}
    for key in sorted(paths):
        methods = {}
        for method in sorted(paths[key]):
            methods[method] = [
                [name, ordered(row[0]), ordered(row[1]), ";".join(sorted(row[2])), ";".join(sorted(row[3]))]
                for name, row in sorted(paths[key][method].items())
            ]
        out_paths[display[key]] = methods
    return {"permissions": permissions, "paths": out_paths}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ref", default=REF, help="commit of the source repository")
    args = parser.parse_args()

    base = f"https://raw.githubusercontent.com/{REPO}/{args.ref}"
    payload = fetch(f"{base}/{PATH}")
    licence = fetch(f"{base}/LICENSE")
    data = build(json.loads(payload))
    data = {
        "source": {
            "repository": f"https://github.com/{REPO}",
            "path": PATH,
            "commit": args.ref,
            "licence": "MIT (LICENSE-graph-data.txt)",
            "read": dt.date.today().isoformat(),
            "sha256": hashlib.sha256(payload).hexdigest(),
            "extracted_by": "extract/build_index.py",
            "note": (
                "Scheme codes: D DelegatedWork, P DelegatedPersonal, A Application. Each path row is "
                "[permission, schemes it is allowed for, schemes it is marked least for, AlsoRequires "
                "as published, query the path carries]. Permission entries are [privilegeLevel 1 to 5, "
                "requiresAdminConsent]."
            ),
        },
        **data,
    }
    OUT.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8")
    LICENCE_OUT.write_bytes(licence)
    digest = hashlib.sha256(OUT.read_bytes()).hexdigest()
    print(f"wrote {OUT.name}: {len(data['permissions'])} permissions, {len(data['paths'])} paths, "
          f"{OUT.stat().st_size} bytes, sha256 {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
