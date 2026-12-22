"""The hand-off to tools/sca/: render, lint and package call it with the agreed arguments."""

from __future__ import annotations

import json
from pathlib import Path

from helpers import remove_sca, run, write

FAKE_SCA = '''
"""A stand-in for tools/sca/ that records each call and writes a marker file."""
import json
import shutil
from pathlib import Path

LOG = Path(__file__).resolve().parents[2] / "sca-calls.jsonl"


def _log(name, **kw):
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"call": name, **kw}) + "\\n")


class ScaError(Exception):
    pass


def render(profile, root, out_dir, *, agents=None, test_mode=False):
    _log("render", profile=profile["id"], out=str(out_dir), agents=agents, test_mode=test_mode)
    if (Path(root) / "sca-fail").exists():
        raise ScaError("agents/fake-agent: a source that cannot ship")
    # Like the real renderer: only once nothing can fail, a whole render clears what was there.
    if not agents:
        shutil.rmtree(out_dir, ignore_errors=True)
    out = Path(out_dir) / "fake-agent"
    out.mkdir(parents=True, exist_ok=True)
    (out / "fake-agent.yaml").write_text("Descriptor: {}\\n", encoding="utf-8")
    # Like the real renderer: a folder outside the repository is recorded as an absolute path.
    try:
        where = out.resolve().relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        where = out.as_posix()
    return [{"id": "fake-agent", "skills": 1, "dir": where}]


def lint(profile, root, rendered_dir):
    _log("lint", profile=profile["id"], rendered=str(rendered_dir))
    return [], ["a warning from the fake"]


def package(profile, root, rendered_dir, dist_dir):
    _log("package", profile=profile["id"], rendered=str(rendered_dir), dist=str(dist_dir))
    dist = Path(dist_dir)
    dist.mkdir(parents=True, exist_ok=True)
    target = dist / "fake-agent-1.0.0.yaml"
    target.write_text("Descriptor: {}\\n", encoding="utf-8")
    return [target]
'''


def install_fake(repo: Path) -> Path:
    remove_sca(repo)
    write(repo / "tools" / "sca" / "__init__.py", FAKE_SCA)
    return repo / "sca-calls.jsonl"


def calls(log: Path) -> list[dict]:
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


def test_render_lint_package_call_sca(repo: Path) -> None:
    log = install_fake(repo)
    assert run(repo, "render.py").returncode == 0
    lint = run(repo, "lint.py")
    assert lint.returncode == 0, lint.stderr
    assert "a warning from the fake" in lint.stderr + lint.stdout
    assert run(repo, "package.py").returncode == 0

    made = calls(log)
    assert [c["call"] for c in made] == ["render", "lint", "package"]
    render, lint_call, package = made
    assert render["out"].endswith("rendered/security-copilot") and render["test_mode"] is False
    assert render["agents"] is None
    assert lint_call["rendered"].endswith("rendered/security-copilot")
    assert package["dist"].endswith("dist/default/security-copilot")

    inventory = json.loads((repo / "rendered" / "security-copilot" / "inventory.json").read_text("utf-8"))
    assert "fake-agent" in inventory["agents"]
    sums = (repo / "dist" / "default" / "SHA256SUMS").read_text(encoding="utf-8")
    assert "security-copilot/fake-agent-1.0.0.yaml" in sums


def test_check_compares_a_fresh_security_copilot_render(repo: Path) -> None:
    install_fake(repo)
    assert run(repo, "render.py").returncode == 0
    assert run(repo, "render.py", "--check").returncode == 0
    (repo / "rendered" / "security-copilot" / "fake-agent" / "fake-agent.yaml").write_text("x\n", "utf-8")
    result = run(repo, "render.py", "--check")
    assert result.returncode == 1
    assert "fake-agent" in result.stderr


