#!/usr/bin/env python3
"""Build references/ids.json: the identifier of every Microsoft Graph permission, per scheme.

Read from the Graph permissions reference page (microsoft-graph-docs-contrib, CC BY 4.0), the
Identifier row of each permission's table, and checked against Graph Explorer's provisioning
data (microsoft-graph-devx-content, MIT). Where the two disagree the name is listed in
`mismatches`, and the render script says to confirm the id in the tenant. Resource-specific
consent permissions are left out: they are declared in a Teams app manifest, not in
requiredResourceAccess.

Needs network access; the skill's scripts never do, and this folder is never packaged.

    python extract/build_ids.py      # from the skill folder
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path

DOCS = ("microsoftgraph/microsoft-graph-docs-contrib", "bb9ba2fd2eb76d168b667f522aeda0d3c22fadc1")
DEVX = ("microsoftgraph/microsoft-graph-devx-content", "bcb5be07d6edd0a30357c0bac2cb0fe7134d8a15")
GRAPH_APP_ID = "00000003-0000-0000-c000-000000000000"
OUT = Path(__file__).resolve().parent.parent / "references" / "ids.json"


def fetch(repo: tuple[str, str], path: str) -> bytes:
    url = f"https://raw.githubusercontent.com/{repo[0]}/{repo[1]}/{path}"
    request = urllib.request.Request(url, headers={"User-Agent": "docs-extract"})
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 (fixed https URL)
        return response.read()


def main() -> int:
    reference = fetch(DOCS, "concepts/permissions-reference.md")
    provisioning_raw = fetch(DEVX, "permissions/new/provisioningInfo.json")
    text = reference.decode("utf-8").split("## Resource-specific consent (RSC) permissions", 1)[0]
    ids: dict[str, dict[str, str]] = {}
    for block in re.split(r"^### ", text, flags=re.MULTILINE)[1:]:
        name = block.splitlines()[0].strip()
        header = re.search(r"^\| Category \| (.+?) \|\s*$", block, flags=re.MULTILINE)
        row = re.search(r"^\| Identifier \| (.+?) \|\s*$", block, flags=re.MULTILINE)
        if not header or not row:
            continue
        entry = {}
        for column, value in zip(header.group(1).split("|"), row.group(1).split("|"), strict=False):
            value = value.strip()
            if re.fullmatch(r"[0-9a-f-]{36}", value):
                entry["Role" if column.strip() == "Application" else "Scope"] = value
        if entry:
            ids[name] = entry
    provisioning = json.loads(provisioning_raw)["permissionDeployments"]
    mismatches = []
    for name, entry in ids.items():
        for deployment in provisioning.get(name, []):
            if deployment.get("resourceAppId") not in ("", GRAPH_APP_ID) or not deployment.get("id"):
                continue
            kind = "Role" if deployment.get("scheme") == "Application" else "Scope"
            if entry.get(kind) and entry[kind] != deployment["id"]:
                mismatches.append(name)
    data = {
        "source": {
            "url": f"https://github.com/{DOCS[0]}/blob/{DOCS[1]}/concepts/permissions-reference.md",
            "licence": "CC BY 4.0",
            "sha256": hashlib.sha256(reference).hexdigest(),
            "checked_against": f"https://github.com/{DEVX[0]}/blob/{DEVX[1]}/permissions/new/provisioningInfo.json",
            "checked_against_sha256": hashlib.sha256(provisioning_raw).hexdigest(),
            "read": dt.date.today().isoformat(),
            "extracted_by": "extract/build_ids.py",
            "note": "Role is the application permission (app role) id, Scope the delegated permission id.",
        },
        "resource_app_id": GRAPH_APP_ID,
        "mismatches": sorted(set(mismatches)),
        "ids": ids,
    }
    OUT.write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"wrote {OUT.name}: {len(ids)} permissions, {len(set(mismatches))} disagree with provisioningInfo")
    return 0


if __name__ == "__main__":
    sys.exit(main())
