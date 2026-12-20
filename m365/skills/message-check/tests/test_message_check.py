"""Tests for the message-check skill: the check over its good and bad examples, and its helpers."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_message.py"
REFS = SKILL / "references"

sys.path.insert(0, str(SKILL / "scripts"))
import check_message  # noqa: E402

SAFE_WARNING = "A check that found nothing does not make the message safe."


def run(*args: str) -> tuple[int, list[str]]:
    done = subprocess.run(
        [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False
    )
    return done.returncode, done.stdout.splitlines()


def test_good_message_has_no_findings():
    code, lines = run(str(REFS / "good-message.txt"), "--org-domain", "example.com")
    assert code == 0, lines
    assert not [line for line in lines if line.startswith(("FAIL", "CHECK"))]
    assert lines[-1].endswith(SAFE_WARNING)


def test_bad_message_raises_each_red_flag():
    code, lines = run(str(REFS / "bad-message.txt"), "--org-domain", "example.com")
    text = "\n".join(lines)
    assert code == 1
    for expected in (
        "FAIL From: the display name shows it-support@example.com",
        "FAIL Reply-To: replies go to helpdesk-team@example.org",
        "FAIL From: the sender domain exarnple.com looks like example.com",
        "FAIL spf: spf did not pass (softfail)",
        "FAIL dmarc: dmarc did not pass (fail)",
        "the link goes to a bare IP address",
        "the text shows login.example.com but the link goes to 198.51.100.23",
        "the address holds an @",
        "looks like example.com (spelt with letters from another alphabet)",
        "FAIL embedded instructions",
        "FAIL attachment invoice.pdf.html: a double extension",
        "CHECK dkim",
        "CHECK wording (credential)",
        "CHECK Return-Path",
    ):
        assert expected in text, expected
    assert lines[-1].startswith("Passes: none.")
    assert lines[-1].endswith(SAFE_WARNING)


def test_body_only_is_checked_without_headers():
    code, lines = run(str(REFS / "body-only.txt"))
    text = "\n".join(lines)
    assert code == 0
    assert "INFO message: no headers found" in text
    assert "CHECK wording (gift-card)" in text
    assert "CHECK wording (secrecy)" in text


def test_never_says_safe():
    for name in ("good-message.txt", "bad-message.txt", "body-only.txt"):
        _, lines = run(str(REFS / name))
        for line in lines:
            if line.startswith("Passes:"):
                continue
            assert " safe" not in line.replace("classify this message as safe", ""), line


def test_stdin(tmp_path):
    done = subprocess.run(
        [sys.executable, str(SCRIPT), "-"], input="Please verify your account.\n",
        capture_output=True, text=True, check=False,
    )
    assert done.returncode == 0
    assert "CHECK wording (credential)" in done.stdout


def test_missing_file_exits_2(tmp_path):
    code, lines = run(str(tmp_path / "nope.eml"))
    assert code == 2


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("mail.example.co.uk", "example.co.uk"),
        ("a.b.example.com", "example.com"),
        ("example.com", "example.com"),
    ],
)
def test_registrable(host, expected):
    assert check_message.registrable(host) == expected


@pytest.mark.parametrize(
    ("host", "imitates"),
    [
        ("examp1e.com", True),
        ("exampel.com", True),
        ("example.com.login.example.net", True),
        ("example-login.com", True),
        ("xn--xample-2of.com", True),
        ("intranet.example.com", False),
        ("unrelated.org", False),
    ],
)
def test_lookalike(host, imitates):
    assert (check_message.lookalike(host, ["example.com"]) is not None) is imitates


def test_word_lists_parse():
    groups = check_message.word_list("lure-phrases.txt")
    assert {"credential", "urgency", "payment", "gift-card", "secrecy"} <= set(groups)
    assert all(phrase == phrase.lower() for values in groups.values() for phrase in values)
