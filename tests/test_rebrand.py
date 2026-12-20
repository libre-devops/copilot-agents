"""tools/rebrand.py on a scratch copy, then the gate. CI runs the same thing."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import rebrand
import yaml

from helpers import REPO, run

VALUES = [
    "--org", "Acme Corp", "--slug", "acme-corp", "--domain", "acme.example", "--short", "ACME",
    "--infix", "acm", "--prefix", "AcmeCorp", "--product", "Security Agents", "--author", "Acme Corp",
    "--email", "security@acme.example",
]


@pytest.fixture
def rebranded(repo: Path) -> Path:
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    result = run(repo, "rebrand.py", "--force", "--no-render", *VALUES)
    assert result.returncode == 0, result.stdout + result.stderr
    return repo


def test_dry_run_writes_nothing(repo: Path) -> None:
    before = (repo / "README.md").read_bytes()
    result = run(repo, "rebrand.py", "--dry-run", "--force", *VALUES)
    assert result.returncode == 0, result.stderr
    assert "Dry run" in result.stdout
    assert (repo / "README.md").read_bytes() == before


def test_profiles_get_new_names_and_ids(rebranded: Path) -> None:
    for name in ("default", "azure-soc-accelerator"):
        profile = yaml.safe_load((rebranded / "profiles" / f"{name}.yaml").read_text(encoding="utf-8"))
        assert profile["tokens"]["brand_name"] == "Acme Corp"
        assert profile["tokens"]["cmdlet_prefix"] == "Acme"
        assert profile["app_ids"] == {}
        assert profile["app_id_namespace"] != "a3f7c4e2-8d1b-4f6a-9c5e-2b8d7f1e4a90"
        sc = profile["security_copilot"]
        assert sc["descriptor_prefix"] == "AcmeCorp"
        assert sc["publisher"] == "Acme Corp"
        assert sc["product"] == "Security Agents"
    example = (rebranded / "profiles" / "example.yaml").read_text(encoding="utf-8")
    assert "Example Org" in example


def test_dependencies_keep_their_names(rebranded: Path) -> None:
    profile = (rebranded / "profiles" / "azure-soc-accelerator.yaml").read_text(encoding="utf-8")
    assert "libre-devops/azure-soc-accelerator" in profile
    workflow = rebranded / ".github" / "workflows" / "ci.yml"
    if workflow.is_file():
        assert "libre-devops-helpers" in workflow.read_text(encoding="utf-8")


def test_vendored_files_are_untouched(repo: Path, rebranded: Path) -> None:
    from helpers import REPO

    for path in sorted((REPO / "schema" / "microsoft").glob("*.json")):
        assert (rebranded / "schema" / "microsoft" / path.name).read_bytes() == path.read_bytes()


def test_the_gate_passes_after_a_rebrand(rebranded: Path) -> None:
    rendered = run(rebranded, "render.py")
    assert rendered.returncode == 0, rendered.stderr
    assert run(rebranded, "render.py", "--check").returncode == 0
    lint = run(rebranded, "lint.py")
    assert lint.returncode == 0, lint.stdout + lint.stderr
    out = rebranded / "rendered" / "m365" / "premium" / "terraform-author"
    da = json.loads((out / "declarativeAgent.json").read_text("utf-8"))
    assert "Acme Corp" in json.dumps(da)
    assert "Libre DevOps" not in json.dumps(da)


MAPPING = rebrand.build_mapping({
    "org": "Acme Corp", "slug": "acme-corp", "domain": "acme.example", "short": "ACME", "infix": "acm",
    "prefix": "AcmeCorp", "author": "Acme Corp", "email": "security@acme.example",
})


@pytest.mark.parametrize(
    "line",
    [
        "          LDO: uvx --from libre-devops-helpers==${{ env.LDO_VERSION }} ldo",
        'sca_ldo := env("LDO", "uvx --from libre-devops-helpers==0.17.0 ldo")',
        '#   LDO="uv run --project ../ldo-cli ldo" just sca-test',
        '    {{sca_python}} test --profile {{profile}} --ldo "{{sca_ldo}}" --engine http://127.0.0.1:8080',
        '    p.add_argument("--ldo", default="uvx --from libre-devops-helpers==0.17.0 ldo")',
        '    PYTHONPATH=tools uv run python -m sca test    --profile default --ldo "uvx --from ... ldo"',
        "# The ldo CLI from PyPI (libre-devops-helpers) runs `ldo copilot validate`",
        "with the case's inputs. The `ldo` command comes from PyPI (`LDO` overrides it).",
    ],
)
def test_the_ldo_cli_keeps_its_name(line: str) -> None:
    updated, _ = rebrand.rewrite(line, MAPPING)
    assert updated == line


def test_the_brand_beside_the_cli_still_changes() -> None:
    updated, _ = rebrand.rewrite("LDO Terraform Author, product code ldo", MAPPING)
    assert updated == "ACME Terraform Author, product code acm"


def test_cli_lines_survive_a_real_rebrand(rebranded: Path) -> None:
    for rel in (".github/workflows/ci.yml", "security-copilot.just", "tools/sca/__main__.py"):
        if not (REPO / rel).is_file():
            continue
        original = (REPO / rel).read_text(encoding="utf-8")
        assert rebrand.broken_cli_lines(original, (rebranded / rel).read_text(encoding="utf-8")) == []
    just = (rebranded / "security-copilot.just").read_text(encoding="utf-8")
    assert 'sca_ldo := env("LDO", "uvx --from libre-devops-helpers==0.17.0 ldo")' in just


def test_a_rebrand_that_would_break_the_cli_writes_nothing(repo: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    note = repo / "docs" / "cli-note.md"
    # Split, so this file is not itself a line that rebrand refuses to change.
    note.write_text("Install libre-devops-" + "helpers, then " + "LDO prints its help.\n", encoding="utf-8")
    before = (repo / "README.md").read_bytes()
    result = run(repo, "rebrand.py", "--force", "--no-render", *VALUES)
    assert result.returncode == 1
    assert "would rewrite how the ldo CLI is installed or run" in result.stderr
    assert "docs/cli-note.md" in result.stderr
    assert (repo / "README.md").read_bytes() == before


def test_security_copilot_test_mode_renders_after_a_rebrand(rebranded: Path) -> None:
    if not (rebranded / "tools" / "sca").is_dir():
        pytest.skip("no Security Copilot tooling in this checkout")
    env = {**os.environ, "PYTHONPATH": "tools"}
    result = subprocess.run(
        [sys.executable, "-m", "sca", "render", "--profile", "default", "--test"],
        cwd=rebranded, env=env, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_rebrand_check_is_portable() -> None:
    justfile = (REPO / "justfile").read_text(encoding="utf-8")
    recipe = justfile.split("rebrand-check:\n", 1)[1].split("\n\n", 1)[0]
    assert recipe.strip() == "uv run tools/rebrand_check.py"
    assert "--parents" not in (REPO / "tools" / "rebrand_check.py").read_text(encoding="utf-8")


def test_agents_md_follows_the_rebranded_ai_md(rebranded: Path) -> None:
    import ai_instructions

    text = (rebranded / "AI.md").read_text(encoding="utf-8")
    assert "Libre DevOps" not in text and "Acme Corp" in text
    assert ai_instructions.is_current(rebranded)
