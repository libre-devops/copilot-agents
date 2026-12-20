"""Build the table schemas kql-column-check reads, from Microsoft Learn.

Reads, as Markdown (Learn answers with a page's Markdown when asked for it):

- the Defender XDR advanced hunting schema reference: the index, then each table's page;
- the Azure Monitor Logs table reference for the tables a Sentinel workspace holds, including the
  workspace copies of the Defender tables, which carry extra columns (TimeGenerated, TenantId);
- the advanced hunting naming changes page, for renamed and removed tables, columns and values.

Keeps column names and types only, which are facts about the product; no description text is
copied. Writes references/tables-defender.json, references/tables-sentinel.json and
references/renames.json. Network is needed here and only here; the skill's scripts never fetch.

    python extract/build_tables.py            # from the skill folder
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
REFS = HERE.parent / "references"
LEARN = "https://learn.microsoft.com/en-us"
AH_INDEX = f"{LEARN}/defender-xdr/advanced-hunting-schema-tables"
AH_CHANGES = f"{LEARN}/defender-xdr/advanced-hunting-schema-changes"
AZMON = f"{LEARN}/azure/azure-monitor/reference/tables"
USER_AGENT = "libre-devops-schema-extract/1.0"

# The Sentinel workspace tables worth checking hunts and rules against: Sentinel's own tables,
# the Entra and Microsoft 365 connectors, Windows, Syslog and CEF, and threat intelligence. The
# Defender tables are added from the advanced hunting index. A name with no Azure Monitor page is
# reported and left out, never guessed.
SENTINEL_TABLES = [
    "SecurityIncident", "SecurityAlert", "SentinelHealth", "SentinelAudit", "Anomalies",
    "BehaviorAnalytics", "UserPeerAnalytics", "IdentityInfo", "Watchlist", "ThreatIntelIndicators",
    "ThreatIntelObjects", "ThreatIntelligenceIndicator",
    "SigninLogs", "AADNonInteractiveUserSignInLogs", "AADServicePrincipalSignInLogs",
    "AADManagedIdentitySignInLogs", "AuditLogs", "AADRiskyUsers", "AADUserRiskEvents",
    "AADRiskyServicePrincipals", "AADServicePrincipalRiskEvents", "MicrosoftGraphActivityLogs",
    "OfficeActivity", "AzureActivity", "SecurityEvent", "WindowsEvent", "Event", "Syslog",
    "CommonSecurityLog", "DnsEvents", "Heartbeat", "LAQueryLogs", "Usage", "W3CIISLog",
    "IntuneAuditLogs", "IntuneDevices", "IntuneOperationalLogs", "ASimAuthenticationEventLogs",
    "ASimNetworkSessionLogs", "ASimProcessEventLogs", "ASimDnsActivityLogs", "ASimWebSessionLogs",
    "ASimFileEventLogs", "ASimAuditEventLogs", "ASimRegistryEventLogs", "ASimUserManagementActivityLogs",
]

# Renames and removals, each with a phrase the extract confirms on the naming changes page
# before it writes the entry. An entry whose phrase is not on the page fails the build.
RENAMES = [
    {"kind": "table", "old": "AADSignInEventsBeta", "new": ["EntraIdSignInEvents"],
     "quote": "On December 9, 2025, `AADSignInEventsBeta`and `AADSpnSignInEventsBeta` will be removed from the schema."},
    {"kind": "table", "old": "AADSpnSignInEventsBeta", "new": ["EntraIdSpnSignInEvents"],
     "quote": "are being replaced by [`EntraIdSignInEvents`](advanced-hunting-entraidsigninevents-table) and [`EntraIdSpnSignInEvents`](advanced-hunting-entraidspnsigninevents-table), respectively."},
    {"kind": "table", "old": "AIAgentsInfo", "new": ["AgentsInfo"],
     "quote": "The `AIAgentsInfo` table remains accessible until July 1, 2026, to allow time for migration."},
    {"kind": "table", "old": "AppFileEvents", "new": ["CloudAppEvents"],
     "quote": "The `AppFileEvents` table has been deprecated."},
    {"kind": "table", "old": "DeviceTvmSoftwareInventoryVulnerabilities",
     "new": ["DeviceTvmSoftwareInventory", "DeviceTvmSoftwareVulnerabilities"],
     "quote": "The `DeviceTvmSoftwareInventoryVulnerabilities` table has been deprecated."},
    {"kind": "column", "table": "AADSignInEventsBeta", "old": "AadDeviceId", "new": ["EntraIdDeviceId"],
     "quote": "the `AadDeviceId` column is being replaced with a new column, called `EntraIdDeviceId`"},
    {"kind": "column", "table": "IdentityInfo", "old": "SourceProvider", "new": ["IdentityEnvironment"],
     "quote": "the `SourceProvider` column was replaced by the `IdentityEnvironment` column"},
    {"kind": "column", "table": "DeviceInfo", "old": "DeviceObjectId", "new": ["AadDeviceId"],
     "quote": "the `DeviceObjectId` column was replaced by the `AadDeviceId` column"},
    {"kind": "column", "table": "EmailEvents", "old": "MalwareFilterVerdict", "new": ["ThreatTypes"],
     "quote": "the `MalwareFilterVerdict` and `PhishFilterVerdict` columns have been replaced by the `ThreatTypes` column"},
    {"kind": "column", "table": "EmailEvents", "old": "PhishFilterVerdict", "new": ["ThreatTypes"],
     "quote": "the `MalwareFilterVerdict` and `PhishFilterVerdict` columns have been replaced by the `ThreatTypes` column"},
    {"kind": "column", "table": "EmailAttachmentInfo", "old": "MalwareFilterVerdict", "new": ["ThreatTypes"],
     "quote": "the `MalwareFilterVerdict` and `PhishFilterVerdict` columns have been replaced by the `ThreatTypes` column"},
    {"kind": "column", "table": "EmailAttachmentInfo", "old": "PhishFilterVerdict", "new": ["ThreatTypes"],
     "quote": "the `MalwareFilterVerdict` and `PhishFilterVerdict` columns have been replaced by the `ThreatTypes` column"},
    {"kind": "column", "table": "EmailEvents", "old": "MalwareDetectionMethod", "new": ["DetectionMethods"],
     "quote": "The `MalwareDetectionMethod` and `PhishDetectionMethod` columns were also replaced by the `DetectionMethods` column."},
    {"kind": "column", "table": "EmailEvents", "old": "PhishDetectionMethod", "new": ["DetectionMethods"],
     "quote": "The `MalwareDetectionMethod` and `PhishDetectionMethod` columns were also replaced by the `DetectionMethods` column."},
    {"kind": "column", "table": "EmailAttachmentInfo", "old": "MalwareDetectionMethod", "new": ["DetectionMethods"],
     "quote": "The `MalwareDetectionMethod` and `PhishDetectionMethod` columns were also replaced by the `DetectionMethods` column."},
    {"kind": "column", "table": "EmailAttachmentInfo", "old": "PhishDetectionMethod", "new": ["DetectionMethods"],
     "quote": "The `MalwareDetectionMethod` and `PhishDetectionMethod` columns were also replaced by the `DetectionMethods` column."},
    {"kind": "column", "table": "EmailEvents", "old": "FinalEmailAction", "new": ["EmailAction"],
     "quote": "| [EmailEvents](advanced-hunting-emailevents-table) | `FinalEmailAction` | `EmailAction` |"},
    {"kind": "column", "table": "EmailEvents", "old": "FinalEmailActionPolicy", "new": ["EmailActionPolicy"],
     "quote": "| [EmailEvents](advanced-hunting-emailevents-table) | `FinalEmailActionPolicy` | `EmailActionPolicy` |"},
    {"kind": "column", "table": "EmailEvents", "old": "FinalEmailActionPolicyGuid", "new": ["EmailActionPolicyGuid"],
     "quote": "| [EmailEvents](advanced-hunting-emailevents-table) | `FinalEmailActionPolicyGuid` | `EmailActionPolicyGuid` |"},
    {"kind": "value", "table": "DeviceEvents", "column": "ActionType", "old": "UsbDriveMount", "new": ["UsbDriveMounted"],
     "quote": "| `DeviceEvents` | `UsbDriveMount` | `UsbDriveMounted` |"},
    {"kind": "value", "table": "DeviceEvents", "column": "ActionType", "old": "UsbDriveUnmount", "new": ["UsbDriveUnmounted"],
     "quote": "| `DeviceEvents` | `UsbDriveUnmount` | `UsbDriveUnmounted` |"},
    {"kind": "value", "table": "DeviceEvents", "column": "ActionType", "old": "WriteProcessMemoryApiCall", "new": ["WriteToLsassProcessMemory"],
     "quote": "| `DeviceEvents` | `WriteProcessMemoryApiCall` | `WriteToLsassProcessMemory` |"},
]

ROW = re.compile(r"^\|\s*(?:\*\*)?`?([A-Za-z_][A-Za-z0-9_]*)`?(?:\*\*)?(?:\\?\*)*\s*\|\s*`?([A-Za-z]+)`?\s*\|")
INDEX_ROW = re.compile(r"^\|\s*\*\*\[([A-Za-z0-9_]+)\]\(([a-z0-9-]+)\)\*\*")


def fetch(url: str) -> str | None:
    request = urllib.request.Request(url, headers={"Accept": "text/markdown", "User-Agent": USER_AGENT})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            time.sleep(2 + attempt * 3)
        except urllib.error.URLError:
            time.sleep(2 + attempt * 3)
    raise SystemExit(f"cannot read {url}")


def columns(markdown: str, header: str) -> dict[str, str]:
    """Column name and type from the first table whose header row starts with `header`."""
    out: dict[str, str] = {}
    inside = False
    for line in markdown.splitlines():
        if line.startswith(header):
            inside = True
            continue
        if inside:
            if not line.startswith("|"):
                if out:
                    break
                continue
            if set(line.replace("|", "").strip()) <= set("- :"):
                continue
            match = ROW.match(line)
            if match:
                out.setdefault(match.group(1), match.group(2).lower())
    return out


def main() -> int:
    today = date.today().isoformat()
    index = fetch(AH_INDEX)
    pages = [(m.group(1), m.group(2)) for m in map(INDEX_ROW.match, index.splitlines()) if m]
    if len(pages) < 40:
        raise SystemExit(f"the advanced hunting index lists only {len(pages)} tables: check the parser")
    defender: dict[str, dict] = {}
    for name, slug in pages:
        url = f"{LEARN}/defender-xdr/{slug}"
        page = fetch(url)
        cols = columns(page or "", "| Column name |")
        if not cols:
            print(f"  defender: no column table on {url}, left out", file=sys.stderr)
            continue
        defender[name] = {"page": url, "columns": cols}
        time.sleep(0.3)
    print(f"defender: {len(defender)} of {len(pages)} tables")

    sentinel: dict[str, dict] = {}
    missing: list[str] = []
    for name in dict.fromkeys(SENTINEL_TABLES + sorted(defender)):
        url = f"{AZMON}/{name.lower()}"
        page = fetch(url)
        cols = columns(page or "", "| Column |")
        if not cols:
            missing.append(name)
            continue
        sentinel[name] = {"page": url, "columns": cols}
        time.sleep(0.3)
    print(f"sentinel: {len(sentinel)} tables; no Azure Monitor page for {', '.join(missing) or 'none'}")

    changes = fetch(AH_CHANGES)
    flat = " ".join(changes.split())
    renames = []
    for entry in RENAMES:
        if " ".join(entry["quote"].split()) not in flat:
            raise SystemExit(f"the naming changes page no longer says: {entry['quote']}")
        renames.append({**entry, "source": AH_CHANGES})

    note = ("Column names and types only, read from each table's Microsoft Learn page. "
            "No description text is copied.")
    (REFS / "tables-defender.json").write_text(json.dumps({
        "target": "defender", "source": AH_INDEX, "read": today, "extracted_by":
        "extract/build_tables.py", "note": note, "tables": defender}, indent=1, sort_keys=False)
        + "\n", encoding="utf-8")
    (REFS / "tables-sentinel.json").write_text(json.dumps({
        "target": "sentinel", "source": AZMON, "read": today, "extracted_by":
        "extract/build_tables.py", "note": note, "not_found": missing, "tables": sentinel},
        indent=1) + "\n", encoding="utf-8")
    (REFS / "renames.json").write_text(json.dumps({
        "source": AH_CHANGES, "read": today, "extracted_by": "extract/build_tables.py",
        "note": "Each entry was confirmed against the quoted text on the page when read.",
        "renames": renames}, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
