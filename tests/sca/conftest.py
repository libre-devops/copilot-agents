"""Fixtures for the Security Copilot tooling tests. Each test works on its own copy of the fixture
repository in tests/sca/fixtures/repo: one fake agent and two fake datasets."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sca_helpers import FIXTURE, load_profile  # noqa: E402


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    shutil.copytree(FIXTURE, root)
    return root


@pytest.fixture
def profile(repo: Path) -> dict:
    """Every dataset on, backend order defender then sentinel, privileged accounts as values."""
    return load_profile(repo, "default")


@pytest.fixture
def lab(repo: Path) -> dict:
    """Sign-ins off, a cadence, sentinel first, privileged accounts from a watchlist."""
    return load_profile(repo, "lab")
