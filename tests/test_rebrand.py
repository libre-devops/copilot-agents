"""tools/rebrand.py on a scratch copy, then the gate. CI runs the same thing."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
import yaml

from helpers import run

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
