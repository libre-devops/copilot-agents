"""AI.md is the one source of the assistant instructions; AGENTS.md is generated from it."""

from __future__ import annotations

import re
from pathlib import Path

import ai_instructions

from helpers import REPO, run


def test_committed_agents_md_is_current() -> None:
    assert ai_instructions.is_current(REPO), "AGENTS.md is out of date with AI.md: run 'just ai'"


def test_check_fails_when_ai_md_changes(repo: Path) -> None:
    (repo / "AI.md").write_text((repo / "AI.md").read_text(encoding="utf-8") + "\n- A new rule.\n")
    result = run(repo, "ai_instructions.py", "--check")
    assert result.returncode == 1
    assert "run 'just ai'" in result.stderr


def test_write_makes_it_current_again(repo: Path) -> None:
    (repo / "AI.md").write_text("# Rules\n\n- One rule.\n", encoding="utf-8")
    assert run(repo, "ai_instructions.py").returncode == 0
    assert run(repo, "ai_instructions.py", "--check").returncode == 0
    assert (repo / "AGENTS.md").read_text(encoding="utf-8").startswith(
        "<!-- Generated from AI.md by 'just ai'. Edit AI.md, not this file. -->\n\n# Rules\n"
    )


def test_claude_md_only_imports_ai_md() -> None:
    assert (REPO / "CLAUDE.md").read_text(encoding="utf-8") == "@AI.md\n"


def test_ai_md_names_no_assistant_and_keeps_the_attribution_rule() -> None:
    text = (REPO / "AI.md").read_text(encoding="utf-8")
    assert re.findall(r"(?i)claude|anthropic|openai|gemini|codex", text) == ["CLAUDE"]  # the file name
    assert "No AI attribution in commits or PRs" in text


def test_copilot_instructions_point_to_ai_md() -> None:
    text = (REPO / ".github" / "copilot-instructions.md").read_text(encoding="utf-8")
    assert "[`AI.md`](../AI.md)" in text
    assert "No AI attribution in commits or PRs." in text
