#!/usr/bin/env python3
"""Build references/narrower.json: the Graph permissions that RBAC for Applications in Exchange
Online can scope to a set of mailboxes.

Source: the "Supported Application Roles" table on the Microsoft Learn page Role Based Access
Control for Applications in Exchange Online. Only role names and the Graph permission names they
carry are kept: facts about the product, not Microsoft's text. Rows whose protocol is not
MS Graph are left out.

Needs network access. The skill's scripts never do, and this folder is never packaged.

    python extract/build_narrower.py       # from the skill folder
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import sys
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

PAGE = "https://learn.microsoft.com/en-us/exchange/permissions-exo/application-rbac"
# The Selected scopes table, from the Graph documentation repository (CC BY 4.0), pinned.
GRAPH_DOCS = "microsoftgraph/microsoft-graph-docs-contrib"
GRAPH_DOCS_REF = "bb9ba2fd2eb76d168b667f522aeda0d3c22fadc1"
SELECTED_PATH = "concepts/permissions-selected-overview.md"
# Entra roles assigned at administrative unit scope apply to the users, groups and devices in the
# unit (https://learn.microsoft.com/en-us/entra/identity/role-based-access-control/manage-roles-portal,
# section "Assign roles with administrative unit scope"), and a role can be assigned to a service
# principal (same page). These are the Graph resources whose objects an administrative unit holds.
AU_RESOURCES = ["User", "Group", "GroupMember", "Device"]
HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "references" / "narrower.json"
# The constraint part of a permission name that limits it to less than the whole tenant, from the
# permissions naming table in https://learn.microsoft.com/en-us/graph/permissions-overview
# (`{resource}.{operation}.{constraint}`: All, AppFolder, OwnedBy, Selected, Shared, Hidden).
NARROW_CONSTRAINTS = ["AppFolder", "OwnedBy", "Selected", "Shared"]


class Tables(HTMLParser):
    """Collects every table row as a list of cell texts, keeping <code> runs as separate items."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[list[str]]] = []
        self.row: list[list[str]] | None = None
        self.cell: list[str] | None = None
        self.code: list[str] | None = None

    def handle_starttag(self, tag: str, attrs) -> None:  # noqa: ANN001
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []
        elif tag == "code" and self.cell is not None:
            self.code = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "code" and self.code is not None and self.cell is not None:
            self.cell.append("".join(self.code).strip())
            self.code = None
        elif tag in ("td", "th") and self.row is not None and self.cell is not None:
            self.row.append(self.cell)
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None

    def handle_data(self, data: str) -> None:
        if self.code is not None:
            self.code.append(data)
        elif self.cell is not None and data.strip():
            self.cell.append("text:" + data.strip())


def selected_scopes() -> tuple[list[str], str]:
    url = f"https://raw.githubusercontent.com/{GRAPH_DOCS}/{GRAPH_DOCS_REF}/{SELECTED_PATH}"
    request = urllib.request.Request(url, headers={"User-Agent": "docs-extract"})
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 (fixed https URL)
        body = response.read()
    text = body.decode("utf-8")
    section = text.split("## Scopes", 1)[1].split("\n## ", 1)[0]
    scopes = re.findall(r"^\|\s*([A-Za-z]+\.[A-Za-z.]+)\s*\|", section, flags=re.MULTILINE)
    return scopes, hashlib.sha256(body).hexdigest()


ME_NOTE_PATH = "api-reference/v1.0/includes/me-apis-sign-in-note.md"
ME_NOTE = (
    "Calling the `/me` endpoint requires a signed-in user and therefore a delegated permission. "
    "Application permissions aren't supported when using the `/me` endpoint."
)


def me_note() -> tuple[str, str] | None:
    url = f"https://raw.githubusercontent.com/{GRAPH_DOCS}/{GRAPH_DOCS_REF}/{ME_NOTE_PATH}"
    request = urllib.request.Request(url, headers={"User-Agent": "docs-extract"})
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 (fixed https URL)
        body = response.read()
    if ME_NOTE not in " ".join(body.decode("utf-8").split()):
        return None
    return ME_NOTE, hashlib.sha256(body).hexdigest()


def main() -> int:
    request = urllib.request.Request(PAGE, headers={"User-Agent": "docs-extract"})
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 (fixed https URL)
        html = response.read()
    text = html.decode("utf-8")
    updated = re.search(r'name="updated_at" content="([^"]+)"', text)
    parser = Tables()
    parser.feed(text)
    roles = {}
    for row in parser.rows:
        if len(row) < 3 or not row[0] or not row[0][0].startswith("Application "):
            continue
        protocol = " ".join(x.removeprefix("text:") for x in row[1])
        if protocol.strip() != "MS Graph":
            continue
        permissions = [x for x in row[2] if not x.startswith("text:")]
        roles[row[0][0]] = permissions
    if not roles:
        print("no application roles found: the page layout changed, nothing written")
        return 1
    scoped = sorted({p for perms in roles.values() for p in perms})
    selected, selected_sha = selected_scopes()
    if not selected:
        print("no Selected scopes found: the page layout changed, nothing written")
        return 1
    note = me_note()
    if not note:
        print("the /me sign-in note changed: review ME_NOTE, nothing written")
        return 1
    data = {
        "source": {
            "page": PAGE,
            "updated_at": updated.group(1) if updated else None,
            "read": dt.date.today().isoformat(),
            "sha256": hashlib.sha256(html).hexdigest(),
            "extracted_by": "extract/build_narrower.py",
            "selected_scopes_source": f"https://github.com/{GRAPH_DOCS}/blob/{GRAPH_DOCS_REF}/{SELECTED_PATH}",
            "selected_scopes_licence": "CC BY 4.0",
            "selected_scopes_sha256": selected_sha,
            "administrative_units_source": "https://learn.microsoft.com/en-us/entra/identity/"
                                           "role-based-access-control/manage-roles-portal",
            "note": "Role names and the Graph permissions they carry, from the Supported Application "
                    "Roles table. Constraint names from the Graph permissions overview naming table. "
                    "Selected scope names from the Selected permissions overview Scopes table.",
        },
        "sharepoint_selected_scopes": selected,
        "administrative_unit_resources": AU_RESOURCES,
        "exchange_application_roles": roles,
        "exchange_scoped_permissions": scoped,
        "narrow_constraints": NARROW_CONSTRAINTS,
        "me_endpoint": {
            "sentence": note[0],
            "source": f"https://github.com/{GRAPH_DOCS}/blob/{GRAPH_DOCS_REF}/{ME_NOTE_PATH}",
            "licence": "CC BY 4.0",
            "sha256": note[1],
        },
    }
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT.name}: {len(roles)} roles, {len(scoped)} permissions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
