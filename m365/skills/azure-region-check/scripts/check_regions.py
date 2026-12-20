"""Answer Azure region questions from data, and check a region choice against stated needs.

Usage:
    python check_regions.py REGION [REGION ...] [--zones] [--geography NAME]
    python check_regions.py --pair PRIMARY SECONDARY [--zones] [--geography NAME]
    python check_regions.py --list [--geography NAME] [--group NAME] [--zones]

REGION is a programmatic name (uksouth) or a display name ("UK South"). --zones requires
availability zones, --geography requires every region to be in one geography (data residency),
--pair checks a disaster recovery pair. --list prints the regions that match the filters.

Facts come from references/regions.json: the Azure Resource Manager locations list as the Azure
Verified Modules regions utility caches it. Prints FAIL, CHECK and INFO lines, then "Passes:" with
the checks that found nothing. Exit code 0 with no FAIL, 1 with any FAIL, 2 with no usable input.
"""

from __future__ import annotations

import argparse
import difflib
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inputs import emit  # noqa: E402

REFS = Path(__file__).resolve().parent.parent / "references"
DATA = json.loads((REFS / "regions.json").read_text(encoding="utf-8"))
REGIONS = {r["name"]: r for r in DATA["regions"]}
BY_DISPLAY = {r["display_name"].lower(): r for r in DATA["regions"]}
GROUPS = ["regions known", "zones", "pairing", "residency"]


class Report:
    """Findings in a fixed order (FAIL, CHECK, INFO), then the groups that found nothing."""

    def __init__(self) -> None:
        self.lines: dict[str, list[str]] = {"FAIL": [], "CHECK": [], "INFO": []}
        self.dirty: set[str] = set()
        self.used: set[str] = set()

    def add(self, level: str, group: str | None, where: str, message: str) -> None:
        line = f"{level} {where}: {message}"
        if line not in self.lines[level]:
            self.lines[level].append(line)
        if group and level != "INFO":
            self.dirty.add(group)

    def emit(self) -> int:
        for level in ("FAIL", "CHECK", "INFO"):
            for line in self.lines[level]:
                emit(line)
        clean = [g for g in GROUPS if g in self.used and g not in self.dirty]
        emit("Passes: " + (", ".join(clean) if clean else "none"))
        return 1 if self.lines["FAIL"] else 0


def find(text: str) -> dict | None:
    key = text.strip().lower()
    return REGIONS.get(key.replace(" ", "")) or BY_DISPLAY.get(key)


def suggest(text: str) -> str:
    names = list(REGIONS) + [r["display_name"] for r in DATA["regions"]]
    close = difflib.get_close_matches(text, names, n=2, cutoff=0.6)
    return f": did you mean {' or '.join(close)}?" if close else ""


