"""tools/render.py: composition, skills, licence tier, editions, the drift gate."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest

import common
from helpers import REPO, add_skill, agent_yaml, attach_skill, make_basic, run, write

DA_SCHEMA = common.SCHEMA_FILES[("declarative-agent", "v1.9")]
APP_SCHEMA = common.SCHEMA_FILES[("app-manifest", "1.31")]


def rendered_agents(root: Path) -> list[Path]:
    base = root / "rendered" / "m365"
    return sorted(p for p in base.glob("*/*") if (p / "declarativeAgent.json").is_file())


def test_committed_render_is_current(repo: Path) -> None:
    result = run(repo, "render.py", "--check", "--platform", "m365")
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("agent", [f"{p.parent.name}/{p.name}" for p in rendered_agents(REPO)])
def test_committed_manifests_pass_vendored_schemas(agent: str) -> None:
    folder = REPO / "rendered" / "m365" / agent
    da = json.loads((folder / "declarativeAgent.json").read_text(encoding="utf-8"))
    app = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    assert da["version"] == common.DA_VERSION
    assert app["manifestVersion"] == common.APP_MANIFEST_VERSION
    assert common.schema_errors(DA_SCHEMA, da) == []
    assert common.schema_errors(APP_SCHEMA, app) == []


def test_skill_is_copied_listed_and_valid(repo: Path) -> None:
    add_skill(repo, "check-thing", version="1.2")
    attach_skill(repo, "terraform-author", "check-thing")
    result = run(repo, "render.py", "--platform", "m365")
    assert result.returncode == 0, result.stderr

    out = repo / "rendered" / "m365" / "premium" / "terraform-author"
    da = json.loads((out / "declarativeAgent.json").read_text(encoding="utf-8"))
    assert da["agent_skills"] == [{"folder": "./skills/check-thing"}]
    assert common.schema_errors(DA_SCHEMA, da) == []

    skill = out / "skills" / "check-thing"
    assert (skill / "SKILL.md").is_file()
    assert (skill / "scripts" / "check.py").is_file()
    assert (skill / "references" / "notes.md").is_file()
    assert not (skill / "tests").exists(), "tests/ must never reach a package"

    guide = (out / "BUILD-GUIDE.md").read_text(encoding="utf-8")
    assert "## 5. Skills" in guide
    assert "dist/default/m365/skills/check-thing-1.2.zip" in guide

    inventory = json.loads((repo / "rendered" / "m365" / "inventory.json").read_text(encoding="utf-8"))
    assert inventory["agents"]["terraform-author"]["skills"] == ["check-thing"]
    assert inventory["declarative_agent_version"] == common.DA_VERSION


def test_missing_skill_fails(repo: Path) -> None:
    attach_skill(repo, "terraform-author", "no-such-skill")
    result = run(repo, "render.py", "--platform", "m365")
    assert result.returncode != 0
    assert "no-such-skill" in result.stderr


def test_licence_tier_is_recorded(repo: Path) -> None:
    result = run(repo, "render.py", "--platform", "m365")
    assert result.returncode == 0, result.stderr
    inventory = json.loads((repo / "rendered" / "m365" / "inventory.json").read_text(encoding="utf-8"))
    for entry in inventory["agents"].values():
        assert entry["licence_tier"] in common.TIERS
    out = repo / "rendered" / "m365" / "premium" / "terraform-author"
    guide = (out / "BUILD-GUIDE.md").read_text(encoding="utf-8")
    assert "Licence tier" in guide or "licence tier" in guide


def test_check_catches_an_edited_fragment(repo: Path) -> None:
    fragment = repo / "m365" / "fragments" / "terraform" / "purpose.md"
    fragment.write_text(fragment.read_text(encoding="utf-8") + "\nOne more line.\n", encoding="utf-8")
    result = run(repo, "render.py", "--check", "--platform", "m365")
    assert result.returncode == 1
    assert "terraform-author" in result.stderr


def test_check_catches_a_stale_agent_folder(repo: Path) -> None:
    write(repo / "rendered" / "m365" / "premium" / "ghost-agent" / "declarativeAgent.json", "{}\n")
    result = run(repo, "render.py", "--check", "--platform", "m365")
    assert result.returncode == 1
    assert "ghost-agent" in result.stderr


def test_full_render_removes_a_stale_agent_folder(repo: Path) -> None:
    write(repo / "rendered" / "m365" / "premium" / "ghost-agent" / "declarativeAgent.json", "{}\n")
    assert run(repo, "render.py", "--platform", "m365").returncode == 0
    assert not (repo / "rendered" / "m365" / "premium" / "ghost-agent").exists()


def test_dash_in_a_fragment_fails(repo: Path) -> None:
    fragment = repo / "m365" / "fragments" / "terraform" / "purpose.md"
    fragment.write_text(fragment.read_text(encoding="utf-8") + "\nThis \u2014 that.\n", encoding="utf-8")
    result = run(repo, "render.py", "terraform-author", "--platform", "m365")
    assert result.returncode != 0
    assert "dash" in result.stderr


def test_agent_yaml_is_checked_against_its_schema(repo: Path) -> None:
    path = repo / "m365" / "premium" / "agents" / "terraform-author" / "agent.yaml"
    path.write_text(path.read_text(encoding="utf-8") + "\nnot_a_field: true\n", encoding="utf-8")
    result = run(repo, "render.py", "terraform-author", "--platform", "m365")
    assert result.returncode != 0
    assert "m365-agent.schema.json" in result.stderr


def test_other_profiles_render_into_build(repo: Path) -> None:
    result = run(repo, "render.py", "--profile", "example", "--platform", "m365")
    assert result.returncode == 0, result.stderr
    out = repo / "build" / "example" / "m365" / "premium" / "terraform-author" / "declarativeAgent.json"
    da = json.loads(out.read_text(encoding="utf-8"))
    assert "Example Org" in json.dumps(da)
    assert common.schema_errors(DA_SCHEMA, da) == []


def test_check_refuses_another_profile(repo: Path) -> None:
    result = run(repo, "render.py", "--check", "--profile", "example")
    assert result.returncode == 2


# ------------------------------------------------------------------------------------------ editions

def test_every_agent_is_in_an_edition_and_keeps_its_app_id(repo: Path) -> None:
    result = run(repo, "render.py", "--platform", "m365")
    assert result.returncode == 0, result.stderr
    profile = common.load_profile("default")
    inventory = json.loads((repo / "rendered" / "m365" / "inventory.json").read_text("utf-8"))
    for agent_id, edition in common.m365_agents().items():
        assert inventory["agents"][agent_id]["edition"] == edition
        out = repo / "rendered" / "m365" / edition / agent_id
        app = json.loads((out / "manifest.json").read_text("utf-8"))
        pinned = profile["app_ids"].get(agent_id)
        derived = str(uuid.uuid5(uuid.UUID(profile["app_id_namespace"]), agent_id))
        assert app["id"] == (pinned or derived), "the edition folder must not change an app id"


def test_one_name_is_the_short_name(repo: Path) -> None:
    out = repo / "rendered" / "m365" / "premium" / "terraform-author"
    assert run(repo, "render.py", "--platform", "m365").returncode == 0
    da = json.loads((out / "declarativeAgent.json").read_text("utf-8"))
    app = json.loads((out / "manifest.json").read_text("utf-8"))
    assert app["name"]["short"] == da["name"]


def test_name_over_thirty_characters_fails(repo: Path) -> None:
    path = agent_yaml(repo, "terraform-author")
    text = path.read_text("utf-8").replace(
        'name: "{{brand_short}} Terraform Author"', 'name: "{{brand_short}} Terraform Module Author Plus"'
    )
    path.write_text(text, "utf-8")
    result = run(repo, "render.py", "terraform-author", "--platform", "m365")
    assert result.returncode == 1
    assert "the limit is 30" in result.stderr


def test_basic_agent_renders_into_its_edition(repo: Path) -> None:
    agent = make_basic(repo)
    result = run(repo, "render.py", "--platform", "m365")
    assert result.returncode == 0, result.stderr
    out = repo / "rendered" / "m365" / "basic" / agent
    assert (out / "declarativeAgent.json").is_file()
    assert "Edition: **basic**" in (out / "BUILD-GUIDE.md").read_text("utf-8")
    assert not (repo / "rendered" / "m365" / "premium" / agent).exists()


def test_skills_in_a_basic_agent_fail(repo: Path) -> None:
    agent = make_basic(repo)
    add_skill(repo, "check-thing")
    attach_skill(repo, agent, "check-thing", edition="basic")
    result = run(repo, "render.py", agent, "--platform", "m365")
    assert result.returncode == 1
    assert "skills in a Basic agent are not supported yet" in result.stderr


def test_an_id_in_both_editions_fails(repo: Path) -> None:
    make_basic(repo, "powershell-author", "powershell-author")
    result = run(repo, "render.py", "--platform", "m365")
    assert result.returncode != 0
    assert "powershell-author-basic" in result.stderr


def test_check_catches_an_agent_rendered_in_the_wrong_edition(repo: Path) -> None:
    write(repo / "rendered" / "m365" / "basic" / "terraform-author" / "declarativeAgent.json", "{}\n")
    result = run(repo, "render.py", "--check", "--platform", "m365")
    assert result.returncode == 1
    assert "basic/terraform-author" in result.stderr


def test_full_render_removes_the_old_flat_layout(repo: Path) -> None:
    write(repo / "rendered" / "m365" / "terraform-author" / "declarativeAgent.json", "{}\n")
    assert run(repo, "render.py", "--platform", "m365").returncode == 0
    assert not (repo / "rendered" / "m365" / "terraform-author").exists()
