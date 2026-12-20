"""Shared fixtures. Every test that writes works on a scratch copy of the repository, never on it."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from helpers import REPO  # noqa: E402 (needs the path above)

SKIP = {".git", ".venv", "dist", "build", ".cache", ".pytest_cache", ".ruff_cache", "__pycache__"}


def _source_files() -> list[str]:
    """Tracked files plus new ones git would track, so uncommitted work is tested too."""
    try:
        out = subprocess.run(
            ["git", "ls-files", "-co", "--exclude-standard", "-z"],
            cwd=REPO, capture_output=True, check=True,
        ).stdout.decode()
        return [f for f in out.split("\0") if f and (REPO / f).is_file()]
    except (OSError, subprocess.CalledProcessError):
        return [
            p.relative_to(REPO).as_posix()
            for p in REPO.rglob("*")
            if p.is_file() and not set(p.relative_to(REPO).parts) & SKIP
        ]


@pytest.fixture(scope="session")
def pristine(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("pristine") / "repo"
    for name in _source_files():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / name, target)
    return root


@pytest.fixture
def repo(pristine: Path, tmp_path: Path) -> Path:
    """A fresh writable copy of the repository for one test."""
    root = tmp_path / "repo"
    shutil.copytree(pristine, root, symlinks=True)
    return root