def test_test_mode_writes_under_build_test(repo: Path) -> None:
    log = install_fake(repo)
    assert run(repo, "render.py", "--test-mode").returncode == 0
    (render,) = calls(log)
    assert render["test_mode"] is True
    assert render["out"].endswith("build/test/default")


def test_other_profiles_render_security_copilot_into_build(repo: Path) -> None:
    log = install_fake(repo)
    assert run(repo, "render.py", "--profile", "example", "--platform", "security-copilot").returncode == 0
    (render,) = calls(log)
    assert render["out"].endswith("build/example/security-copilot")


def test_missing_tooling_is_skipped_plainly(repo: Path) -> None:
    remove_sca(repo)
    result = run(repo, "render.py")
    assert result.returncode == 0
    assert "Security Copilot tooling not present" in result.stdout


def test_sca_error_is_reported_plainly(repo: Path) -> None:
    install_fake(repo)
    (repo / "sca-fail").write_text("", encoding="utf-8")
    result = run(repo, "render.py")
    assert result.returncode == 1
    assert "ERROR security-copilot: agents/fake-agent: a source that cannot ship" in result.stderr
    assert "Traceback" not in result.stderr


def snapshot(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_a_failed_render_keeps_the_last_output(repo: Path) -> None:
    """A typo in one agent used to delete the whole rendered/security-copilot/ folder."""
    rendered = repo / "rendered" / "security-copilot"
    before = snapshot(rendered)
    agent = repo / "security-copilot" / "agents" / "shift-handover" / "agent.yaml"
    agent.write_text(agent.read_text("utf-8").replace("\nversion: ", "\nversion: not-"), encoding="utf-8")
    result = run(repo, "render.py", "--platform", "security-copilot")
    assert result.returncode == 1 and "version must be a semantic version" in result.stderr
    assert before and snapshot(rendered) == before


def test_rendering_one_agent_keeps_the_rest_of_the_inventory(repo: Path) -> None:
    rendered = repo / "rendered" / "security-copilot"
    before = snapshot(rendered)
    result = run(repo, "render.py", "detection-triage")
    assert result.returncode == 0, result.stderr
    assert snapshot(rendered) == before
    inventory = json.loads(before["inventory.json"])
    assert len(inventory["agents"]) > 1 and inventory["promptbooks"]


def test_a_whole_render_clears_what_it_no_longer_writes(repo: Path) -> None:
    rendered = repo / "rendered" / "security-copilot"
    before = snapshot(rendered)
    write(rendered / "gone-agent" / "BUILD-GUIDE.md", "left over\n")
    write(rendered / "stray.md", "left over\n")
    assert run(repo, "render.py", "--platform", "security-copilot").returncode == 0
    assert snapshot(rendered) == before


def test_packaging_one_platform_keeps_the_other_and_the_checksums(repo: Path) -> None:
    assert run(repo, "package.py").returncode == 0
    dist = repo / "dist" / "default"
    before = snapshot(dist)
    write(dist / "security-copilot" / "old-agent-0.9.0.yaml", "left over\n")
    result = run(repo, "package.py", "--platform", "security-copilot")
    assert result.returncode == 0, result.stderr
    assert snapshot(dist) == before
    assert any(name.startswith("m365/") for name in before)
    assert any(name.startswith("security-copilot/promptbooks/") for name in before)


def test_packaging_before_a_render_is_an_error(repo: Path) -> None:
    result = run(repo, "package.py", "--profile", "example", "--platform", "security-copilot")
    assert result.returncode == 2
    assert "nothing rendered in build/example/security-copilot" in result.stderr


def test_the_recipes_use_the_shared_tools() -> None:
    """`just sca-render` and `just render` must stay one path, or their output drifts apart."""
    text = (Path(__file__).resolve().parents[1] / "security-copilot.just").read_text(encoding="utf-8")
    for tool in ("render", "lint", "package"):
        assert f"uv run tools/{tool}.py --profile {{{{profile}}}} --platform security-copilot" in text
        assert f"{{{{sca_python}}}} {tool}" not in text
