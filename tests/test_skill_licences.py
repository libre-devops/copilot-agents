"""Every skill records where its data came from and names the licences in SKILL.md."""

from __future__ import annotations

from pathlib import Path

import lint
import pytest

from helpers import add_skill, write

FRONT = (
    "---\nname: {name}\n{licence}description: Checks a thing. Skill version 1.0.\n---\n\n"
    "# {name}\n\nRun it.\n"
)


TABLE = "| File | Source | Licence |\n|---|---|---|\n"


def skill(tmp_path: Path, licence: str | None, sources: str | None) -> Path:
    folder = tmp_path / "m365" / "skills" / "check-thing"
    line = f"license: {licence}\n" if licence is not None else ""
    write(folder / "SKILL.md", FRONT.format(name="check-thing", licence=line))
    if sources is not None:
        write(folder / "references" / "sources.md", sources)
    return folder


def test_a_complete_record_has_no_findings(tmp_path: Path) -> None:
    folder = skill(tmp_path, "MIT; data CC BY 4.0, see references/sources.md",
                   "| File | Source | Licence |\n|---|---|---|\n| a.json | azure-docs | CC BY 4.0 |\n")
    assert lint.skill_licence_findings(folder) == []


def test_own_data_needs_only_mit(tmp_path: Path) -> None:
    folder = skill(tmp_path, "MIT", TABLE + "| a.json | ours | MIT |\n")
    assert lint.skill_licence_findings(folder) == []


def test_missing_sources_file_is_reported(tmp_path: Path) -> None:
    findings = lint.skill_licence_findings(skill(tmp_path, "MIT", None))
    assert findings == [
        "references/sources.md is missing: list each data file with its source, licence, date, "
        "sha256 and changes"
    ]


def test_missing_licence_is_reported(tmp_path: Path) -> None:
    findings = lint.skill_licence_findings(skill(tmp_path, None, "ours, MIT\n"))
    assert len(findings) == 1 and "no license" in findings[0]


@pytest.mark.parametrize(("listed", "name"), [("CC-BY-4.0", "CC BY 4.0"), ("MPL 2.0", "MPL 2.0"),
                                              ("Apache 2.0", "Apache 2.0")])
def test_a_data_licence_the_skill_md_does_not_name(tmp_path: Path, listed: str, name: str) -> None:
    findings = lint.skill_licence_findings(skill(tmp_path, "MIT", TABLE + f"| a.json | x | {listed} |\n"))
    assert len(findings) == 1 and f"does not name {name}" in findings[0]


def test_licence_without_mit_is_reported(tmp_path: Path) -> None:
    folder = skill(tmp_path, "CC BY 4.0", TABLE + "| a.json | x | CC BY 4.0 |\n")
    findings = lint.skill_licence_findings(folder)
    assert findings == ["license 'CC BY 4.0' does not name MIT, the licence of the code"]


@pytest.mark.parametrize("as_errors", [False, True])
def test_findings_are_warnings_until_switched_to_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, as_errors: bool
) -> None:
    add_skill(tmp_path, "check-thing", licensed=False)
    monkeypatch.setattr(lint, "SKILLS", tmp_path / "m365" / "skills")
    monkeypatch.setattr(lint, "SKILL_LICENCE_ERRORS", as_errors)
    monkeypatch.setattr(lint, "errors", [])
    monkeypatch.setattr(lint, "warnings", [])
    lint.lint_source_skills()
    found = lint.errors if as_errors else lint.warnings
    assert any("references/sources.md is missing" in m for m in found)


def test_only_the_licence_column_counts(tmp_path: Path) -> None:
    sources = (
        "The defender-docs repository (CC BY 4.0) is gone.\n\n" + TABLE
        + "| a.json | a page | Not confirmed: the page names defender-docs (CC BY 4.0), now gone |\n"
        + "| b.json | a page | [MPL 2.0](https://www.mozilla.org/en-US/MPL/2.0/) |\n"
    )
    findings = lint.skill_licence_findings(skill(tmp_path, "MIT", sources))
    assert len(findings) == 1 and "does not name MPL 2.0," in findings[0]


TABLE_WITH_CHANGES = "| File | Source | Licence | Changes |\n|---|---|---|---|\n"


@pytest.mark.parametrize(
    "changes",
    [
        "Facts in our own words; no text kept",
        "Variable names listed; no text kept",
        "Facts only (paths, names)",
    ],
)
def test_a_row_that_kept_no_text_needs_no_data_licence(tmp_path: Path, changes: str) -> None:
    sources = TABLE_WITH_CHANGES + f"| notes.md | a page | CC BY 4.0 | {changes} |\n"
    folder = skill(tmp_path, "MIT; no extracted data, see references/sources.md", sources)
    assert lint.skill_licence_findings(folder) == []


def test_a_row_that_kept_text_still_needs_its_licence(tmp_path: Path) -> None:
    sources = TABLE_WITH_CHANGES + "| a.json | a page | CC BY 4.0 | One sentence kept, with its digest |\n"
    findings = lint.skill_licence_findings(skill(tmp_path, "MIT", sources))
    assert len(findings) == 1 and "does not name CC BY 4.0," in findings[0]


def test_a_licence_in_parentheses_later_in_the_cell_is_not_read(tmp_path: Path) -> None:
    sources = TABLE_WITH_CHANGES + (
        "| rules.json | a page | unconfirmed (the page names defender-docs, CC BY 4.0), which returned 404 "
        "| Paths and names extracted |\n"
    )
    assert lint.skill_licence_findings(skill(tmp_path, "MIT", sources)) == []
