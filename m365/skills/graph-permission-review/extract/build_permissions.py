#!/usr/bin/env python3
"""Build the review skill's references from Microsoft's published sources.

| Output | Read from |
|---|---|
| `references/permissions.json` | microsoft-graph-devx-content `permissions/new/permissions.json` (MIT): schemes, admin consent, privilege level, admin description; the Graph permissions reference page (CC BY 4.0): the identifier of each permission, checked against the devx-content `provisioningInfo.json` |
| `references/risk.json` | the Agent ID overview page (CC BY 4.0): the permissions Microsoft blocks for agent identities as high risk; the permissions overview page: the "Permissions to use with caution" names |
| `references/consent.json` | the Entra grant admin consent page: the roles that can grant consent, kept only when the quoted sentence is on the page |
| `references/limits.json` | the Graph limits include: permissions an app can request, per sign-in audience |

Every source is pinned to a commit. Needs network access; the skill's scripts never do, and this
folder is never packaged.

    python extract/build_permissions.py      # from the skill folder
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path

DEVX = ("microsoftgraph/microsoft-graph-devx-content", "bcb5be07d6edd0a30357c0bac2cb0fe7134d8a15")
DOCS = ("microsoftgraph/microsoft-graph-docs-contrib", "bb9ba2fd2eb76d168b667f522aeda0d3c22fadc1")
ENTRA = ("MicrosoftDocs/entra-docs", "b38714994adddaa78114e6550c2adaa5c6c340df")
SCHEMES = {"DelegatedWork": "D", "DelegatedPersonal": "P", "Application": "A"}
# Microsoft Graph's appId, as the permissions reference and overview pages query it.
GRAPH_APP_ID = "00000003-0000-0000-c000-000000000000"
HERE = Path(__file__).resolve().parent
REFS = HERE.parent / "references"

# Sentences that must appear on the consent pages for the role rules to be written. Each rule
# names the roles exactly as the sentence does.
CONSENT_RULES = [
    {
        "applies_to": "any permission, for any API",
        "roles": ["Privileged Role Administrator"],
        "sentence": "Privileged Role Administrator, for granting consent for apps requesting any "
                    "permission, for any API.",
    },
    {
        "applies_to": "any permission for any API except Microsoft Graph application permissions",
        "roles": ["Cloud Application Administrator", "AI Administrator", "Application Administrator"],
        "sentence": "Cloud Application Administrator, AI Administrator, or Application Administrator, for "
                    "granting consent for apps requesting any permission for any API, *except* Microsoft "
                    "Graph app roles (application permissions).",
    },
    {
        "applies_to": "the permissions a custom directory role allows",
        "roles": ["a custom directory role with the permission to grant permissions to applications"],
        "sentence": "A custom directory role that includes the [permission to grant permissions to "
                    "applications]",
    },
]
CAUTION_HEADING = "### Permissions to use with caution"
# Application permissions that reach "all mailboxes or all sites" or allow "full user impersonation",
# the examples of highly privileged operations on the grant admin consent page. Matched against
# each permission's own admin description.
TENANT_WIDE_PHRASES = ["in all mailboxes", "all site collections", "as any user"]
# Role management is the first example the grant admin consent page gives of a highly privileged
# operation (ROLE_MANAGEMENT_SENTENCE). These phrases find, in Microsoft's own admin descriptions,
# the write permissions that change access: directory and Intune RBAC, PIM schedules and
# elevation, app role assignments and permission grants, and the authorization policy. Each phrase
# must match at least one write permission, or the build stops.
ACCESS_CONTROL_PHRASES = [
    "role-based access control",
    "role assignments",
    "permission grants",
    "elevation",
    "assignment schedules",
    "eligibility schedules",
    "authorization policy",
]
ROLE_MANAGEMENT_SENTENCE = (
    "Examples of such operations might be role management, full access to all mailboxes or all sites, "
    "and full user impersonation."
)


def fetch(repo: tuple[str, str], path: str) -> bytes:
    url = f"https://raw.githubusercontent.com/{repo[0]}/{repo[1]}/{path}"
    request = urllib.request.Request(url, headers={"User-Agent": "docs-extract"})
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 (fixed https URL)
        return response.read()


def record(repo: tuple[str, str], path: str, body: bytes, licence: str) -> dict:
    return {
        "url": f"https://github.com/{repo[0]}/blob/{repo[1]}/{path}",
        "licence": licence,
        "sha256": hashlib.sha256(body).hexdigest(),
    }


def reference_ids(text: str) -> dict[str, dict[str, str]]:
    """Name to {"A": id, "D": id} from the "### Name" sections of the permissions reference."""
    ids: dict[str, dict[str, str]] = {}
    body = text.split("## Resource-specific consent (RSC) permissions", 1)[0]
    for block in re.split(r"^### ", body, flags=re.MULTILINE)[1:]:
        name = block.splitlines()[0].strip()
        header = re.search(r"^\| Category \| (.+?) \|\s*$", block, flags=re.MULTILINE)
        row = re.search(r"^\| Identifier \| (.+?) \|\s*$", block, flags=re.MULTILINE)
        if not header or not row:
            continue
        columns = [c.strip() for c in header.group(1).split("|")]
        values = [c.strip() for c in row.group(1).split("|")]
        entry = {}
        for column, value in zip(columns, values, strict=False):
            if re.fullmatch(r"[0-9a-f-]{36}", value):
                entry["A" if column == "Application" else "D"] = value
        if entry:
            ids[name] = entry
    return ids


def blocked_for_agents(text: str) -> dict[str, dict[str, bool]]:
    section = text.split("## Microsoft Graph permissions blocked for agents", 1)[1].split("\n## ", 1)[0]
    blocked = {}
    for line in section.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 3 or cells[0].startswith(("Permission", "-")):
            continue
        name = re.sub(r"^\[([^\]]+)\].*$", r"\1", cells[0])
        blocked[name] = {"delegated": "\u274c" in cells[1], "application": "\u274c" in cells[2]}
    return blocked


def caution_names(text: str) -> list[str]:
    section = text.split(CAUTION_HEADING, 1)[1].split("\n## ", 1)[0].split("\n### ", 1)[0]
    return sorted(set(re.findall(r"\*([A-Z][A-Za-z]+\.[A-Za-z.]+)\*", section)))


def limits(text: str) -> list[dict]:
    rows = []
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 5 and cells[0] and not cells[0].startswith(("signInAudience", "-")):
            rows.append({
                "sign_in_audience": cells[0],
                "max_permissions": int(cells[2]),
                "max_graph_permissions": int(cells[3]),
                "max_in_one_consent": cells[4],
            })
    return rows


def main() -> int:
    today = dt.date.today().isoformat()
    devx_permissions = fetch(DEVX, "permissions/new/permissions.json")
    devx_provisioning = fetch(DEVX, "permissions/new/provisioningInfo.json")
    reference = fetch(DOCS, "concepts/permissions-reference.md")
    overview = fetch(DOCS, "concepts/permissions-overview.md")
    agents = fetch(DOCS, "api-reference/beta/resources/agentid-platform-overview.md")
    limits_page = fetch(DOCS, "concepts/includes/msgraph-permissions-limits.md")
    consent_page = fetch(ENTRA, "docs/identity/enterprise-apps/grant-admin-consent.md")

    raw = json.loads(devx_permissions)["permissions"]
    provisioning = json.loads(devx_provisioning)["permissionDeployments"]
    ids = reference_ids(reference.decode("utf-8"))

    permissions = {}
    mismatches = []
    for name, item in sorted(raw.items()):
        entry: dict = {"type": item.get("authorizationType", "")}
        for scheme, code in SCHEMES.items():
            data = item.get("schemes", {}).get(scheme)
            if data is not None:
                entry[code] = [
                    data.get("privilegeLevel"),
                    bool(data.get("requiresAdminConsent", False)),
                    " ".join(str(data.get("adminDescription") or data.get("userDescription") or "").split()),
                ]
        if name in ids:
            entry["ids"] = ids[name]
            for deployment in provisioning.get(name, []):
                # provisioningInfo also lists the same name on other resource apps; compare Graph only.
                if deployment.get("resourceAppId") not in ("", GRAPH_APP_ID):
                    continue
                code = SCHEMES.get(deployment.get("scheme", ""))
                published = ids[name].get("A" if code == "A" else "D")
                if deployment.get("id") and published and deployment["id"] != published:
                    mismatches.append(f"{name} {deployment.get('scheme')}")
        permissions[name] = entry

    sources = {
        "permissions": record(DEVX, "permissions/new/permissions.json", devx_permissions, "MIT"),
        "provisioning": record(DEVX, "permissions/new/provisioningInfo.json", devx_provisioning, "MIT"),
        "identifiers": record(DOCS, "concepts/permissions-reference.md", reference, "CC BY 4.0"),
    }
    (REFS / "permissions.json").write_text(json.dumps({
        "source": {
            **sources,
            "read": today,
            "extracted_by": "extract/build_permissions.py",
            "id_mismatches_with_provisioning": mismatches,
            "note": "Scheme codes: D DelegatedWork, P DelegatedPersonal, A Application. Each scheme is "
                    "[privilegeLevel 1 to 5, requiresAdminConsent, admin description]. ids: A application "
                    "(app role) id, D delegated (scope) id, from the permissions reference page.",
        },
        "permissions": permissions,
    }, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8")

    consent_words = " ".join(consent_page.decode("utf-8").split())
    if ROLE_MANAGEMENT_SENTENCE not in consent_words:
        print("the role management sentence is no longer on the consent page: review it, nothing written")
        return 1
    write_descriptions = [
        (entry[code][2] or "").lower()
        for name, entry in permissions.items()
        if len(name.split(".")) > 1 and "Write" in name.split(".")[1]
        for code in ("A", "D", "P")
        if entry.get(code)
    ]
    for phrase in ACCESS_CONTROL_PHRASES:
        if not any(phrase in description for description in write_descriptions):
            print(f"access control phrase {phrase!r} matches no write permission: review it, nothing written")
            return 1
    blocked = blocked_for_agents(agents.decode("utf-8"))
    caution = caution_names(overview.decode("utf-8"))
    if not blocked or not caution:
        print("risk lists not found: a page layout changed, nothing written")
        return 1
    (REFS / "risk.json").write_text(json.dumps({
        "source": {
            "blocked_for_agents": record(DOCS, "api-reference/beta/resources/agentid-platform-overview.md",
                                         agents, "CC BY 4.0"),
            "use_with_caution": record(DOCS, "concepts/permissions-overview.md", overview, "CC BY 4.0"),
            "tenant_wide": record(ENTRA, "docs/identity/enterprise-apps/grant-admin-consent.md",
                                  consent_page, "CC BY 4.0"),
            "read": today,
            "extracted_by": "extract/build_permissions.py",
        },
        "blocked_for_agents": blocked,
        "use_with_caution": caution,
        "tenant_wide_phrases": TENANT_WIDE_PHRASES,
        "access_control_phrases": ACCESS_CONTROL_PHRASES,
        "access_control_basis": "Role management is the grant admin consent page's first example of a highly "
                                "privileged operation; the phrases find write permissions whose admin "
                                "description says they change access.",
        "high_privilege_level": 4,
    }, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    consent_text = " ".join(consent_page.decode("utf-8").split())
    rules = [rule for rule in CONSENT_RULES if " ".join(rule["sentence"].split()) in consent_text]
    if len(rules) != len(CONSENT_RULES):
        print("a consent sentence is no longer on the page: review CONSENT_RULES, nothing written")
        return 1
    (REFS / "consent.json").write_text(json.dumps({
        "source": {
            **record(ENTRA, "docs/identity/enterprise-apps/grant-admin-consent.md", consent_page, "CC BY 4.0"),
            "page": "https://learn.microsoft.com/en-us/entra/identity/enterprise-apps/grant-admin-consent",
            "read": today,
            "extracted_by": "extract/build_permissions.py",
        },
        "rules": rules,
    }, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    limit_rows = limits(limits_page.decode("utf-8"))
    (REFS / "limits.json").write_text(json.dumps({
        "source": {
            **record(DOCS, "concepts/includes/msgraph-permissions-limits.md", limits_page, "CC BY 4.0"),
            "page": "https://learn.microsoft.com/en-us/graph/permissions-overview#limits-on-requested-permissions-per-app",
            "read": today,
            "extracted_by": "extract/build_permissions.py",
        },
        "limits": limit_rows,
    }, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"permissions.json: {len(permissions)} permissions, {sum('ids' in p for p in permissions.values())} "
          f"with ids, {len(mismatches)} id mismatches with provisioningInfo")
    print(f"risk.json: {len(blocked)} blocked for agents, caution {caution}")
    print(f"consent.json: {len(rules)} rules; limits.json: {len(limit_rows)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
