"""Profiles: the schema, the defaults, every tracked profile, the accelerator mapping."""

from __future__ import annotations

import copy
import textwrap
from pathlib import Path

import pytest
import yaml

import common
from helpers import REPO, run

TRACKED = sorted(p.stem for p in (REPO / "profiles").glob("*.yaml"))


def load_raw(name: str) -> dict:
    return yaml.safe_load((REPO / "profiles" / f"{name}.yaml").read_text(encoding="utf-8"))


def errors(profile: dict) -> list[str]:
    return common.schema_errors(common.PROFILE_SCHEMA, profile)


def test_the_three_shipped_profiles_are_tracked() -> None:
    assert {"default", "example", "azure-soc-accelerator"} <= set(TRACKED)


@pytest.mark.parametrize("name", TRACKED)
def test_tracked_profile_loads(name: str) -> None:
    profile = common.load_profile(name)
    assert profile["id"] == name
    sc = profile["security_copilot"]
    assert sc["descriptor_prefix"].isalnum()
    assert sc["publisher"].lower() != "custom"
    assert sc["max_items"] >= 1
    assert profile["backend"]


def test_defaults_fill_the_security_copilot_block() -> None:
    raw = load_raw("default")
    for key in ("security_copilot", "backend", "perception", "triage", "datasets", "lists"):
        raw.pop(key, None)
    assert errors(raw) == []
    profile = common.apply_profile_defaults(copy.deepcopy(raw))
    sc = profile["security_copilot"]
    assert sc["descriptor_prefix"] == "LibreDevOps"
    assert sc["publisher"] == raw["publisher"]["name"]
    assert sc["product"] == "Copilot Agents"
    assert sc["cadence_seconds"] == {}
    assert sc["max_items"] == 5
    assert profile["backend"] == ["defender", "sentinel"]
    assert profile["perception"] == {"agent_tag": "Agent"}
    assert profile["triage"] == {"min_alert_age_minutes": 15}
    assert profile["datasets"] == {} and profile["lists"] == {}


@pytest.mark.parametrize("name", TRACKED)
def test_perception_keys_and_cases_are_explicit(name: str) -> None:
    raw = load_raw(name)
    assert raw["perception"]["agent_tag"] == "Agent"
    assert "agent_owner_names" not in raw["perception"]
    assert raw["triage"]["min_alert_age_minutes"] >= 15
    assert "cases" in raw["datasets"]
    assert "values" in raw["lists"]["perception_triage_titles"]
    assert "values" in raw["lists"]["perception_agent_owners"]


def test_cases_are_off_by_default() -> None:
    assert load_raw("default")["datasets"]["cases"] is None


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("not_a_key",), True),
        (("security_copilot", "descriptor_prefix"), "Has Space"),
        (("security_copilot", "publisher"), "Custom"),
        (("security_copilot", "max_items"), 0),
        (("security_copilot", "cadence_seconds"), {"detection-triage": -1}),
        (("backend",), ["splunk"]),
        (("datasets", "alerts"), {"adapter": "sentinel", "query": "x"}),
        (("datasets", "alerts"), {"query": "x", "target": "Elastic"}),
        (("lists", "vip_users"), {"watchlist": "Vips", "values": ["a"]}),
        (("app_ids", "terraform-author"), "not-a-guid"),
        (("publisher", "website_url"), "http://insecure.example"),
        (("package", "version"), "1.0"),
        (("perception", "agent_tag"), ""),
        (("perception", "unknown"), True),
        (("triage", "min_alert_age_minutes"), -5),
    ],
)
def test_schema_rejects(path: tuple[str, ...], value: object) -> None:
    profile = load_raw("default")
    target = profile
    for key in path[:-1]:
        target = target.setdefault(key, {})
    target[path[-1]] = value
    assert errors(profile), f"{'.'.join(path)} = {value!r} should be rejected"


