"""Tests for message-check's --fields mode: mail read through Copilot's Email grounding."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_message.py"
REFS = SKILL / "references"
SAFE_WARNING = "A check that found nothing does not make the message safe."
NO_HEADERS = ("INFO authentication: SPF, DKIM, DMARC, Return-Path and Received headers are not "
              "available from grounded mail")


def run(*args: str, stdin: str | None = None) -> tuple[int, list[str]]:
    done = subprocess.run(
        [sys.executable, str(SCRIPT), *args], input=stdin, capture_output=True, text=True, check=False
    )
    return done.returncode, done.stdout.splitlines()


def fields(tmp_path: Path, data) -> str:
    path = tmp_path / "fields.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


def test_good_fields_have_no_findings():
    code, lines = run("--fields", str(REFS / "good-fields.json"), "--org-domain", "example.com")
    assert code == 0, lines
    assert not [line for line in lines if line.startswith(("FAIL", "CHECK"))]
    assert sum(line.startswith(NO_HEADERS) for line in lines) == 1
    assert "Report button route still applies" in "\n".join(lines)
    assert "authentication results" not in lines[-1]
    assert lines[-1].endswith(SAFE_WARNING)


def test_bad_fields_raise_each_red_flag():
    code, lines = run("--fields", str(REFS / "bad-fields.json"), "--org-domain", "example.com")
    text = "\n".join(lines)
    assert code == 1
    for expected in (
        "FAIL From: the display name shows it-support@example.com",
        "FAIL Reply-To: replies go to helpdesk-team@example.org",
        "FAIL From: the sender domain exarnple.com looks like example.com",
        "the link goes to a bare IP address",
        "the text shows login.example.com but the link goes to 198.51.100.23",
        "the address holds an @",
        "looks like example.com (spelt with letters from another alphabet)",
        "FAIL embedded instructions",
        "FAIL attachment invoice.pdf.html: a double extension",
        "CHECK wording (credential)",
        "CHECK wording (urgency)",
    ):
        assert expected in text, expected
    for absent in ("CHECK dkim", "CHECK Return-Path", "FAIL spf", "FAIL dmarc"):
        assert absent not in text, absent
    assert lines[-1] == f"Passes: none. {SAFE_WARNING}"


def test_from_and_body_are_required(tmp_path):
    code, lines = run("--fields", fields(tmp_path, {"subject": "Hello"}))
    assert code == 1
    assert "FAIL fields: no 'from': copy it from the message as Copilot shows it" in lines
    assert "FAIL fields: no 'body': copy it from the message as Copilot shows it" in lines


def test_minimal_fields(tmp_path):
    code, lines = run("--fields", fields(tmp_path, {"from": "Sam Taylor <sam.taylor@example.com>",
                                                     "body": "See you at ten."}))
    assert code == 0, lines
    assert "INFO fields: From sam.taylor@example.com; Subject '(none)'" in lines


def test_from_without_an_address_is_a_check(tmp_path):
    code, lines = run("--fields", fields(tmp_path, {"from": "Sam Taylor", "body": "Hi"}))
    assert code == 0
    assert any(line.startswith("CHECK From: 'Sam Taylor' holds no address") for line in lines)


def test_link_text_and_targets_from_the_links_list(tmp_path):
    data = {"from": "a@example.com", "body": "Open the page.",
            "links": [{"text": "intranet.example.com", "url": "https://intranet.example.net/x"},
                      {"text": "Docs", "url": "examp1e.com/docs"}]}
    code, lines = run("--fields", fields(tmp_path, data), "--org-domain", "example.com")
    text = "\n".join(lines)
    assert code == 1
    assert "the text shows intranet.example.com but the link goes to intranet.example.net" in text
    assert "examp1e.com looks like example.com" in text


def test_link_text_wording_is_checked(tmp_path):
    data = {"from": "a@example.com", "body": "Hello.",
            "links": [{"text": "Verify your account", "url": "https://example.com/v"}]}
    _, lines = run("--fields", fields(tmp_path, data))
    assert any(line.startswith("CHECK wording (credential)") for line in lines)


def test_reply_to_list_and_html_body(tmp_path):
    data = {"from": "a@example.com", "reply_to": ["b@example.com", "c@example.org"],
            "body": '<p><a href="https://198.51.100.9/x">Statement</a></p>'}
    code, lines = run("--fields", fields(tmp_path, data))
    text = "\n".join(lines)
    assert code == 1
    assert "FAIL Reply-To: replies go to c@example.org" in text
    assert "b@example.com" not in text
    assert "the link goes to a bare IP address" in text


@pytest.mark.parametrize(
    ("data", "problem"),
    [
        ({"from": "a@example.com", "body": "x", "links": "https://example.com"}, "'links' must be a list"),
        ({"from": "a@example.com", "body": "x", "links": [{"text": "x"}]}, "needs a 'url'"),
        ({"from": "a@example.com", "body": "x", "attachments": [1]}, "'attachments' must be text"),
        ({"from": "a@example.com", "body": 5}, "'body' must be text"),
    ],
)
def test_bad_field_types_fail(tmp_path, data, problem):
    code, lines = run("--fields", fields(tmp_path, data))
    assert code == 1
    assert any(line.startswith("FAIL fields") and problem in line for line in lines), lines


def test_unknown_field_is_info(tmp_path):
    _, lines = run("--fields", fields(tmp_path, {"from": "a@example.com", "body": "x", "cc": "b"}))
    assert "INFO fields: 'cc' is not a field it reads, so it is not checked" in lines


def test_fields_from_stdin():
    data = {"from": "a@example.com", "body": "Keep this confidential."}
    code, lines = run("--fields", "-", stdin=json.dumps(data))
    assert code == 0
    assert any(line.startswith("CHECK wording (secrecy)") for line in lines)


@pytest.mark.parametrize("content", ["not json", "[1, 2]"])
def test_unreadable_fields_exit_2(tmp_path, content):
    path = tmp_path / "fields.json"
    path.write_text(content, encoding="utf-8")
    code, lines = run("--fields", str(path))
    assert code == 2
    assert lines[0].startswith("FAIL file: cannot read it")
    assert lines[-1].endswith(SAFE_WARNING)


def test_message_and_fields_together_is_an_error(tmp_path):
    code, _ = run(str(REFS / "good-message.txt"), "--fields", str(REFS / "good-fields.json"))
    assert code == 2
    code, _ = run()
    assert code == 2


def test_fields_never_say_safe():
    for name in ("good-fields.json", "bad-fields.json"):
        _, lines = run("--fields", str(REFS / name))
        for line in lines:
            if line.startswith("Passes:"):
                continue
            assert " safe" not in line.replace("classify this message as safe", ""), line
