#!/usr/bin/env python3
"""Build references/narrower.json: the narrower options the lookup names.

Exchange roles: EXCHANGE_ROLES below, facts only (role names and the Graph permission names each
carries), read by a person from the Supported Application Roles table of the page in
EXCHANGE_PAGE. That page has no public source repository, so its licence is unconfirmed: the
repository links it and never fetches it. To refresh, read the page and edit EXCHANGE_ROLES.

Selected scopes and the /me note: microsoftgraph/microsoft-graph-docs-contrib, CC BY 4.0, pinned
to a commit and fetched.

Constraints and administrative unit resources: constants below, each with the page it comes from.

Needs network access for the graph docs. The skill's scripts never use the network, and this
folder is never packaged.

    python extract/build_narrower.py       # from the skill folder
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path

EXCHANGE_PAGE = "https://learn.microsoft.com/en-us/exchange/permissions-exo/application-rbac"
EXCHANGE_PAGE_UPDATED = "2026-10-27"
EXCHANGE_READ = "2026-12-20"
# Role name: the Microsoft Graph permissions it carries. Rows whose protocol is not MS Graph are
# left out.
EXCHANGE_ROLES = {
    "Application Mail.Read": ["Mail.Read"],
    "Application Mail.ReadBasic": ["Mail.ReadBasic"],
    "Application Mail.ReadWrite": ["Mail.ReadWrite"],
    "Application Mail.Send": ["Mail.Send"],
    "Application MailboxSettings.Read": ["MailboxSettings.Read"],
    "Application MailboxSettings.ReadWrite": ["MailboxSettings.ReadWrite"],
    "Application Calendars.Read": ["Calendars.Read"],
    "Application Calendars.ReadWrite": ["Calendars.ReadWrite"],
    "Application Contacts.Read": ["Contacts.Read"],
    "Application Contacts.ReadWrite": ["Contacts.ReadWrite"],
    "Application MailboxFolder.Read": ["MailboxFolder.Read.All"],
    "Application MailboxFolder.ReadWrite": ["MailboxFolder.ReadWrite.All"],
    "Application MailboxItem.Read": ["MailboxItem.Read.All"],
    "Application MailboxItem.ReadWrite": ["MailboxItem.ReadWrite.All"],
    "Application MailboxItem.Export": ["MailboxItem.Export.All"],
    "Application MailboxItem.ImportExport": ["MailboxItem.ImportExport.All"],
    "Application Mail Full Access": ["Mail.ReadWrite", "Mail.Send"],
    "Application Exchange Full Access": ["Mail.ReadWrite", "Mail.Send", "MailboxSettings.ReadWrite", "Calendars.ReadWrite", "Contacts.ReadWrite"],
    "Application SMTP.SendAsApp": ["SMTP.SendAsApp"],
    "Application MailboxConfigItem.Read": ["MailboxConfigItem.Read"],
    "Application MailboxConfigItem.ReadWrite": ["MailboxConfigItem.ReadWrite"],
    "Application MailTips.ReadBasic.All": ["MailTips.ReadBasic.All"],
    "Application Mail-Advanced.ReadWrite.All": ["Mail-Advanced.ReadWrite.All"]
}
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
    roles = EXCHANGE_ROLES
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
            "exchange_roles_page": EXCHANGE_PAGE,
            "exchange_roles_page_updated": EXCHANGE_PAGE_UPDATED,
            "exchange_roles_read": EXCHANGE_READ,
            "exchange_roles_licence": "unconfirmed: facts only (role and permission names), read by a person",
            "read": dt.date.today().isoformat(),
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