@pytest.mark.parametrize(
    ("section", "name", "entry"),
    [
        ("datasets", "ticket_ledger", None),
        ("datasets", "alerts", {"adapter": "defender"}),
        ("datasets", "ticket_ledger", {"adapter": "azure_soc_accelerator"}),
        ("datasets", "alerts", {"query": "SecurityAlert | take 5", "target": "Sentinel"}),
        ("lists", "vip_users", None),
        ("lists", "vip_users", {"watchlist": "VipUsers"}),
        ("lists", "org_domains", {"values": ["example.com"]}),
        ("lists", "known_scanners", {"query": "datatable(Value: string) ['10.0.0.1']", "target": "Sentinel"}),
        ("lists", "confidential_incidents", {"adapter": "azure_soc_accelerator"}),
    ],
)
def test_schema_accepts(section: str, name: str, entry: object) -> None:
    profile = load_raw("default")
    profile.setdefault(section, {})[name] = entry
    assert errors(profile) == []


def test_id_must_match_the_file_name(repo: Path) -> None:
    text = (repo / "profiles" / "example.yaml").read_text(encoding="utf-8")
    (repo / "profiles" / "renamed.yaml").write_text(text, encoding="utf-8")
    result = run(repo, "render.py", "--profile", "renamed", "--platform", "m365")
    assert result.returncode == 2
    assert "renamed" in result.stderr


def test_example_maps_its_own_table() -> None:
    query = load_raw("example")["datasets"]["ticket_ledger"]["query"]
    assert "project-rename" in query


def test_accelerator_turns_on_the_ticket_ledger() -> None:
    profile = load_raw("azure-soc-accelerator")
    assert profile["datasets"]["ticket_ledger"] == {"adapter": "azure_soc_accelerator"}
    default = load_raw("default")
    assert default["datasets"]["ticket_ledger"] is None
    # Same branding and app ids as the default profile: it changes data, not names.
    for key in ("tokens", "publisher", "package", "app_id_namespace", "app_ids", "security_copilot"):
        assert profile[key] == default[key], key


def _kql(text: str) -> str:
    """Comparable KQL: comments and blank lines dropped, indentation removed."""
    lines = [line.split("//", 1)[0].rstrip() for line in textwrap.dedent(text).splitlines()]
    return "\n".join(line.strip() for line in lines if line.strip())


def test_accelerator_adapter_matches_the_shared_body() -> None:
    dataset = REPO / "datasets" / "ticket_ledger.yaml"
    body = REPO / "datasets" / "queries" / "soc-incident-state.kql"
    if not (dataset.is_file() and body.is_file()):
        pytest.skip("datasets/ticket_ledger.yaml and its query are not in this checkout")
    adapters = yaml.safe_load(dataset.read_text(encoding="utf-8"))["adapters"]
    adapter = adapters.get("azure_soc_accelerator")
    assert isinstance(adapter, dict), "the azure-soc-accelerator profile picks this adapter"
    assert adapter.get("target") == "Sentinel"
    assert _kql(adapter["query"]) == _kql(body.read_text(encoding="utf-8"))
    # The contract's columns, in its order (contract-soc-incident-state.md).
    for column in (
        "CorrelationId", "IncidentNumber", "ProviderIncidentId", "IncidentTitle", "Severity", "Status",
        "Stage", "Decision", "Responder", "LastStepTime", "Steps", "TicketSystem", "TicketId",
        "TicketNumber", "TicketUrl", "LastWorkflow", "LastRunId", "Failed", "TicketState",
    ):
        assert column in adapter["query"], column


def test_accelerator_turns_on_the_confidential_list() -> None:
    profile = load_raw("azure-soc-accelerator")
    assert profile["lists"]["confidential_incidents"] == {"adapter": "azure_soc_accelerator"}
    # Not listed in the default profile: the dataset file's empty list. Never null, which would
    # remove every shift handover skill that names incidents.
    for name in TRACKED:
        assert (load_raw(name).get("lists") or {}).get("confidential_incidents", "unset") is not None, name


def test_both_accelerator_adapters_declare_the_same_table() -> None:
    """The emulator keeps one declaration per table, so the two must not drift apart."""
    ledger = REPO / "datasets" / "ticket_ledger.yaml"
    confidential = REPO / "datasets" / "confidential_incidents.yaml"
    if not (ledger.is_file() and confidential.is_file()):
        pytest.skip("the accelerator datasets are not in this checkout")

    def table(path: Path) -> list[dict]:
        adapter = yaml.safe_load(path.read_text(encoding="utf-8"))["adapters"]["azure_soc_accelerator"]
        return adapter["tables"]["SocIncidents_CL"]

    assert table(confidential) == table(ledger)
