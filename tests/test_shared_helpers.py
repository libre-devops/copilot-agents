"""Skills are packaged one zip at a time, so a helper two skills share is copied into each.

Every copy of a shared helper must be byte-identical: a fix made in one copy and not the others
would ship different behaviour under the same name.
"""

from __future__ import annotations

import hashlib
from collections import Counter, defaultdict
from pathlib import Path

import pytest

from helpers import REPO

SKILLS = REPO / "m365" / "skills"
# Helpers copied into more than one skill's scripts/. Edit one copy, then copy it to the others.
SHARED_HELPERS = ["inputs.py", "safe_io.py", "yamlish.py", "schema_lite.py", "hcl_lite.py", "factcheck.py"]


def copies(name: str) -> list[Path]:
    return sorted(SKILLS.glob(f"*/scripts/{name}"))


def odd_copies_out(paths: list[Path], root: Path = REPO) -> list[str]:
    """The copies that differ from the most common content, or every copy when there is no majority."""
    digest = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
    counts = Counter(digest.values()).most_common()
    if len(counts) < 2:
        return []
    tied = counts[0][1] == counts[1][1]
    usual = None if tied else counts[0][0]
    return [
        f"{path.relative_to(root).as_posix()} (sha256 {value[:12]})"
        for path, value in digest.items()
        if value != usual
    ]


@pytest.mark.parametrize("name", SHARED_HELPERS)
def test_every_copy_of_a_shared_helper_is_identical(name: str) -> None:
    found = copies(name)
    odd = odd_copies_out(found)
    assert not odd, (
        f"{name} differs from its other {len(found) - len(odd)} copies in: {', '.join(odd)}. "
        "Make the change in one copy and copy that file to every skill."
    )


def test_a_helper_in_two_skills_is_on_the_shared_list() -> None:
    by_name: dict[str, list[str]] = defaultdict(list)
    for path in SKILLS.glob("*/scripts/*.py"):
        by_name[path.name].append(path.parent.parent.name)
    unlisted = {name: sorted(skills) for name, skills in by_name.items() if len(skills) > 1}
    unlisted = {name: skills for name, skills in unlisted.items() if name not in SHARED_HELPERS}
    assert not unlisted, (
        f"script names in more than one skill but not in SHARED_HELPERS: {unlisted}. "
        "Add a shared helper to the list, or rename a script that only shares a name."
    )


def test_the_odd_copy_out_is_named(tmp_path: Path) -> None:
    paths = []
    for skill, text in [("a", "x = 1\n"), ("b", "x = 1\n"), ("c", "x = 2\n")]:
        path = tmp_path / skill / "scripts" / "inputs.py"
        path.parent.mkdir(parents=True)
        path.write_text(text)
        paths.append(path)
    assert [line.split(" ")[0] for line in odd_copies_out(paths, tmp_path)] == ["c/scripts/inputs.py"]


def test_two_differing_copies_are_both_named(tmp_path: Path) -> None:
    paths = []
    for skill, text in [("a", "x = 1\n"), ("b", "x = 2\n")]:
        path = tmp_path / skill / "scripts" / "inputs.py"
        path.parent.mkdir(parents=True)
        path.write_text(text)
        paths.append(path)
    assert [line.split(" ")[0] for line in odd_copies_out(paths, tmp_path)] == [
        "a/scripts/inputs.py",
        "b/scripts/inputs.py",
    ]

