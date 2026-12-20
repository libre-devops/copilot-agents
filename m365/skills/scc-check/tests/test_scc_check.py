"""Tests for the scc-check skill: good and bad manifests, Store mode, JSON input."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_scc.py"
REFS = SKILL / "references"

sys.path.insert(0, str(SKILL / "scripts"))
import yamlish  # noqa: E402


def run(*args: str) -> tuple[int, list[str]]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True,
                          check=False)
    return done.returncode, done.stdout.splitlines()


def findings(lines: list[str]) -> list[str]:
    return [line for line in lines if line.startswith(("FAIL", "CHECK"))]


@pytest.mark.parametrize("store", [[], ["--store"]])
def test_good_agent_passes(store):
    code, lines = run(str(REFS / "good-agent.yaml"), *store)
    assert code == 0, lines
    assert not findings(lines)
    assert "injection guardrail" in lines[-1] and "store review rules" in lines[-1]


def test_good_agent_as_json(tmp_path):
    doc = yamlish.load((REFS / "good-agent.yaml").read_text(encoding="utf-8"))
    path = tmp_path / "agent.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    code, lines = run(str(path))
    assert code == 0 and not findings(lines), lines


def test_bad_agent_fails_for_each_platform_rule():
    code, lines = run(str(REFS / "bad-agent.yaml"))
    fails = "\n".join(line for line in lines if line.startswith("FAIL"))
    assert code == 1
    for expected in ("Descriptor.Name: 'Example Triage/Agent'", "no Description",
                     "Format 'Workflow'", "a Sentinel target needs Settings.SubscriptionId",
                     "{{IncidentNumber}} in Template", "'Read.Alerts': no whitespace and no period",
                     "Target 'Splunk'", "LogicApp skill needs Settings.TriggerName",
                     "MCP group needs Settings.UseStreamableHttp", "TokenScope is required",
                     "2 definitions", "Name 'Sentinel Triage'", "no Product",
                     "must include the manifest's own Descriptor.Name",
                     "AgentSingleInstanceConstraint 'Region'", "no ProcessSkill",
                     "must be a whole number", "needs Interfaces: [InteractiveAgent]",
                     "exactly one input, UserRequest", "needs at least one trigger"):
        assert expected in fails, expected


def test_bad_agent_store_and_design_checks():
    code, lines = run(str(REFS / "bad-agent.yaml"))
    checks = "\n".join(line for line in lines if line.startswith("CHECK"))
    for expected in ("Publisher: is Custom", "holds Microsoft, Sentinel", "44 characters",
                     "'Skill_01': a generic name", "input 'IncidentId' has no Description",
                     "hardcoded ago(7d)", "a LogicApp skill, the platform's only write path",
                     "'update_incident' look like", "no prompt injection guardrail",
                     "the word \"ignore\"", "both DefaultPeriodSeconds and DefaultPollPeriodSeconds"):
        assert expected in checks, expected


def test_store_mode_makes_store_rules_fail():
    code, lines = run(str(REFS / "bad-agent.yaml"), "--store")
    assert any(line.startswith("FAIL") and "hardcoded ago(7d)" in line for line in lines)
    assert any(line.startswith("FAIL") and "Publisher: is Custom" in line for line in lines)


def test_plugin_without_agent_definitions(tmp_path):
    doc = yamlish.load((REFS / "good-agent.yaml").read_text(encoding="utf-8"))
    del doc["AgentDefinitions"]
    path = tmp_path / "plugin.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    code, lines = run(str(path))
    assert code == 0
    assert any("uploads as a plugin" in line for line in lines)


def test_template_size_limit(tmp_path):
    doc = yamlish.load((REFS / "good-agent.yaml").read_text(encoding="utf-8"))
    doc["SkillGroups"][0]["Skills"][0]["Settings"]["Template"] = "x" * 80_001
    path = tmp_path / "big.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    code, lines = run(str(path))
    assert code == 1
    assert any("80,001 characters" in line for line in lines)


def test_unreadable_manifest_exits_2(tmp_path):
    path = tmp_path / "broken.yaml"
    path.write_text("Descriptor: &a\n  Name: x\nOther: *b\n", encoding="utf-8")
    code, lines = run(str(path))
    assert code == 2
    assert lines[-1] == "Passes: none"


def test_yamlish_matches_pyyaml_on_the_references():
    yaml = pytest.importorskip("yaml")
    for name in ("good-agent.yaml", "bad-agent.yaml"):
        text = (REFS / name).read_text(encoding="utf-8")
        assert yamlish.load(text) == yaml.safe_load(text), name
