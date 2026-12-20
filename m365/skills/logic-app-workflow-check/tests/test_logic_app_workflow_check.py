"""Tests for the logic-app-workflow-check skill: the check over its examples, shapes and edge cases."""

from __future__ import annotations

import copy
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_workflow.py"
REFS = SKILL / "references"
RULES = json.loads((REFS / "workflow-rules.json").read_text(encoding="utf-8"))
GOOD = json.loads((REFS / "good-workflow.json").read_text(encoding="utf-8"))


def run(path: Path, *args: str) -> tuple[int, str]:
    done = subprocess.run(
        [sys.executable, str(SCRIPT), str(path), *args], capture_output=True, text=True, check=False
    )
    return done.returncode, done.stdout


def write(tmp_path: Path, data, name: str = "workflow.json") -> Path:
    path = tmp_path / name
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return path


def script_module():
    spec = importlib.util.spec_from_file_location("check_workflow", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_good_workflow_passes():
    code, out = run(REFS / "good-workflow.json")
    assert code == 0, out
    assert "FAIL" not in out and "CHECK" not in out
    assert out.splitlines()[-1] == (
        "Passes: structure, run after, control flow, variables, expressions, parameters, secrets, connections"
    )


def test_bad_workflow_fails_for_each_mistake():
    code, out = run(REFS / "bad-workflow.json")
    assert code == 1
    for line in [
        "runAfter 'HTTP_-_GET_the_ticket_api_kye' is not an action in the same block: did you mean "
        "'HTTP_-_GET_the_ticket_api_key'?",
        "runAfter status 'Succeded' is not a status",
        "IncrementVariable inside 'For_each_-_alert', which runs in parallel",
        "runStatus 'Failure' [terminate-statuses:",
        "Initialize_variable_-_title: inside 'For_each_-_alert' [variables-global-only:",
        "variables('alert_title') is never initialised",
        "lenght() is not a function: did you mean length()?",
        "FAIL parameters.api_token: the name suggests a secret but the type is 'String'",
        "HTTP_-_GET_the_ticket_api_key: reads a Key Vault secret but does not secure its outputs",
        "inputs.uri: a literal secret",
        "inputs.headers.x-functions-key: a literal credential",
        "inputs.authentication.password: a literal credential",
        "Compose cannot secure its outputs",
        "does not reference the $connections parameter",
        "FAIL parameters: ApiConnection actions need a $connections parameter",
        "CHECK triggers.When_an_incident_is_created: no description",
        "no limit.count: the default of 60 iterations applies",
        "no limit.timeout: the default of PT1H applies",
        "CHECK actions.Scope_-_catch: a failure handler with no Terminate set to Failed after it",
        "union() drops duplicates",
        "CHECK parameters.ticket_queue: no defaultValue",
        "CHECK actions.Create_a_comment: post with no body",
    ]:
        assert line in out, line
    assert out.splitlines()[-1] == "Passes: none"


def test_every_quoted_rule_is_on_record():
    _, out = run(REFS / "bad-workflow.json")
    for rule in re.findall(r"\[([a-z-]+): \"", out):
        assert rule in RULES["quotes"], rule


def test_shapes_unwrap(tmp_path):
    definition = GOOD["definition"]
    values = GOOD["parameters"]
    arm = {
        "resources": [
            {
                "type": "Microsoft.Logic/workflows",
                "properties": {"definition": definition, "parameters": values},
            }
        ]
    }
    code, out = run(write(tmp_path, arm))
    assert code == 0, out
    assert "INFO shape: ARM template; hosting consumption" in out
    resource = {"properties": {"definition": definition, "parameters": values}}
    code, out = run(write(tmp_path, resource))
    assert code == 0 and "INFO shape: ARM resource" in out
    code, out = run(write(tmp_path, definition))
    assert "INFO shape: bare definition" in out


def test_standard_stateless_limits(tmp_path):
    definition = copy.deepcopy(GOOD["definition"])
    definition["triggers"]["Recurrence_-_hourly"] = {
        "type": "Recurrence",
        "description": "Runs every hour.",
        "recurrence": {"frequency": "Hour", "interval": 1},
    }
    until = definition["actions"]["Scope_-_try"]["actions"]["Until_-_summary_acknowledged"]
    until["limit"]["count"] = 200
    code, out = run(write(tmp_path, {"definition": definition, "kind": "Stateless"}))
    assert code == 1
    assert "INFO shape: Standard workflow.json (stateless); hosting standard" in out
    assert "FAIL triggers: 2 triggers" in out
    assert "limit.count 200, allowed 1 to 100" in out
    code, out = run(write(tmp_path, {"definition": definition, "kind": "Stateful"}))
    assert "limit.count 200" not in out


def test_run_after_cycle(tmp_path):
    definition = {
        "triggers": {},
        "actions": {
            "First": {
                "type": "Compose",
                "description": "a",
                "inputs": 1,
                "runAfter": {"Second": ["Succeeded"]},
            },
            "Second": {
                "type": "Compose",
                "description": "b",
                "inputs": 2,
                "runAfter": {"First": ["Succeeded"]},
            },
        },
    }
    code, out = run(write(tmp_path, definition))
    assert code == 1
    assert "runAfter makes a loop: First -> Second -> First" in out


def test_reference_hints(tmp_path):
    definition = {
        "triggers": {"manual": {"type": "Request", "description": "HTTP request.", "kind": "Http"}},
        "actions": {
            "Get_incident": {"type": "Compose", "description": "a", "inputs": 1, "runAfter": {}},
            "Use_it": {
                "type": "Compose",
                "description": "b",
                "runAfter": {"Get_incident": ["Succeeded"]},
                "inputs": "@{body('Get incident')} @{body('manual')} @{items('Get_incident')}",
            },
        },
    }
    _, out = run(write(tmp_path, definition))
    assert "body('Get incident') names no action: the stored key is 'Get_incident'" in out
    assert "body('manual') names no action: that is the trigger, use triggerBody() or triggerOutputs()" in out
    assert "items('Get_incident') names no loop" in out


def test_duplicate_key_and_unreadable(tmp_path):
    code, out = run(write(tmp_path, '{"triggers": {}, "actions": {}, "actions": {}}'))
    assert "FAIL file: the key 'actions' appears twice in one object" in out
    code, out = run(write(tmp_path, "{not json"))
    assert code == 2
    assert out.splitlines()[-1] == "Passes: none"


def test_expression_reader():
    module = script_module()
    assert module.expressions("@@not an expression") == []
    assert module.expressions("@body('a')") == ["body('a')"]
    assert module.expressions("x @{concat('a}', 'b')} y @{utcNow()}") == ["concat('a}', 'b')", "utcNow()"]
    assert module.calls("concat('it''s (not) a call', body('Get_x')?['value'])") == [
        ("concat", "it's (not) a call"),
        ("body", "Get_x"),
    ]


def test_references_record_their_sources():
    for key, source in RULES["sources"].items():
        assert source["url"].startswith("https://"), key
        assert source["licence"] in ("MIT", "CC BY 4.0"), key
        assert len(source["sha256"]) == 64, key
    assert RULES["read"] and RULES["extracted_by"]
    for key, limit in RULES["limits"].items():
        value = limit["value"]
        shown = f"{value:,}" if isinstance(value, int) else value
        assert shown in limit["row"], key
