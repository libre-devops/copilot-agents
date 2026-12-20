"""Test mode: backend-free KQL per skill, canonical tables, and adapter queries for the emulator."""

from __future__ import annotations

import json

import sca
from sca.__main__ import plan_runs
from sca_helpers import AGENT, REPO


def render_test(profile, root):
    out = sca.test_dir(profile["id"], root)
    entries = sca.render(profile, root, out, test_mode=True)
    return entries, out


def test_layout_matches_the_ldo_copilot_test_command(repo, profile):
    entries, out = render_test(profile, repo)
    assert out == repo / "build" / "test" / "default"
    assert sorted(p.name for p in (out / AGENT).iterdir()) == [
        "GetOpenAlerts.kql",
        "GetSignInContext.kql",
        "tables.json",
    ]
    assert entries[0]["test_mode"] is True
    assert set(entries[0]["files"]) == {"GetOpenAlerts.kql", "GetSignInContext.kql", "tables.json"}


def test_datasets_and_lists_become_plain_tables(repo, profile):
    _, out = render_test(profile, repo)
    fetch = (out / AGENT / "GetOpenAlerts.kql").read_text(encoding="utf-8")
    assert fetch.splitlines()[1] == "alerts"
    assert "| top 5 by TimeGenerated desc" in fetch  # profile values still substitute
    assert "{{LookbackHours}}" in fetch  # inputs are left for the test case
    context = (out / AGENT / "GetSignInContext.kql").read_text(encoding="utf-8")
    assert context.startswith("let privileged = privileged_accounts;\nsignins\n")


def test_tables_json_holds_canonical_columns_and_list_tables(repo, profile):
    _, out = render_test(profile, repo)
    tables = json.loads((out / AGENT / "tables.json").read_text(encoding="utf-8"))
    assert sorted(tables) == ["alerts", "privileged_accounts", "signins"]
    assert tables["privileged_accounts"] == [{"name": "Value", "type": "string"}]
    assert {"name": "IsOwnDetection", "type": "bool"} in tables["alerts"]


def test_test_mode_keeps_skills_a_profile_turns_off(repo, lab):
    _, out = render_test(lab, repo)
    assert (out / AGENT / "GetSignInContext.kql").is_file()


def test_adapter_queries_and_their_custom_tables(repo, profile):
    _, out = render_test(profile, repo)
    datasets = out / "datasets"
    assert sorted(p.name for p in datasets.iterdir()) == [
        "alerts.defender.kql",
        "alerts.sentinel.kql",
        "signins.sentinel.kql",
        "tables.json",
    ]
    assert (datasets / "alerts.defender.kql").read_text(encoding="utf-8").startswith("FixtureAlertInfo\n")
    tables = json.loads((datasets / "tables.json").read_text(encoding="utf-8"))
    assert sorted(tables) == ["FixtureAlertInfo", "FixtureSecurityAlert", "FixtureSigninLogs"]


def test_profile_queries_are_written_for_their_own_cases(repo, profile):
    profile["datasets"] = {"alerts": {"query": "OwnAlerts_CL | project AlertId = Id"}}
    _, out = render_test(profile, repo)
    assert (out / "datasets" / "alerts.default.kql").read_text(
        encoding="utf-8"
    ) == "OwnAlerts_CL | project AlertId = Id\n"


def test_test_mode_output_is_deterministic(repo, profile):
    _, out = render_test(profile, repo)
    before = {p.name: p.read_bytes() for p in (out / AGENT).iterdir()}
    render_test(profile, repo)
    assert {p.name: p.read_bytes() for p in (out / AGENT).iterdir()} == before


def test_test_plan_pairs_each_query_with_its_cases(repo, profile):
    render_test(profile, repo)
    runs = {run["name"]: run for run in plan_runs(repo, "default")}
    agent = runs[AGENT]
    assert [q.name for q in agent["queries"]] == ["GetOpenAlerts.kql", "GetSignInContext.kql"]
    assert agent["tests"] == repo / "security-copilot" / "agents" / AGENT / "tests"
    assert agent["tables"].name == "tables.json"
    assert [q.name for q in runs["datasets"]["queries"]] == [
        "alerts.defender.kql",
        "alerts.sentinel.kql",
        "signins.sentinel.kql",
    ]
    assert runs["datasets"]["untested"] == []


def test_the_justfile_recipes_exist():
    text = (REPO / "security-copilot.just").read_text(encoding="utf-8")
    for recipe in ("sca-render", "sca-lint", "sca-test", "sca-package"):
        assert f"\n{recipe} " in text or f"\n{recipe}:" in text
    assert 'env("LDO", "uvx --from libre-devops-helpers==0.17.0 ldo")' in text
