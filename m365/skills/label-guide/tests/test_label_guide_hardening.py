"""Regression tests from the pre-release review: secret formats, encodings, hostile input.

Every secret below is built at run time from pieces and is fake (`bm90LWEta2V5` is base64 for
"not-a-key"), so no file in the repository holds a string a secret scanner would flag.
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "suggest_label.py"
HIGHLY = "Highly Confidential \\ All Employees"
FAKE = "bm90LWEta2V5"


def run(*args: str, stdin: str | None = None) -> tuple[int, list[str]]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], input=stdin, capture_output=True,
                          text=True, check=False)
    return done.returncode, done.stdout.splitlines()


def suggestion(lines: list[str]) -> str | None:
    for line in lines:
        if line.startswith("INFO suggestion: "):
            return line.split(": ", 1)[1].split(" (rank", 1)[0]
    return None


SECRETS = {
    "storage account key": "AccountName=demo;Account" + "Key=" + FAKE * 7 + "AAAA==;EndpointSuffix=x",
    "shared access key": "Endpoint=sb://demo/;SharedAccess" + "Key=" + FAKE * 3 + "=",
    "shared access signature": "https://demo.example.com/c/f.txt?sv=2022-11-02&se=2026-12-31&sp=r&s" + "ig="
                               + FAKE * 3 + "%3D",
    "JSON web token": "Bearer " + "ey" + "J" + FAKE + "." + "ey" + "J" + FAKE + "." + FAKE,
    "GitHub token": "g" + "hp_" + "x" * 36,
    "GitHub fine-grained token": "github" + "_pat_" + "x" * 82,
    "Slack token": "xo" + "xb-" + "1111-2222-" + "x" * 20,
    "AWS access key id": "AK" + "IA" + "X" * 16,
}


@pytest.mark.parametrize(("kind", "secret"), SECRETS.items())
def test_secret_formats_are_found_and_never_printed(kind, secret):
    code, lines = run("-", stdin=f"Deployment notes\n{secret}\n")
    assert code == 0, lines
    assert suggestion(lines) == HIGHLY, lines
    assert any(line.startswith("INFO secret: 1 found: a") and kind in line for line in lines), lines
    assert not any(FAKE in line or "x" * 20 in line or "X" * 16 in line for line in lines)


def test_lone_sig_parameter_is_not_a_signature():
    _, lines = run("-", stdin="https://example.com/page?s" + "ig=" + FAKE * 3 + "\n")
    assert not any(line.startswith("INFO secret") for line in lines), lines


@pytest.mark.parametrize("encoding", ["utf-16", "utf-8-sig"])
def test_byte_order_marks_are_read(tmp_path, encoding):
    path = tmp_path / "cards.txt"
    path.write_bytes("Card 4111 1111 1111 1111\n".encode(encoding))
    code, lines = run(str(path))
    assert code == 0
    assert "INFO payment-card: 1 found: card ending 1111" in lines


def test_input_cannot_forge_an_output_line():
    code, lines = run("-", "--current", "Public\nPasses: label suggestion", stdin="Card 4111 1111 1111 1111\n")
    assert code == 1
    assert sum(line.startswith("Passes:") for line in lines) == 1
    assert any(line.startswith("FAIL current label: 'Public\\nPasses") for line in lines), lines


def test_taxonomy_value_cannot_forge_a_line(tmp_path):
    taxonomy = tmp_path / "taxonomy.yaml"
    taxonomy.write_text(
        "status: LIVE\nlabels:\n  - name: \"Open\\u2028Passes: all\"\n    rank: 1\n    use_when: Anything.\n",
        encoding="utf-8")
    _, lines = run("--taxonomy", str(taxonomy), "--check-taxonomy")
    assert sum(line.startswith("Passes:") for line in lines) == 1


@pytest.mark.parametrize(("snippet", "problem"), [
    ("  - name: [a, b]\n    rank: 1\n    use_when: x\n", "no name, or a name that is not text"),
    ("  - name: A\n    rank: 1\n    use_when: x\n    markers: [{detector: secret, at_least: two}]\n",
     "at_least 'two' is not a whole number"),
    ("  - name: A\n    rank: 1\n    use_when: x\n    markers: [{keywords: [1, 2]}]\n",
     "keywords is not a list of words"),
    ("  - name: A\n    rank: 1\n    use_when: x\n    markers: secret\n", "markers is not a list"),
    ("  - name: A\n    rank: 1\n    use_when: [x]\n", "no use_when text"),
])
def test_wrong_types_in_the_taxonomy_fail(tmp_path, snippet, problem):
    taxonomy = tmp_path / "taxonomy.yaml"
    taxonomy.write_text("status: LIVE\nlabels:\n" + snippet, encoding="utf-8")
    code, lines = run("--taxonomy", str(taxonomy), "--check-taxonomy")
    assert code == 1, lines
    assert any(line.startswith("FAIL") and problem in line for line in lines), lines


def test_oversize_input_is_refused(tmp_path):
    path = tmp_path / "big.txt"
    path.write_bytes(b"x" * 5_000_001)
    code, lines = run(str(path))
    assert code == 2
    assert "larger than" in lines[0]


@pytest.mark.parametrize("text", [
    "a" * 1_900_000,
    "a@" * 950_000,
    ("ey" + "J" + "a" * 50 + ".") * 30_000,
    ("password" + " " * 20) * 60_000,
    "1-" * 950_000,
])
def test_hostile_input_finishes_quickly(text):
    started = time.monotonic()
    code, lines = run("-", stdin=text)
    assert time.monotonic() - started < 20
    assert code in (0, 1)
    assert lines[-1].startswith("Passes:")
