"""Helpers the tests share. conftest.py puts this folder and tools/ on sys.path."""

from __future__ import annotations

import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
TOOLS = REPO / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))


def run(root: Path, script: str, *args: str) -> subprocess.CompletedProcess[str]:
    """Run one of the tools in a copy, with the interpreter running the tests."""
    return subprocess.run(
        [sys.executable, f"tools/{script}", *args], cwd=root, capture_output=True, text=True
    )


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text).lstrip("\n"), encoding="utf-8")
    return path


def add_skill(
    root: Path,
    name: str,
    *,
    version: str = "1.0",
    extra: dict[str, str] | None = None,
    licensed: bool = True,
) -> Path:
    """A minimal valid skill under m365/skills/, plus any extra files given as {path: text}.

    licensed=False leaves out the `license` field and references/sources.md, for the licence checks.
    """
    skill = root / "m365" / "skills" / name
    licence_line = "license: MIT; no extracted data, see references/sources.md" if licensed else ""
    write(
        skill / "SKILL.md",
        f"""
        ---
        name: {name}
        description: Checks a thing and reports what it found. Skill version {version}.
        {licence_line}
        ---

        # {name}

        Run scripts/check.py on the input and report the result.
        """,
    )
    write(skill / "scripts" / "check.py", "print('ok')\n")
    write(skill / "references" / "notes.md", "Reference notes.\n")
    if licensed:
        write(skill / "references" / "sources.md", "# Sources\n\nNo extracted data.\n")
    write(skill / "tests" / "test_check.py", "def test_ok():\n    assert True\n")
    for rel, text in (extra or {}).items():
        write(skill / rel, text)
    return skill


class _Indented(yaml.SafeDumper):
    """Lists indented under their key, as agent.yaml writes them, so text edits still match."""

    def increase_indent(self, flow: bool = False, indentless: bool = False) -> None:
        return super().increase_indent(flow, False)


def plain_agent(root: Path, agent: str, *, edition: str = "premium") -> Path:
    """Reduce an agent in a copy to WebSearch, no skills and no starter dependencies, so a test
    can add exactly what it is about. Every Premium agent now carries skills and scoped grounding."""
    path = root / "m365" / edition / "agents" / agent / "agent.yaml"
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))
    spec.pop("skills", None)
    spec["capabilities"] = [c for c in spec.get("capabilities", []) if c.get("name") == "WebSearch"]
    spec["conversation_starters"] = [s for s in spec["conversation_starters"] if "depends_on" not in s]
    swap = {"skills/precedence.md": "shared/knowledge-precedence.md"}
    spec["instructions"] = [swap.get(f, f) for f in spec["instructions"] if f != "shared/work-data.md"]
    text = yaml.dump(spec, Dumper=_Indented, sort_keys=False, width=1000, allow_unicode=True)
    path.write_text(text, encoding="utf-8")
    return path


def attach_skill(root: Path, agent: str, skill: str, *, edition: str = "premium") -> None:
    """List a skill in an agent's agent.yaml, in place of any it had."""
    path = plain_agent(root, agent, edition=edition)
    text = path.read_text(encoding="utf-8")
    assert "\nskills:" not in text
    text = text.replace("\ninstructions:", f"\nskills:\n  - {skill}\n\ninstructions:", 1)
    path.write_text(text, encoding="utf-8")


def remove_sca(root: Path) -> None:
    """Take the Security Copilot tooling out of a copy, to test the Microsoft 365 half alone."""
    shutil.rmtree(root / "tools" / "sca", ignore_errors=True)
    (root / "security-copilot.just").unlink(missing_ok=True)


def agent_yaml(root: Path, agent: str, edition: str = "premium") -> Path:
    return root / "m365" / edition / "agents" / agent / "agent.yaml"


def make_basic(
    root: Path, source: str = "powershell-author", new_id: str | None = None, *, tier: str = "none"
) -> str:
    """Copy a Premium agent into the Basic edition as `<source>-basic`, declaring `tier`."""
    new_id = new_id or f"{source}-basic"
    target = root / "m365" / "basic" / "agents" / new_id
    shutil.copytree(root / "m365" / "premium" / "agents" / source, target)
    path = plain_agent(root, new_id, edition="basic")
    lines = []
    for line in path.read_text(encoding="utf-8").splitlines(keepends=True):
        if line.startswith("id:"):
            line = f"id: {new_id}\n"
        elif line.startswith("licence_tier:"):
            line = f"licence_tier: {tier}\n"
        elif line.startswith("name:"):
            line = 'name: "{{brand_short}} Basic Helper"\n'
        lines.append(line)
    path.write_text("".join(lines), encoding="utf-8")
    return new_id
