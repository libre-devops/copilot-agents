"""Tests for the label-guide skill: detectors, suggestions, the taxonomy and the recorded names."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "suggest_label.py"
REFS = SKILL / "references"

sys.path.insert(0, str(SKILL / "scripts"))
import suggest_label  # noqa: E402
import yamlish  # noqa: E402

INTERNAL = "General \\ All Employees (unrestricted)"


def run(*args: str, stdin: str | None = None) -> tuple[int, list[str]]:
    done = subprocess.run(
        [sys.executable, str(SCRIPT), *args], input=stdin, capture_output=True, text=True,
        check=False,
    )
    return done.returncode, done.stdout.splitlines()


def suggestion(lines: list[str]) -> str | None:
    for line in lines:
        if line.startswith("INFO suggestion: "):
            return line.split(": ", 1)[1].split(" (rank", 1)[0]
    return None


def test_internal_text():
    code, lines = run(str(REFS / "good-text-internal.txt"), "--current", INTERNAL)
    assert code == 0
    assert suggestion(lines) == INTERNAL
    assert any("rests on words alone" in line for line in lines)


def test_public_text_gets_no_suggestion():
    code, lines = run(str(REFS / "good-text-public.txt"))
    assert code == 0
    assert suggestion(lines) is None
    assert any("no marker found, which does not make the text public" in line for line in lines)


def test_cards_and_iban():
    code, lines = run(str(REFS / "bad-text-cards.txt"), "--current", INTERNAL)
    assert code == 1
    assert suggestion(lines) == "Confidential \\ All Employees"
    assert "INFO payment-card: 2 found: card ending 1111, card ending 4444" in lines
    assert "INFO iban: 1 found: GB IBAN ending 5432" in lines
    assert lines[0].startswith("FAIL current label:")


def test_secret_never_printed():
    code, lines = run(str(REFS / "bad-text-secret.txt"), "--current", INTERNAL)
    assert code == 1
    assert suggestion(lines) == "Highly Confidential \\ All Employees"
    assert not any("Winter-Harbour-42" in line for line in lines)


def test_card_counts_follow_the_taxonomy():
    cards = "\n".join(["4111 1111 1111 1111"] * 3)
    _, lines = run("-", stdin=cards)
    assert suggestion(lines) == "Confidential \\ Anyone (unrestricted)"
    _, lines = run("-", stdin="\n".join(["4111 1111 1111 1111"] * 10))
    assert suggestion(lines) == "Confidential \\ All Employees"


def test_higher_current_label_is_allowed():
    code, lines = run(str(REFS / "bad-text-cards.txt"), "--current",
                      "Highly Confidential \\ All Employees")
    assert code == 0
    assert any("ranks above the suggestion" in line for line in lines)


def test_unknown_current_label():
    code, lines = run(str(REFS / "good-text-public.txt"), "--current", "Secret")
    assert code == 1
    assert "FAIL current label: 'Secret' is not a label in the taxonomy" in lines


@pytest.mark.parametrize(
    ("text", "cards"),
    [
        ("4111111111111111", 1),
        ("4111 1111 1111 1111", 1),
        ("4111-1111-1111-1111", 1),
        ("4111 1111-1111 1111", 0),  # mixed separators
        ("1234 5678 9012 3456", 0),  # fails Luhn
        ("0000 0000 0000 0000", 0),  # one repeated digit
    ],
)
def test_card_detector(text, cards):
    assert len(suggest_label.detect(text)["payment-card"]) == cards


@pytest.mark.parametrize(
    ("text", "found"),
    [("GB82 WEST 1234 5698 7654 32", 1), ("GB82WEST12345698765432", 1), ("GB83 WEST 1234 5698 7654 32", 0)],
)
def test_iban_detector(text, found):
    assert len(suggest_label.detect(text)["iban"]) == found


def test_taxonomy_is_valid():
    code, lines = run("--check-taxonomy")
    assert code == 0
    assert lines == ["INFO taxonomy: 8 labels, status EXAMPLE", "Passes: taxonomy"]


def test_broken_taxonomy(tmp_path):
    path = tmp_path / "taxonomy.yaml"
    path.write_text(
        "labels:\n"
        "  - name: Public\n    rank: 1\n    use_when: x\n"
        "  - name: Public\n    rank: 3\n    use_when: y\n    markers:\n      - detector: passport\n",
        encoding="utf-8",
    )
    code, lines = run("--check-taxonomy", "--taxonomy", str(path))
    text = "\n".join(lines)
    assert code == 1
    assert "the name is used twice" in text
    assert "unknown detector 'passport'" in text
    assert "ranks are not 1 to the number of labels" in text


def test_example_uses_microsofts_default_names_and_counts():
    taxonomy = yamlish.load((REFS / "taxonomy.yaml").read_text(encoding="utf-8"))
    recorded = json.loads((REFS / "microsoft-default-labels.json").read_text(encoding="utf-8"))
    names = {label["name"] for label in recorded["labels"]}
    for key in ("source_url", "read", "licence", "page_updated"):
        assert recorded[key]
    assert {label["name"] for label in taxonomy["labels"]} <= names
    assert taxonomy["default_label"] == recorded["default_label"]
    card_markers = {
        label["name"]: marker["at_least"]
        for label in taxonomy["labels"]
        for marker in label.get("markers") or []
        if marker.get("detector") == "payment-card"
    }
    assert card_markers == {rule["label"]: rule["from"] for rule in recorded["payment_card_recommendation"]}
