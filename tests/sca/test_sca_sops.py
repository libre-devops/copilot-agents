"""SOP library structure lint, on the shipped library and on broken copies."""

from __future__ import annotations

import shutil

import pytest
from sca.sops import lint_sops
from sca_helpers import REPO

LIBRARY = REPO / "security-copilot" / "sop"


@pytest.fixture
def library(tmp_path):
    dest = tmp_path / "sop"
    shutil.copytree(LIBRARY, dest)
    return dest


def test_the_shipped_library_passes():
    errors, warnings, summary = lint_sops(LIBRARY)
    assert errors == [] and warnings == []
    assert summary["files"] == 6 and summary["ids"] == 6


def test_the_shipped_library_is_generic():
    text = "\n".join(p.read_text(encoding="utf-8") for p in LIBRARY.glob("*.md")).lower()
    for word in ("terraform", "templatefile", "libre devops", "servicenow", "jira"):
        assert word not in text


def edit(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


@pytest.mark.parametrize(
    ("file", "old", "new", "expected"),
    [
        (
            "phishing.md",
            "# SOP: Phishing email or malicious URL (SOP-PHISH-001)",
            "# Phishing",
            "first line must be",
        ),
        ("phishing.md", "(SOP-PHISH-001)", "(SOP-CRED-001)", "duplicate id SOP-CRED-001"),
        ("phishing.md", "(SOP-PHISH-001)", "(SOP-FISH-001)", "area 'FISH' is not one of"),
        ("phishing.md", "Applies when:", "Applies:", "missing the 'Applies when:' classifier line"),
        ("phishing.md", "## Close criteria", "## Done", "missing sections ['## Close criteria']"),
        ("phishing.md", "## Evidence to capture", "## Evidence", "missing sections"),
        ("phishing.md", "Propose soft delete", "Propose {{Action}} soft delete", "treat as a placeholder"),
        ("phishing.md", "Propose soft delete", "Propose \u2014 soft delete", "em or en dash"),
    ],
)
def test_each_rule(library, file, old, new, expected):
    edit(library / file, old, new)
    errors, _, _ = lint_sops(library)
    assert expected in "\n".join(errors)


def test_sections_out_of_order(library):
    path = library / "malware.md"
    text = path.read_text(encoding="utf-8")
    text = (
        text.replace("## Escalation", "## TMP")
        .replace("## Evidence to capture", "## Escalation")
        .replace("## TMP", "## Evidence to capture")
    )
    path.write_text(text, encoding="utf-8")
    errors, _, _ = lint_sops(library)
    assert "malware.md: sections out of contract order" in errors


def test_line_and_library_budgets(library):
    path = library / "default.md"
    path.write_text(path.read_text(encoding="utf-8") + "\nfiller\n" * 60, encoding="utf-8")
    for n in range(10):
        (library / f"extra{n}.md").write_text(
            (LIBRARY / "malware.md").read_text(encoding="utf-8").replace("MAL-001", f"MAL-1{n}0")
            + "x" * 6000,
            encoding="utf-8",
        )
    errors, _, _ = lint_sops(library)
    assert "default.md: 159 lines, over the 90 line budget" in errors
    assert "over the 60000 character budget" in "\n".join(errors)


def test_missing_default_warns_and_empty_fails(library, tmp_path):
    (library / "default.md").unlink()
    _, warnings, _ = lint_sops(library)
    assert warnings and "no default.md" in warnings[0]
    empty = tmp_path / "empty"
    empty.mkdir()
    errors, _, _ = lint_sops(empty)
    assert "no SOP files" in errors[0]
