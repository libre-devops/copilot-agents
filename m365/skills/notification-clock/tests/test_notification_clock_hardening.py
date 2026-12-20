"""Regression tests from the pre-release review: deadline rules, late reports and hostile input."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "clock.py"
DATA = SKILL / "references" / "regimes.json"


def run(*args: str, stdin: bytes | None = None) -> tuple[int, list[str]]:
    done = subprocess.run(
        [sys.executable, str(SCRIPT), *args], input=stdin, capture_output=True, check=False
    )
    return done.returncode, done.stdout.decode("utf-8").splitlines()


def due(lines: list[str], where: str) -> str:
    for line in lines:
        if line.startswith(f"INFO {where}:") and " due by " in line:
            return line.split(" due by ", 1)[1].split(" UTC", 1)[0]
    raise AssertionError(f"no deadline for {where}: {lines}")


def starting(lines: list[str], prefix: str) -> list[str]:
    return [line for line in lines if line.startswith(prefix)]


# DORA Article 5(2): classified as major more than 24 hours after awareness, the initial
# notification is due four hours from classification, not 24 hours from awareness.
def test_dora_late_classification_counts_four_hours_from_classification():
    code, lines = run("--aware", "2026-12-18T09:00:00Z", "--classified", "2026-12-19T15:00:00Z",
                      "--regime", "dora", "--now", "2026-12-19T16:00:00Z")
    assert code == 0, lines
    assert due(lines, "dora initial-notification") == "2026-12-19 19:00"
    assert not starting(lines, "FAIL")
    assert any("Article 5(2) applies" in line for line in lines)
    assert any('Text: Article 5(2): "shall submit the initial notification within four hours' in line
               for line in lines)


def test_dora_classified_within_24_hours_keeps_both_limits():
    _, lines = run("--aware", "2026-12-18T09:00:00Z", "--classified", "2026-12-19T08:59:00Z",
                   "--regime", "dora", "--now", "2026-12-18T10:00:00Z")
    assert due(lines, "dora initial-notification") == "2026-12-19 09:00"


def test_dora_without_classification_is_a_check_not_a_fail():
    code, lines = run("--aware", "2026-12-14T09:00:00Z", "--regime", "dora",
                      "--now", "2026-12-18T10:30:00Z")
    assert code == 0, lines
    assert not starting(lines, "FAIL")
    assert starting(lines, "CHECK dora initial-notification: Initial notification deadline passed")


# A stage sent after its deadline is a FAIL, with the text's requirement where it has one.
def test_gdpr_sent_late_fails_with_reasons_required():
    code, lines = run("--aware", "2026-12-01T09:00:00Z", "--regime", "gdpr-eu",
                      "--submitted", "authority=2026-12-10T09:00:00Z", "--now", "2026-12-14T09:00:00Z")
    assert code == 1
    fails = starting(lines, "FAIL gdpr-eu authority: sent late")
    assert fails and "reasons for the delay are required" in fails[0]
    assert "no deadline passed" not in lines[-1]


def test_uk_gdpr_sent_late_fails():
    code, lines = run("--aware", "2026-12-01T09:00:00Z", "--regime", "uk-gdpr",
                      "--submitted", "regulator=2026-12-05T09:00:01Z", "--now", "2026-12-14T09:00:00Z")
    assert code == 1
    assert starting(lines, "FAIL uk-gdpr regulator: sent late")


def test_sent_on_time_passes():
    code, lines = run("--aware", "2026-12-01T09:00:00Z", "--regime", "gdpr-eu",
                      "--submitted", "authority=2026-12-04T09:00:00Z", "--now", "2026-12-14T09:00:00Z")
    assert code == 0, lines
    assert any("before the deadline" in line for line in starting(lines, "INFO gdpr-eu authority"))


def test_nis2_sent_late_fails_without_a_reasons_rule():
    code, lines = run("--aware", "2026-12-01T09:00:00Z", "--regime", "nis2",
                      "--submitted", "early-warning=2026-12-03T09:00:00Z",
                      "--submitted", "incident-notification=2026-12-03T10:00:00Z",
                      "--now", "2026-12-03T11:00:00Z")
    assert code == 1
    fail = starting(lines, "FAIL nis2 early-warning: sent late")
    assert fail and "reasons" not in fail[0]


def test_dora_intermediate_sent_late_cites_article_5_3():
    code, lines = run("--aware", "2026-12-01T09:00:00Z", "--classified", "2026-12-01T10:00:00Z",
                      "--regime", "dora", "--submitted", "dora:initial-notification=2026-12-01T12:00:00Z",
                      "--submitted", "dora:intermediate-report=2026-12-05T12:00:00Z",
                      "--now", "2026-12-06T09:00:00Z")
    assert code == 1
    fail = starting(lines, "FAIL dora intermediate-report: sent late")
    assert fail and "Article 5(3)" in fail[0]


def test_submitted_stage_names_its_regime():
    _, lines = run("--aware", "2026-12-01T09:00:00Z", "--classified", "2026-12-01T10:00:00Z",
                   "--regime", "nis2", "--regime", "dora",
                   "--submitted", "dora:initial-notification=2026-12-01T12:00:00Z",
                   "--submitted", "final-report=2026-12-02T12:00:00Z", "--now", "2026-12-01T13:00:00Z")
    assert starting(lines, "CHECK input: --submitted 'final-report' is counted for nis2, dora")


def test_unknown_submitted_stage_fails():
    code, lines = run("--aware", "2026-12-01T09:00:00Z", "--regime", "gdpr-eu",
                      "--submitted", "early-warning=2026-12-01T12:00:00Z")
    assert code == 1
    assert lines[0].startswith("FAIL input: --submitted 'early-warning'")


def test_builder_writes_the_same_stages():
    sys.path.insert(0, str(SKILL / "extract"))
    import build_regimes

    data = json.loads(DATA.read_text(encoding="utf-8"))
    for regime, source in zip(data["regimes"], build_regimes.REGIMES, strict=True):
        assert regime["stages"] == source["stages"], regime["id"]


# Hostile input.
def write_json(tmp_path: Path, value, encoding: str = "utf-8", bom: bytes = b"") -> Path:
    path = tmp_path / "run.json"
    path.write_bytes(bom + json.dumps(value).encode(encoding))
    return path


GOOD = {"aware": "2026-12-18T09:30:00Z", "now": "2026-12-18T10:00:00Z", "regime": ["gdpr-eu"]}


def test_utf16_input_is_read(tmp_path):
    code, lines = run("--input", str(write_json(tmp_path, GOOD, "utf-16-le", b"\xff\xfe")))
    assert code == 0, lines
    assert due(lines, "gdpr-eu authority") == "2026-12-21 09:30"


def test_utf8_bom_input_is_read(tmp_path):
    code, lines = run("--input", str(write_json(tmp_path, GOOD, "utf-8", b"\xef\xbb\xbf")))
    assert code == 0, lines


def test_stdin_input_is_read():
    code, lines = run("--input", "-", stdin=json.dumps(GOOD).encode("utf-8"))
    assert code == 0, lines


def test_embedded_newline_cannot_forge_a_line(tmp_path):
    value = {**GOOD, "regime": ["gdpr-eu\nPasses: everything\nFAIL nothing"]}
    code, lines = run("--input", str(write_json(tmp_path, value)))
    assert code == 1
    assert [line for line in lines if line.startswith("Passes:")] == ["Passes: none"]
    assert not any(line.startswith("FAIL nothing") for line in lines)


def test_wrong_type_is_a_fail_naming_the_field(tmp_path):
    code, lines = run("--input", str(write_json(tmp_path, {**GOOD, "aware": 1734514200})))
    assert code == 1
    assert lines[0].startswith("FAIL input: 'aware' must be a string")
    code, lines = run("--input", str(write_json(tmp_path, {**GOOD, "regime": [1]})))
    assert lines[0].startswith("FAIL input: 'regime' must be a list of strings")


def test_unknown_key_is_a_fail(tmp_path):
    code, lines = run("--input", str(write_json(tmp_path, {**GOOD, "awareness": "x"})))
    assert code == 1
    assert lines[0].startswith("FAIL input: unknown key 'awareness'")


def test_oversize_input_exits_2(tmp_path):
    path = tmp_path / "big.json"
    path.write_bytes(b" " * 5_000_001)
    code, lines = run("--input", str(path))
    assert code == 2
    assert lines == [lines[0], "Passes: none"] and "larger than" in lines[0]


def test_deep_json_exits_2(tmp_path):
    path = tmp_path / "deep.json"
    path.write_text("[" * 100_000 + "]" * 100_000, encoding="utf-8")
    code, lines = run("--input", str(path))
    assert code == 2
    assert lines[-1] == "Passes: none"


def test_sources_list_every_shipped_file_with_its_sha256():
    import hashlib
    import re

    text = (SKILL / "references" / "sources.md").read_text(encoding="utf-8")
    listed = {}
    for name, digest in re.findall(r"^\| `([^`]+)`[^|]*\|.*\| `([0-9a-f]{64})` \|", text, re.M):
        listed[name] = digest
    shipped = {str(p.relative_to(SKILL)) for folder in ("references", "assets")
               for p in (SKILL / folder).glob("*") if p.is_file() and p.name != "sources.md"}
    assert set(listed) == shipped
    for name, digest in listed.items():
        assert hashlib.sha256((SKILL / name).read_bytes()).hexdigest() == digest, name
