"""Security Copilot tooling: render, lint and package the agents in security-copilot/agents/ and the
promptbooks in security-copilot/promptbooks/, with the logical dataset mechanism (datasets/) and the
KQL test mode.

Imported by tools/render.py, tools/lint.py and tools/package.py, which run as scripts from tools/:

    import sca
    entries = sca.render(profile, ROOT, ROOT / "rendered" / "security-copilot")
    errors, warnings = sca.lint(profile, ROOT, ROOT / "rendered" / "security-copilot")
    paths = sca.package(profile, ROOT, ROOT / "rendered" / "security-copilot", ROOT / "dist" / "default")

`profile` is the loaded profile dict with its `id` set. `render` writes exactly into
`out_dir/<id>/`; `lint` and `package` read rendered agents from `rendered_dir` or its
`security-copilot` child; `package` writes into `dist_dir` when it is named `security-copilot`,
else into `dist_dir/security-copilot`. Every function raises `sca.ScaError` (also exported as
`RenderError`) for a source that cannot ship. Command line: `python -m sca --help` with `tools` on
PYTHONPATH (the recipes in security-copilot.just do this).
"""

from __future__ import annotations

from pathlib import Path

from .common import DEFAULT_PROFILE, PLATFORM, ScaError, profile_view
from .linting import lint as _lint
from .packaging import package_agents
from .promptbooks import build_promptbooks, lint_promptbooks, package_promptbooks, write_promptbooks
from .rendering import render_agents

RenderError = ScaError

__all__ = ["RenderError", "ScaError", "lint", "output_dir", "package", "render", "test_dir"]


def output_dir(profile_id: str, root: Path) -> Path:
    """Where `render` writes for a profile: rendered/security-copilot for the default profile,
    build/<profile>/security-copilot otherwise."""
    root = Path(root)
    if profile_id == DEFAULT_PROFILE:
        return root / "rendered" / PLATFORM
    return root / "build" / profile_id / PLATFORM


def test_dir(profile_id: str, root: Path) -> Path:
    """Where `render(..., test_mode=True)` writes: build/test/<profile>."""
    return Path(root) / "build" / "test" / profile_id


def render(
    profile: dict,
    root: Path,
    out_dir: Path,
    *,
    agents: list[str] | None = None,
    test_mode: bool = False,
) -> list[dict]:
    """Render every agent (or `agents`) into `out_dir/<id>/`: AgentManifest.yaml and BUILD-GUIDE.md.

    In test mode `out_dir` is build/test/<profile>: each KQL skill becomes `<id>/<SkillName>.kql`
    with `{{dataset:X}}` and `{{list:X}}` as plain tables, plus `<id>/tables.json` of canonical
    tables, and every dataset adapter goes to `datasets/<name>.<backend>.kql` with its own
    `tables.json`. Returns one inventory entry per agent (`status` is `rendered` or `skipped`).

    A whole render also writes every promptbook to `out_dir/promptbooks/<id>.md`, with one entry each
    (`kind: promptbook`). Naming agents, or test mode, leaves the promptbooks alone.

    Everything is built before anything is written, so an error leaves `out_dir` as it was. A whole
    render then removes whatever else is in `out_dir`, except the caller's inventory.json.
    """
    view = profile_view(profile)
    with_books = not agents and not test_mode
    books = build_promptbooks(Path(root), view) if with_books else []
    entries = render_agents(view, Path(root), Path(out_dir), agents=agents, test_mode=test_mode)
    if with_books:
        entries += write_promptbooks(books, Path(root), Path(out_dir), view["id"])
    return entries


def lint(profile: dict, root: Path, rendered_dir: Path) -> tuple[list[str], list[str]]:
    """Repo rules for the Security Copilot half: (errors, warnings)."""
    errors, warnings = _lint(profile, Path(root), Path(rendered_dir))
    try:
        view = profile_view(profile)
    except ScaError:
        return errors, warnings  # already reported
    return errors + lint_promptbooks(Path(root), view, Path(rendered_dir)), warnings


def package(profile: dict, root: Path, rendered_dir: Path, dist_dir: Path) -> list[Path]:
    """Write `<id>-<version>.yaml` and `<id>-<version>-store.zip` for every rendered agent into
    `dist_dir/security-copilot/` (or `dist_dir` itself when it is that folder), and each promptbook's
    guide into `promptbooks/` there. The folder is rebuilt from scratch. SHA256SUMS is the caller's."""
    view = profile_view(profile)
    paths = package_agents(view["id"], Path(root), Path(rendered_dir), Path(dist_dir))
    return paths + package_promptbooks(Path(root), view, Path(rendered_dir), Path(dist_dir))
