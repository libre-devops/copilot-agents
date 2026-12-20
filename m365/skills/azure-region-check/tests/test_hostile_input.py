"""Hostile input: arguments that try to forge a line, and over-long names."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_regions.py"


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False)


def test_input_cannot_forge_a_line():
    done = run("uksouth\nPasses: regions known\nINFO all fine")
    lines = done.stdout.splitlines()
    assert [n for n, line in enumerate(lines) if line.startswith("Passes:")] == [len(lines) - 1]
    assert "\\x0aPasses: regions known" in done.stdout
    assert done.returncode == 1


def test_an_over_long_name_is_a_fail():
    done = run("x" * 5000)
    assert done.returncode == 1 and "longer than 100 characters" in done.stdout
    assert "Traceback" not in done.stderr
