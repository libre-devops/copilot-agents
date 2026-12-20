"""Tests for the azure-region-check skill: facts, zones, residency, pairs and the list."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_regions.py"
DATA = json.loads((SKILL / "references" / "regions.json").read_text(encoding="utf-8"))
REGIONS = {r["name"]: r for r in DATA["regions"]}


def run(*args: str) -> tuple[int, str]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False)
    return done.returncode, done.stdout


def zoned_pair() -> tuple[dict, dict]:
    """A region and its pair, both with zones and in one geography, from the data itself."""
    for r in DATA["regions"]:
        other = REGIONS.get(r["paired_region"] or "")
        if r["zones"] and other and other["zones"] and other["geography"] == r["geography"]:
            return r, other
    raise AssertionError("no zoned pair in the data")


def test_a_good_pair_passes():
    primary, secondary = zoned_pair()
    code, out = run(
        "--pair", primary["name"], secondary["name"], "--zones", "--geography", primary["geography"]
    )
    assert code == 0, out
    assert "FAIL" not in out and "CHECK" not in out
    assert "Azure's paired regions" in out and "km apart" in out
    assert out.splitlines()[-1] == "Passes: regions known, zones, pairing, residency"


def test_display_names_and_unknown_regions():
    primary, _ = zoned_pair()
    code, out = run(primary["display_name"])
    assert code == 0 and f"INFO {primary['name']}: {primary['display_name']} ({primary['name']})" in out
    code, out = run(primary["name"][:-1] + "x")
    assert code == 1 and "not in the regions list: did you mean" in out


def test_zones_residency_and_pairing_fail():
    no_zones = next(r for r in DATA["regions"] if not r["zones"])
    code, out = run(no_zones["name"], "--zones")
    assert code == 1 and f"FAIL {no_zones['name']}: no availability zones" in out
    primary, _ = zoned_pair()
    elsewhere = next(r for r in DATA["regions"] if r["geography"] != primary["geography"] and r["zones"])
    code, out = run("--pair", primary["name"], elsewhere["name"], "--geography", primary["geography"])
    assert code == 1
    assert (
        f"FAIL {elsewhere['name']}: in geography {elsewhere['geography']}, not {primary['geography']}" in out
    )
    assert "not Azure's paired regions" in out
    assert f"crosses geography from {primary['geography']} to {elsewhere['geography']}" in out
    code, out = run(primary["name"], "--geography", "Atlantis")
    assert "FAIL Atlantis: not a geography in the regions list" in out


def test_list_filters():
    code, out = run("--list", "--zones")
    count = sum(1 for r in DATA["regions"] if r["zones"])
    assert f"INFO count: {count} of {len(DATA['regions'])} regions match" in out
    assert code == 0


def test_no_input_exits_2():
    code, _ = run()
    assert code == 2


def test_data_records_its_source_and_carries_no_ids():
    for source in DATA["sources"].values():
        assert source["licence"].startswith("MIT") and len(source["sha256"]) == 64
    assert DATA["data_commit"]["sha"] and DATA["read"]
    text = (SKILL / "references" / "regions.json").read_text(encoding="utf-8")
    assert "/subscriptions/" not in text
    assert len(DATA["regions"]) >= 50