def distance_km(a: dict, b: dict) -> int | None:
    if None in (a["latitude"], a["longitude"], b["latitude"], b["longitude"]):
        return None
    lat1, lon1, lat2, lon2 = map(math.radians, (a["latitude"], a["longitude"], b["latitude"], b["longitude"]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return round(2 * 6371 * math.asin(math.sqrt(h)))


def facts(r: dict) -> str:
    zones = f"{r['zones']} availability zones" if r["zones"] else "no availability zones"
    pair = r["paired_region"] or "none"
    code = f", geo code {r['geo_code']}" if r["geo_code"] else ""
    return (
        f"{r['display_name']} ({r['name']}), {r['physical_location']}, geography {r['geography']} "
        f"(group {r['geography_group']}), {zones}, paired region {pair}, category {r['category']}{code}"
    )


MAX_NAME = 100


def resolve(names: list[str], report: Report) -> list[dict]:
    report.used.add("regions known")
    found = []
    for name in names:
        if len(name) > MAX_NAME:
            report.add(
                "FAIL", "regions known", name[:40] + "...", f"longer than {MAX_NAME} characters: not a region"
            )
            continue
        r = find(name)
        if r:
            found.append(r)
            report.add("INFO", None, r["name"], facts(r))
        else:
            report.add(
                "FAIL",
                "regions known",
                name,
                "not in the regions list"
                + suggest(name)
                + "; a new or restricted region may be missing, so confirm with az account list-locations",
            )
    return found


def check_zones(regions: list[dict], report: Report) -> None:
    report.used.add("zones")
    for r in regions:
        if not r["zones"]:
            report.add(
                "FAIL", "zones", r["name"], "no availability zones: zone redundancy is not possible here"
            )


def check_residency(regions: list[dict], geography: str, report: Report) -> None:
    report.used.add("residency")
    known = {r["geography"].lower() for r in DATA["regions"] if r["geography"]}
    if geography.lower() not in known:
        close = difflib.get_close_matches(geography, sorted({r["geography"] for r in DATA["regions"]}), n=2)
        hint = f": did you mean {' or '.join(close)}?" if close else ""
        report.add("FAIL", "residency", geography, "not a geography in the regions list" + hint)
        return
    for r in regions:
        if r["geography"].lower() != geography.lower():
            report.add("FAIL", "residency", r["name"], f"in geography {r['geography']}, not {geography}")


def check_pair(primary: dict, secondary: dict, zones: bool, report: Report) -> None:
    report.used.add("pairing")
    where = f"{primary['name']} + {secondary['name']}"
    km = distance_km(primary, secondary)
    if km is not None:
        report.add("INFO", None, where, f"{km} km apart by the published coordinates")
    if primary["name"] == secondary["name"]:
        report.add("FAIL", "pairing", where, "the same region twice")
        return
    if primary["paired_region"] == secondary["name"]:
        report.add("INFO", None, where, "Azure's paired regions")
    else:
        pair = primary["paired_region"]
        note = (
            f"; {primary['name']} pairs with {pair}" if pair else f"; {primary['name']} has no paired region"
        )
        report.add("CHECK", "pairing", where, "not Azure's paired regions" + note)
        if pair and pair not in REGIONS:
            report.add(
                "INFO", None, pair, "the paired region is not in the regions list: confirm access to it"
            )
    if primary["geography"] != secondary["geography"]:
        report.add(
            "CHECK",
            "pairing",
            where,
            f"crosses geography from {primary['geography']} to "
            f"{secondary['geography']}: confirm data residency allows it",
        )
    if zones and bool(primary["zones"]) != bool(secondary["zones"]):
        weaker = primary if not primary["zones"] else secondary
        report.add(
            "CHECK",
            "pairing",
            where,
            f"{weaker['name']} has no availability zones, so the failover "
            "region is less resilient than the primary",
        )


def list_regions(geography: str | None, group: str | None, zones: bool, report: Report) -> None:
    chosen = [
        r
        for r in DATA["regions"]
        if (not geography or (r["geography"] or "").lower() == geography.lower())
        and (not group or (r["geography_group"] or "").lower() == group.lower())
        and (not zones or r["zones"])
    ]
    for r in chosen:
        report.add("INFO", None, r["name"], facts(r))
    report.add("INFO", None, "count", f"{len(chosen)} of {len(DATA['regions'])} regions match")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("regions", nargs="*", help="programmatic or display names")
    parser.add_argument("--pair", nargs=2, metavar=("PRIMARY", "SECONDARY"))
    parser.add_argument("--zones", action="store_true", help="availability zones are required")
    parser.add_argument("--geography", help="every region must be in this geography")
    parser.add_argument("--group", help="with --list: the geography group, such as Europe or US")
    parser.add_argument("--list", action="store_true", help="list the regions that match the filters")
    args = parser.parse_args(argv)
    report = Report()
    source = DATA["data_commit"]
    report.add(
        "INFO",
        None,
        "data",
        f"Azure Resource Manager locations as cached on {source['date'][:10]} "
        f"(commit {source['sha'][:7]}), read {DATA['read']}",
    )
    if args.list:
        list_regions(args.geography, args.group, args.zones, report)
        return report.emit()
    names = list(args.regions) + (list(args.pair) if args.pair else [])
    if not names:
        parser.print_usage()
        return 2
    regions = resolve(names, report)
    if args.zones:
        check_zones(regions, report)
    if args.geography:
        check_residency(regions, args.geography, report)
    if args.pair:
        primary, secondary = find(args.pair[0]), find(args.pair[1])
        if primary and secondary:
            check_pair(primary, secondary, args.zones, report)
    report.add(
        "INFO",
        None,
        "not assessed",
        "whether each service, SKU and zone-redundant option is offered "
        "in the region, quota, and prices: check the service's own documentation",
    )
    return report.emit()


if __name__ == "__main__":
    sys.exit(main())
