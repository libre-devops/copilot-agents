"""Helpers the tests share. conftest.py puts this folder and tools/ on sys.path."""

from __future__ import annotations

import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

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


def add_skill(root: Path, name: str, *, version: str = "1.0", extra: dict[str, str] | None = None) -> Path:
    """A minimal valid skill under m365/skills/, plus any extra files given as {path: text}."""
    skill = root / "m365" / "skills" / name
    write(
        skill / "SKILL.md",
        f"""
        ---
        name: {name}
        description: Checks a thing and reports what it found. Skill version {version}.
        ---

        # {name}

        Run scripts/check.py on the input and report the result.
        """,
    )
    write(skill / "scripts" / "check.py", "print('ok')\n")
    write(skill / "references" / "notes.md", "Reference notes.\n")
    write(skill / "tests" / "test_check.py", "def test_ok():\n    assert True\n")
    for rel, text in (extra or {}).items():
        write(skill / rel, text)
    return skill


def attach_skill(root: Path, agent: str, skill: str, *, edition: str = "premium") -> None:
    """List a skill in an agent's agent.yaml."""
    path = root / "m365" / edition / "agents" / agent / "agent.yaml"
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
    path = target / "agent.yaml"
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
