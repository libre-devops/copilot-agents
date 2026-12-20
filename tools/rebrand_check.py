#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Rebrand a scratch copy of the repository with fixed values, then run the gate on it.

The copy holds every file git tracks or would track, so uncommitted work is checked too. The
rebrand itself refuses values that would change how the ldo CLI is installed or run. After it, the
copy must render, match its own render, lint clean, and render the Security Copilot half in test
mode (the layout `ldo copilot test` reads). Python only, so it runs the same on every platform.

Usage:
    uv run tools/rebrand_check.py

Exit codes: 0 clean, otherwise the exit code of the step that failed.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

VALUES = [
    "--org", "Acme Corp", "--slug", "acme-corp", "--domain", "acme.example", "--short", "ACME",
    "--infix", "acm", "--prefix", "AcmeCorp", "--product", "Security Agents", "--author", "Acme Corp",
    "--email", "security@acme.example",
]


def source_files() -> list[str]:
    """Tracked files plus new ones git would track. A deleted but unstaged file is skipped."""
    out = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT, capture_output=True, check=True
    ).stdout.decode("utf-8")
    return [name for name in out.split("\0") if name and (ROOT / name).is_file()]


def step(command: list[str], cwd: Path, extra: dict[str, str] | None = None) -> None:
    # Without this script's own VIRTUAL_ENV, so `uv run --project` uses the project environment.
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"} | (extra or {})
    print(f"$ {' '.join(command)}", flush=True)
    result = subprocess.run(command, cwd=cwd, env=env, check=False)
    if result.returncode != 0:
        print(f"\nrebrand check FAILED at: {' '.join(command)}", file=sys.stderr)
        raise SystemExit(result.returncode)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="rebrand-check-", ignore_cleanup_errors=True) as tmp:
        scratch = Path(tmp)
        for name in source_files():
            target = scratch / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, target)
        step(["git", "init", "-q"], scratch)

        uv = ["uv", "run", "--project", str(ROOT)]
        step([*uv, "tools/rebrand.py", "--force", "--no-render", *VALUES], scratch)
        step([*uv, "tools/render.py"], scratch)
        step([*uv, "tools/render.py", "--check"], scratch)
        step([*uv, "tools/lint.py"], scratch)
        if (scratch / "tools" / "ai_instructions.py").is_file():
            step([*uv, "tools/ai_instructions.py", "--check"], scratch)
        if (scratch / "tools" / "sca").is_dir():
            command = [*uv, "python", "-m", "sca", "render", "--profile", "default", "--test"]
            step(command, scratch, {"PYTHONPATH": "tools"})
    print("rebrand check passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
