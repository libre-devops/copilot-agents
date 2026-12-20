#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# ///
"""Print the CHANGELOG.md section for one version, for the release notes.

Fails when the version has no section, when the section is still marked Unreleased, or when
pyproject.toml carries a different version: a tag must match what the repository says it is.

Usage:
    uv run tools/release_notes.py 1.0.0
    uv run tools/release_notes.py v1.0.0 > notes.md

Exit codes: 0 printed, 1 a check failed, 2 usage.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEADING = re.compile(r"^## \[(?P<version>[^\]]+)\](?P<rest>.*)$")


def section(changelog: str, version: str) -> tuple[str, str] | None:
    """(heading rest, body) for a version, or None."""
    lines = changelog.splitlines()
    for index, line in enumerate(lines):
        match = HEADING.match(line)
        if match and match.group("version") == version:
            body = []
            for following in lines[index + 1 :]:
                if HEADING.match(following) or following.startswith("[") and "]: http" in following:
                    break
                body.append(following)
            return match.group("rest").strip(), "\n".join(body).strip() + "\n"
    return None


def project_version() -> str | None:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'^version = "([^"]+)"', text, flags=re.M)
    return match.group(1) if match else None


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: release_notes.py VERSION", file=sys.stderr)
        return 2
    version = argv[0].removeprefix("v")
    found = section((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), version)
    if found is None:
        print(f"CHANGELOG.md has no section for {version}", file=sys.stderr)
        return 1
    rest, body = found
    if "unreleased" in rest.lower():
        print(f"CHANGELOG.md still marks {version} as Unreleased: date it before tagging", file=sys.stderr)
        return 1
    declared = project_version()
    if declared != version:
        print(f"pyproject.toml says {declared}, the tag says {version}", file=sys.stderr)
        return 1
    sys.stdout.write(body)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
