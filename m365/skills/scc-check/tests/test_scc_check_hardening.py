"""Regression tests for hostile or odd input to check_scc.py, and the review findings."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_scc.py"
GOOD = SKILL / "references" / "good-agent.yaml"

sys.path.insert(0, str(SKILL / "scripts"))
import yamlish  # noqa: E402

MCP = """  - Format: MCP
    Settings:
      Endpoint: https://mcp.example.org
      UseStreamableHttp: true
      UsePluginAuth: true
      AllowedTools: {tools}
"""
QUERY = ("            DeviceProcessEvents\n"
         "            | where Timestamp > ago({{LookbackHours}}h)\n")


def run(*args: str) -> tuple[int, list[str]]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True,
                          check=False)
    return done.returncode, done.stdout.splitlines()


def well_formed(lines: list[str]) -> None:
    assert lines[-1].startswith("Passes:")
    for line in lines[:-1]:
        assert line.split(" ", 1)[0] in ("FAIL", "CHECK", "INFO"), line


def with_mcp(tmp_path: Path, tools: str) -> Path:
    text = GOOD.read_text(encoding="utf-8").replace("SkillGroups:\n",
                                                    "SkillGroups:\n" + MCP.format(tools=tools), 1)
    path = tmp_path / "agent.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def with_query(tmp_path: Path, query: str) -> Path:
    text = GOOD.read_text(encoding="utf-8")
    assert QUERY in text
    path = tmp_path / "agent.yaml"
    path.write_text(text.replace(QUERY, query, 1), encoding="utf-8")
    return path


def test_allowed_tools_block_list_is_read(tmp_path):
    code, lines = run(str(with_mcp(tmp_path, "\n        - list_incidents\n        - update_incident")))
    assert any("AllowedTools: is a list" in line for line in lines)
    assert any("'update_incident'" in line and "change something" in line for line in lines)
    assert code == 0


def test_allowed_tools_flow_list_and_string(tmp_path):
    _, lines = run(str(with_mcp(tmp_path, "[list_incidents, isolate_device]")))
    assert any("'isolate_device'" in line for line in lines)
    _, lines = run(str(with_mcp(tmp_path, "list_incidents,delete_alert")))
    assert any("'delete_alert'" in line for line in lines)
    assert not any("is a list" in line for line in lines)


def test_allowed_tools_wrong_type_fails(tmp_path):
    code, lines = run(str(with_mcp(tmp_path, "12")))
    assert code == 1
    assert any(line.startswith("FAIL") and "AllowedTools: is a int" in line for line in lines)


def test_drop_table_fails(tmp_path):
    code, lines = run(str(with_query(tmp_path, "            .drop table DeviceProcessEvents\n")))
    assert code == 1
    assert any(line.startswith("FAIL") and ".drop" in line for line in lines)


def test_other_write_commands_fail(tmp_path):
    for command in (".set-or-replace T <| DeviceEvents", ".purge table T records <| where true",
                    ".execute database script <|\n            .drop table T",
                    ".alter table T (a:string)", ".append T <| DeviceEvents"):
        code, lines = run(str(with_query(tmp_path, f"            {command}\n")))
        assert code == 1, command
        verb = command.split()[0]
        assert any(line.startswith("FAIL") and verb in line for line in lines), command


def test_show_is_a_check_not_a_fail(tmp_path):
    code, lines = run(str(with_query(tmp_path, "            .show tables\n")))
    assert code == 0
    assert any(line.startswith("CHECK") and ".show" in line for line in lines)


def test_command_text_in_strings_and_comments_is_not_a_command(tmp_path):
    query = ("            // .drop table DeviceProcessEvents\n"
             "            DeviceProcessEvents\n"
             "            | where Timestamp > ago({{LookbackHours}}h)\n"
             "            | where ProcessCommandLine has \".drop table\"\n"
             "                or ProcessCommandLine has '.purge'\n")
    code, lines = run(str(with_query(tmp_path, query)))
    assert code == 0
    assert not any("management command" in line for line in lines)


def test_command_on_a_later_line_is_a_check(tmp_path):
    query = QUERY + "            .drop table DeviceProcessEvents\n"
    _, lines = run(str(with_query(tmp_path, query)))
    assert any(line.startswith("CHECK") and "very start of a request" in line for line in lines)


def test_utf16_and_utf8_bom_inputs(tmp_path):
    _, plain = run(str(GOOD))
    for encoding in ("utf-16", "utf-8-sig"):
        path = tmp_path / f"agent-{encoding}.yaml"
        path.write_bytes(GOOD.read_text(encoding="utf-8").encode(encoding))
        code, lines = run(str(path))
        assert code == 0, encoding
        assert lines[-1] == plain[-1], encoding


def test_embedded_newline_cannot_forge_a_line(tmp_path):
    doc = yamlish.load(GOOD.read_text(encoding="utf-8"))
    doc["Descriptor"]["Name"] = "Bad Name\nPasses: everything\nINFO forged"
    doc["Spare\u2028FAIL key"] = 1
    path = tmp_path / "agent.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    code, lines = run(str(path))
    assert code == 1
    well_formed(lines)
    assert not any(line.startswith("Passes: everything") for line in lines)


def test_wrong_types_are_named_fails(tmp_path):
    doc = yamlish.load(GOOD.read_text(encoding="utf-8"))
    doc["SkillGroups"][0]["Skills"][0]["Inputs"] = {"Name": "LookbackHours"}
    doc["AgentDefinitions"][0]["Triggers"] = "Default"
    doc["Descriptor"]["Settings"] = [{"Name": ["not", "text"]}]
    path = tmp_path / "agent.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    code, lines = run(str(path))
    assert code == 1
    well_formed(lines)
    assert any("Inputs: must be a list, not a dict" in line for line in lines)
    assert any("Triggers: must be a list, not a str" in line for line in lines)


def test_oversize_and_deep_input_exit_2(tmp_path):
    big = tmp_path / "big.yaml"
    big.write_bytes(b"#" * 5_000_001)
    code, lines = run(str(big))
    assert code == 2 and lines[0].startswith("FAIL") and lines[-1] == "Passes: none"
    deep = tmp_path / "deep.json"
    deep.write_text("[" * 100_000 + "]" * 100_000, encoding="utf-8")
    code, lines = run(str(deep))
    assert code == 2 and lines[-1] == "Passes: none"


def test_sources_cover_every_shipped_file_with_its_hash():
    table = (SKILL / "references" / "sources.md").read_text(encoding="utf-8")
    shipped = sorted(p for sub in ("references", "assets") if (SKILL / sub).is_dir()
                     for p in (SKILL / sub).rglob("*") if p.is_file() and p.name != "sources.md")
    for path in shipped:
        rel = path.relative_to(SKILL).as_posix()
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert f"| `{rel}` |" in table, rel
        assert f"`{digest}`" in table, rel
