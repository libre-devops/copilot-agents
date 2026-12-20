"""Literal credentials, and hostile input: other encodings, wrong types, deep nesting, long chains
and text that tries to forge a line."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_workflow.py"
TRIGGER = {"manual": {"type": "Request", "kind": "Http", "inputs": {"schema": {}}, "description": "t"}}


def run(path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True, check=False
    )


def workflow(tmp_path: Path, actions: dict, name: str = "wf.json", encoding: str = "utf-8") -> Path:
    path = tmp_path / name
    path.write_bytes(json.dumps({"triggers": TRIGGER, "actions": actions}).encode(encoding))
    return path


def http(body=None, uri: str = "https://api.example.com/x", after: dict | None = None, **extra) -> dict:
    inputs = {"method": "POST", "uri": uri, **extra}
    if body is not None:
        inputs["body"] = body
    return {"type": "Http", "description": "d", "runAfter": after or {}, "inputs": inputs}


def test_literal_passwords_and_client_secrets_fail(tmp_path):
    actions = {
        "Token": http("grant_type=client_credentials&client_id=a&client_secret=Sup3rS3cret"),
        "Login": http(
            {"username": "svc", "password": "Hunter2!", "clientSecret": "abc123"},
            after={"Token": ["Succeeded"]},
        ),
        "Query": http(uri="https://api.example.com/x?password=Hunter3", after={"Login": ["Succeeded"]}),
        "Init": {
            "type": "InitializeVariable",
            "description": "d",
            "runAfter": {"Query": ["Succeeded"]},
            "inputs": {"variables": [{"name": "adminPassword", "type": "string", "value": "P@ss"}]},
        },
    }
    done = run(workflow(tmp_path, actions))
    assert done.returncode == 1
    for line in (
        "FAIL actions.Token.inputs.body: a literal credential after client_secret=",
        "FAIL actions.Login.inputs.body.password: a literal credential",
        "FAIL actions.Login.inputs.body.clientSecret: a literal credential",
        "FAIL actions.Query.inputs.uri: a literal credential after password=",
        "FAIL actions.Init.inputs.variables[0]: variable 'adminPassword' holds a literal credential",
    ):
        assert line in done.stdout, line


def test_credentials_from_parameters_and_paging_tokens_pass(tmp_path):
    actions = {
        "Token": http("client_id=a&client_secret=@{parameters('clientSecret')}"),
        "Login": http(
            {"password": "@parameters('password')", "nextPageToken": "abc"}, after={"Token": ["Succeeded"]}
        ),
    }
    done = run(workflow(tmp_path, actions))
    assert "literal credential" not in done.stdout, done.stdout


def test_utf16_with_a_byte_order_mark_is_read(tmp_path):
    done = run(workflow(tmp_path, {"Login": http({"password": "Hunter2!"})}, encoding="utf-16"))
    assert "FAIL actions.Login.inputs.body.password: a literal credential" in done.stdout, done.stdout


def test_wrong_types_are_fails_not_crashes(tmp_path):
    actions = {
        "Text": "not an action",
        "Loop": {
            "type": "Foreach",
            "description": "d",
            "runAfter": [],
            "actions": ["x"],
            "runtimeConfiguration": "fast",
        },
        "Choose": {"type": "Switch", "description": "d", "runAfter": {}, "cases": "none"},
        "Init": {
            "type": "InitializeVariable",
            "description": "d",
            "runAfter": {},
            "inputs": {"variables": {}},
        },
    }
    done = run(workflow(tmp_path, actions))
    assert "Traceback" not in done.stderr
    for line in (
        "FAIL actions.Text: an action must be an object",
        "FAIL actions.Loop: runAfter must be an object",
        "FAIL actions.Loop.actions: must be an object of actions",
        "FAIL actions.Choose.cases: must be an object of cases",
        "FAIL actions.Init.inputs.variables: must be a list",
    ):
        assert line in done.stdout, line
    (tmp_path / "list.json").write_text("[1, 2]", encoding="utf-8")
    assert "top level must be a JSON object" in run(tmp_path / "list.json").stdout
    (tmp_path / "def.json").write_text('{"definition": [1]}', encoding="utf-8")
    assert run(tmp_path / "def.json").returncode == 2


def test_deep_nesting_and_long_chains_do_not_crash(tmp_path):
    (tmp_path / "deep.json").write_text("[" * 5000 + "]" * 5000, encoding="utf-8")
    done = run(tmp_path / "deep.json")
    assert done.returncode == 2 and "nests more than 64 levels" in done.stdout
    chain = {f"A{i}": http(after={f"A{i - 1}": ["Succeeded"]} if i else {}) for i in range(1500)}
    chain["A0"]["runAfter"] = {"A1499": ["Succeeded"]}
    done = run(workflow(tmp_path, chain))
    assert "Traceback" not in done.stderr and "runAfter makes a loop" in done.stdout


def test_input_cannot_forge_a_line(tmp_path):
    action = http()
    del action["description"]
    done = run(workflow(tmp_path, {"Bad\nPasses: structure\u2028FAIL x": action}))
    lines = done.stdout.splitlines()
    assert [n for n, line in enumerate(lines) if line.startswith("Passes:")] == [len(lines) - 1]
    assert "Bad\\x0aPasses: structure\\u2028FAIL x" in done.stdout
