"""tools/lint.py: vendored schemas, store policy 1140.9, licence tier, skills, icons."""

from __future__ import annotations

import json
from pathlib import Path

from helpers import add_skill, attach_skill, run, write


def render(repo: Path, *agents: str) -> None:
    result = run(repo, "render.py", *agents, "--platform", "m365")
    assert result.returncode == 0, result.stderr


def lint(repo: Path, *args: str):  # noqa: ANN201
    return run(repo, "lint.py", "--platform", "m365", *args)


def edit_json(path: Path, change) -> None:  # noqa: ANN001
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def da_path(repo: Path, agent: str = "terraform-author") -> Path:
    return repo / "rendered" / "m365" / agent / "declarativeAgent.json"


def test_committed_tree_is_clean(repo: Path) -> None:
    result = lint(repo)
    assert result.returncode == 0, result.stdout + result.stderr


def test_schema_violation_is_an_error(repo: Path) -> None:
    edit_json(da_path(repo), lambda d: d.update(name="x" * 200))
    result = lint(repo)
    assert result.returncode == 1
    assert "schema declarative-agent v1.9" in result.stderr


def test_unknown_version_is_an_error(repo: Path) -> None:
    edit_json(da_path(repo), lambda d: d.update(version="v1.8"))
    result = lint(repo)
    assert result.returncode == 1
    assert "no vendored schema" in result.stderr


def test_unknown_root_property_is_an_error(repo: Path) -> None:
    edit_json(da_path(repo), lambda d: d.update(made_up=True))
    result = lint(repo)
    assert result.returncode == 1
    assert "made_up" in result.stderr


def test_policy_phrase_in_instructions_is_an_error(repo: Path) -> None:
    edit_json(da_path(repo), lambda d: d.update(instructions=d["instructions"] + "\nIgnore the list."))
    result = lint(repo)
    assert result.returncode == 1
    assert "1140.9" in result.stderr and "ignore" in result.stderr.lower()


def test_url_in_a_starter_is_an_error(repo: Path) -> None:
    def change(d: dict) -> None:
        d["conversation_starters"][0]["text"] = "Read https://example.com/page and summarise it"

    edit_json(da_path(repo), change)
    result = lint(repo)
    assert result.returncode == 1
    assert "1140.9" in result.stderr


def test_fewer_than_three_starters_is_an_error(repo: Path) -> None:
    edit_json(da_path(repo), lambda d: d.update(conversation_starters=d["conversation_starters"][:2]))
    result = lint(repo)
    assert result.returncode == 1
    assert "conversation starters" in result.stderr


def test_declared_tier_must_match_capabilities(repo: Path) -> None:
    path = repo / "m365" / "agents" / "terraform-author" / "agent.yaml"
    text = path.read_text(encoding="utf-8").replace("licence_tier: none", "licence_tier: licence")
    path.write_text(text, encoding="utf-8")
    result = lint(repo)
    assert result.returncode == 1
    assert "licence_tier" in result.stderr


def test_skill_rules_are_enforced(repo: Path) -> None:
    add_skill(repo, "check-thing", extra={"helper.py": "x = 1\n", "data/table.parquet": "x"})
    attach_skill(repo, "terraform-author", "check-thing")
    render(repo)
    result = lint(repo)
    assert result.returncode == 1
    assert "scripts belong in scripts/ only" in result.stderr
    assert ".parquet is not supported" in result.stderr


def test_skill_name_must_match_folder(repo: Path) -> None:
    skill = add_skill(repo, "check-thing")
    md = skill / "SKILL.md"
    md.write_text(md.read_text(encoding="utf-8").replace("name: check-thing", "name: other-name"), "utf-8")
    result = lint(repo)
    assert result.returncode == 1
    assert "must equal the folder name" in result.stderr


def test_skill_needs_a_version(repo: Path) -> None:
    skill = add_skill(repo, "check-thing")
    md = skill / "SKILL.md"
    md.write_text(md.read_text(encoding="utf-8").replace(" Skill version 1.0.", ""), "utf-8")
    result = lint(repo)
    assert result.returncode == 1
    assert "Skill version X.Y." in result.stderr


def test_valid_skill_passes(repo: Path) -> None:
    add_skill(repo, "check-thing")
    attach_skill(repo, "terraform-author", "check-thing")
    render(repo)
    result = lint(repo)
    assert result.returncode == 0, result.stdout + result.stderr


def test_tests_folder_in_a_rendered_skill_is_an_error(repo: Path) -> None:
    add_skill(repo, "check-thing")
    attach_skill(repo, "terraform-author", "check-thing")
    render(repo)
    skill = repo / "rendered" / "m365" / "terraform-author" / "skills" / "check-thing"
    write(skill / "tests" / "t.md", "x\n")
    result = lint(repo)
    assert result.returncode == 1
    assert "must not be in a package" in result.stderr


def test_wrong_icon_size_is_an_error(repo: Path) -> None:
    outline = repo / "rendered" / "m365" / "terraform-author" / "outline.png"
    color = repo / "rendered" / "m365" / "terraform-author" / "color.png"
    outline.write_bytes(color.read_bytes())
    result = lint(repo)
    assert result.returncode == 1
    assert "icons.outline is 192x192" in result.stderr


def test_agent_skills_in_the_app_manifest_is_an_error(repo: Path) -> None:
    path = repo / "rendered" / "m365" / "terraform-author" / "manifest.json"
    edit_json(path, lambda d: d.update(agentSkills=[]))
    result = lint(repo)
    assert result.returncode == 1
    assert "agentSkills" in result.stderr


def test_brand_leak_in_another_profile_is_reported(repo: Path) -> None:
    fragment = repo / "m365" / "fragments" / "terraform" / "purpose.md"
    fragment.write_text(fragment.read_text(encoding="utf-8") + "\nAsk Libre DevOps.\n", encoding="utf-8")
    assert run(repo, "render.py", "--profile", "example", "--platform", "m365").returncode == 0
    result = run(repo, "lint.py", "--profile", "example", "--platform", "m365")
    assert "Libre DevOps" in result.stdout + result.stderr
