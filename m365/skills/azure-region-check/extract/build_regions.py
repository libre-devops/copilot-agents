#!/usr/bin/env python3
"""Build references/regions.json, the region facts azure-region-check answers from.

Reads the Azure Verified Modules regions utility (Azure/terraform-azurerm-avm-utl-regions, MIT):

- modules/cached-data/locations.tf.json: the Azure Resource Manager locations list as the module
  caches it (display name, geography, physical location, paired region, category, zone mappings);
- locals.geo.codes.tf.json: the short geo code per region.

Keeps physical regions only, counts logical zones, and drops resource ids (they carry the id of the
subscription the list was read with). Records the URL, licence, the commit the data came from and
the sha256 of what was read.

Usage (network needed, from the skill folder):
    python extract/build_regions.py [--read-date YYYY-MM-DD]
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

REPO = "Azure/terraform-azurerm-avm-utl-regions"
RAW = f"https://raw.githubusercontent.com/{REPO}/main"
SOURCES = {
    "locations": f"{RAW}/modules/cached-data/locations.tf.json",
    "geo_codes": f"{RAW}/locals.geo.codes.tf.json",
}
COMMITS = f"https://api.github.com/repos/{REPO}/commits?path=modules/cached-data/locations.tf.json&per_page=1"
OUT = Path(__file__).resolve().parent.parent / "references" / "regions.json"


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "regions-extractor"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--read-date", default=dt.date.today().isoformat())
    args = parser.parse_args()
    raw = {key: fetch(url) for key, url in SOURCES.items()}
    commit = json.loads(fetch(COMMITS))[0]
    locations = json.loads(raw["locations"])["locals"]["locations_cached"]["value"]
    codes = json.loads(raw["geo_codes"])["locals"]["geo_codes_by_name"]
    regions = []
    for loc in locations:
        meta = loc.get("metadata", {})
        if meta.get("regionType") != "Physical":
            continue
        pairs = [p["name"] for p in meta.get("pairedRegion", []) or []]
        regions.append(
            {
                "name": loc["name"],
                "display_name": loc["displayName"],
                "geography": meta.get("geography"),
                "geography_group": meta.get("geographyGroup"),
                "physical_location": meta.get("physicalLocation"),
                "category": meta.get("regionCategory"),
                "zones": len(loc.get("availabilityZoneMappings") or []),
                "paired_region": pairs[0] if pairs else None,
                "latitude": float(meta["latitude"]) if meta.get("latitude") else None,
                "longitude": float(meta["longitude"]) if meta.get("longitude") else None,
                "geo_code": codes.get(loc["name"]),
            }
        )
    if len(regions) < 50:
        raise SystemExit(f"only {len(regions)} physical regions read: the data has changed")
    data = {
        "name": "Azure regions",
        "read": args.read_date,
        "extracted_by": "extract/build_regions.py",
        "sources": {
            key: {"url": url, "licence": f"MIT ({REPO})", "sha256": hashlib.sha256(raw[key]).hexdigest()}
            for key, url in SOURCES.items()
        },
        "data_commit": {
            "sha": commit["sha"],
            "date": commit["commit"]["committer"]["date"],
            "message": commit["commit"]["message"].splitlines()[0],
        },
        "regions": sorted(regions, key=lambda r: r["name"]),
    }
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT}: {len(regions)} regions, {sum(1 for r in regions if r['zones'])} with zones")
    return 0


if __name__ == "__main__":
    sys.exit(main())
