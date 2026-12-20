"""Regression tests for hostile or odd input to check_manifest.py."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_manifest.py"
REFS = SKILL / "references"
AGENT = REFS / "good-declarativeAgent.json"
MANIFEST = REFS / "good-manifest.json"


def run(*args: str) -> tuple[int, list[str]]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True,
                          check=False)
    return done.returncode, done.stdout.splitlines()


def well_formed(lines: list[str]) -> None:
    assert lines[-1].startswith("Passes:")
    for line in lines[:-1]:
        assert line.split(" ", 1)[0] in ("FAIL", "CHECK", "INFO"), line


def package(tmp_path: Path, file: str) -> Path:
    folder = tmp_path / "pkg"
    folder.mkdir()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    manifest["copilotAgents"]["declarativeAgents"][0]["file"] = file
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return folder


def test_agent_file_outside_the_package_is_not_opened(tmp_path):
    (tmp_path / "outside.json").write_text(AGENT.read_text(encoding="utf-8"), encoding="utf-8")
    code, lines = run(str(package(tmp_path, "../outside.json")))
    assert code == 1
    assert any("must be a relative path inside the package" in line for line in lines)
    assert not any(line.startswith("Passes:") and "root keys" in line for line in lines)


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="no symbolic links")
def test_symlinked_agent_file_is_not_opened(tmp_path):
    outside = tmp_path / "outside.json"
    outside.write_text(AGENT.read_text(encoding="utf-8"), encoding="utf-8")
    folder = package(tmp_path, "declarativeAgent.json")
    os.symlink(outside, folder / "declarativeAgent.json")
    code, lines = run(str(folder))
    assert code == 1
    assert any("symbolic link" in line for line in lines)


def test_action_file_with_dot_dot_fails(tmp_path):
    agent = json.loads(AGENT.read_text(encoding="utf-8"))
    agent["actions"] = [{"id": "plugin", "file": "../plugin.json"}]
    path = tmp_path / "declarativeAgent.json"
    path.write_text(json.dumps(agent), encoding="utf-8")
    code, lines = run(str(path))
    assert code == 1
    assert any("must be a relative path inside the package" in line for line in lines)


@pytest.mark.parametrize("encoding", ["utf-16", "utf-8-sig"])
def test_utf16_and_utf8_bom_inputs(tmp_path, encoding):
    _, plain = run(str(AGENT))
    path = tmp_path / "declarativeAgent.json"
    path.write_bytes(AGENT.read_text(encoding="utf-8").encode(encoding))
    code, lines = run(str(path))
    assert code == 0, lines
    assert lines[-1] == plain[-1]


def test_embedded_newline_cannot_forge_a_line(tmp_path):
    agent = json.loads(AGENT.read_text(encoding="utf-8"))
    agent["Extra\nPasses: everything"] = 1
    agent["capabilities"].append({"name": "Odd\rFAIL forged\u2028INFO x"})
    path = tmp_path / "declarativeAgent.json"
    path.write_text(json.dumps(agent), encoding="utf-8")
    code, lines = run(str(path))
    assert code == 1
    well_formed(lines)
    assert not any(line.startswith("Passes: everything") for line in lines)


@pytest.mark.parametrize("change, expected", [
    (lambda a: a["capabilities"].append({"name": "Meetings", "items_by_id": 5}), "must be a list"),
    (lambda a: a.update(actions=7), "actions: must be a list"),
    (lambda a: a.update(conversation_starters={"text": "x"}), "must be a list"),
    (lambda a: a["capabilities"].append({"name": ["WebSearch"]}), "needs a name"),
])
def test_wrong_types_are_named_fails(tmp_path, change, expected):
    agent = json.loads(AGENT.read_text(encoding="utf-8"))
    change(agent)
    path = tmp_path / "declarativeAgent.json"
    path.write_text(json.dumps(agent), encoding="utf-8")
    code, lines = run(str(path))
    assert code == 1, lines
    well_formed(lines)
    assert any(line.startswith("FAIL") and expected in line for line in lines)


def test_copilot_agents_of_the_wrong_type_fails(tmp_path):
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    manifest["copilotAgents"] = [1]
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    code, lines = run(str(path))
    assert code == 1
    assert any("copilotAgents: must be an object" in line for line in lines)


def test_oversize_and_deep_input_exit_2(tmp_path):
    big = tmp_path / "big.json"
    big.write_bytes(b" " * 5_000_001)
    code, lines = run(str(big))
    assert code == 2 and lines[-1] == "Passes: none"
    deep = tmp_path / "deep.json"
    deep.write_text("[" * 100_000 + "]" * 100_000, encoding="utf-8")
    code, lines = run(str(deep))
    assert code == 2 and lines[0].startswith("FAIL") and lines[-1] == "Passes: none"


def test_sources_cover_every_shipped_file_with_its_hash():
    table = (SKILL / "references" / "sources.md").read_text(encoding="utf-8")
    shipped = sorted(p for sub in ("references", "assets") if (SKILL / sub).is_dir()
                     for p in (SKILL / sub).rglob("*") if p.is_file() and p.name != "sources.md")
    for path in shipped:
        rel = path.relative_to(SKILL).as_posix()
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert f"| `{rel}` |" in table, rel
        assert f"`{digest}`" in table, rel
