"""Tests for the manifest-check skill: good and bad manifests, Store mode and package folders."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_manifest.py"
REFS = SKILL / "references"


def run(*args: str) -> tuple[int, list[str]]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True,
                          check=False)
    return done.returncode, done.stdout.splitlines()


def findings(lines: list[str]) -> list[str]:
    return [line for line in lines if line.startswith(("FAIL", "CHECK"))]


def test_good_agent_passes():
    code, lines = run(str(REFS / "good-declarativeAgent.json"))
    assert code == 0, lines
    assert not findings(lines)
    assert "injection guardrail" in lines[-1]


def test_good_manifest_checks_the_agent_it_names():
    code, lines = run(str(REFS / "good-manifest.json"), "--store")
    assert code == 0, lines
    assert not findings(lines)
    assert "app manifest limits" in lines[-1] and "store text policy" in lines[-1]


def test_bad_agent_fails_for_each_defect():
    code, lines = run(str(REFS / "bad-declarativeAgent.json"))
    text = "\n".join(lines)
    assert code == 1
    for expected in ("unknown key 'colour'", "holds [[ or ]]", "unknown key 'emoji'",
                     "actions[1]: missing file", "'../shared/skill' must be a relative path",
                     "'Fast' is not one of", "has a query string", "has 3 path segments",
                     "WebSearch: listed more than once", "unknown capability 'Telepathy'",
                     "unknown option 'sandbox'", "hidden character(s) U+200B"):
        assert "FAIL" in text and expected in text, expected
    for expected in ("1 starter(s)", "OneDriveAndSharePoint: no scope set",
                     "TeamsMessages: no scope set", "Email: no scope set",
                     "EmailActions: can change", "action 'mailApi' calls an API",
                     "locks the whole agent", "emoji U+1F4E7", "URL near",
                     "instructional phrase 'ignore'", "no prompt injection guardrail"):
        assert any(line.startswith("CHECK") and expected in line for line in lines), expected


def test_store_mode_makes_policy_text_fail():
    code, lines = run(str(REFS / "bad-declarativeAgent.json"), "--store")
    assert code == 1
    assert any(line.startswith("FAIL") and "instructional phrase 'ignore'" in line
               for line in lines)
    assert any(line.startswith("FAIL") and "1 starter(s)" in line for line in lines)


def test_bad_app_manifest_fails_for_each_defect():
    code, lines = run(str(REFS / "bad-manifest.json"))
    text = "\n".join(line for line in lines if line.startswith("FAIL"))
    assert code == 1
    for expected in ("unknown key 'plugins'", "name.short: 53 characters", "missing termsOfUseUrl",
                     "developer.name: over 32", "must be HTTPS", "VersionHasMajorLessThan1",
                     "exactly one declarative agent"):
        assert expected in text, expected


def make_package(tmp_path: Path, skill_present: bool) -> Path:
    package = tmp_path / "package"
    package.mkdir()
    manifest = json.loads((REFS / "good-manifest.json").read_text(encoding="utf-8"))
    manifest["copilotAgents"]["declarativeAgents"][0]["file"] = "declarativeAgent.json"
    (package / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    agent = json.loads((REFS / "good-declarativeAgent.json").read_text(encoding="utf-8"))
    agent["agent_skills"] = [{"folder": "skills/triage"}]
    (package / "declarativeAgent.json").write_text(json.dumps(agent), encoding="utf-8")
    if skill_present:
        (package / "skills" / "triage").mkdir(parents=True)
        (package / "skills" / "triage" / "SKILL.md").write_text("---\n", encoding="utf-8")
    return package


def test_package_folder(tmp_path):
    code, lines = run(str(make_package(tmp_path, skill_present=True)))
    assert code == 0, lines
    assert not findings(lines)


def test_package_folder_missing_skill(tmp_path):
    code, lines = run(str(make_package(tmp_path, skill_present=False)))
    assert code == 1
    assert any("no SKILL.md in 'skills/triage'" in line for line in lines)


def test_manifest_naming_a_missing_agent(tmp_path):
    shutil.copy(REFS / "good-manifest.json", tmp_path / "manifest.json")
    code, lines = run(str(tmp_path / "manifest.json"))
    assert code == 1
    assert any("is not in the package" in line for line in lines)


def test_unreadable_input_exits_2(tmp_path):
    broken = tmp_path / "declarativeAgent.json"
    broken.write_text("{ not json", encoding="utf-8")
    code, lines = run(str(broken))
    assert code == 2
    assert lines == [lines[0], "Passes: none"] and lines[0].startswith("FAIL file:")


def test_rules_record_their_sources():
    schema = json.loads((REFS / "schema-rules.json").read_text(encoding="utf-8"))
    assert schema["read"]
    digests = {s["name"]: s["sha256"] for s in schema["sources"]}
    assert digests["Declarative agent manifest schema v1.9"] == (
        "102abde77894ed0d30c5e097a1b17181a16527865fdcd2f824e2578799abd3a5")
    assert schema["declarative_agent"]["version"] == "v1.9"
    policy = json.loads((REFS / "policy-rules.json").read_text(encoding="utf-8"))
    for key, rule in policy.items():
        if isinstance(rule, dict):
            assert rule["source"].startswith("https://learn.microsoft.com/"), key
