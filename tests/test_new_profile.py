"""tools/new_profile.py writes a profile the schema accepts, Security Copilot block included."""

from __future__ import annotations

from pathlib import Path

import new_profile
import pytest
import yaml

import common
from helpers import run


def test_defaults_give_a_valid_profile(repo: Path) -> None:
    result = run(repo, "new_profile.py", "acme", "--defaults")
    assert result.returncode == 0, result.stdout + result.stderr
    profile = yaml.safe_load((repo / "profiles" / "acme.yaml").read_text(encoding="utf-8"))
    assert common.schema_errors(common.PROFILE_SCHEMA, profile) == []
    sc = profile["security_copilot"]
    assert sc["descriptor_prefix"].isalnum()
    assert sc["max_items"] == 5 and sc["cadence_seconds"] == {}
    assert profile["backend"] == ["defender", "sentinel"]
    assert profile["datasets"]["ticket_ledger"] is None
    assert profile["datasets"]["cases"] is None
    assert profile["perception"] == {"agent_tag": "Agent"}
    assert profile["triage"] == {"min_alert_age_minutes": 15}
    assert profile["lists"]["perception_triage_titles"] == {"values": []}
    assert profile["lists"]["perception_agent_owners"] == {"values": []}

    checked = run(repo, "render.py", "--profile", "acme", "--platform", "m365")
    assert checked.returncode == 0, checked.stderr
    linted = run(repo, "lint.py", "--profile", "acme", "--platform", "m365")
    assert linted.returncode == 0, linted.stdout + linted.stderr


def test_prefix_drops_what_security_copilot_refuses(repo: Path) -> None:
    result = run(repo, "new_profile.py", "acme-corp", "--defaults")
    assert result.returncode == 0, result.stdout + result.stderr
    profile = yaml.safe_load((repo / "profiles" / "acme-corp.yaml").read_text(encoding="utf-8"))
    assert profile["security_copilot"]["descriptor_prefix"] == "AcmeCorp"
    assert profile["security_copilot"]["publisher"] == profile["publisher"]["name"]


@pytest.mark.parametrize(
    ("name", "short"),
    [("acme", "ACME"), ("acme2", "ACME2"), ("acme-corp", "ACME"), ("contoso", "CONTOSO"),
     ("northwind2", "NORT2"), ("acmecorp2024", "ACME"), ("---", "ORG")],
)
def test_default_short_keeps_digits(name: str, short: str) -> None:
    assert new_profile.default_short(name) == short
    assert len(short) <= new_profile.MAX_BRAND_SHORT


def test_two_profiles_differing_by_a_digit_get_different_prefixes(repo: Path) -> None:
    for name in ("acme", "acme2"):
        assert run(repo, "new_profile.py", name, "--defaults").returncode == 0
    shorts = {
        yaml.safe_load((repo / "profiles" / f"{n}.yaml").read_text(encoding="utf-8"))["tokens"]["brand_short"]
        for n in ("acme", "acme2")
    }
    assert shorts == {"ACME", "ACME2"}
