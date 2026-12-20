"""Hostile input: encodings, forged lines, wrong types, size and depth."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_cases.py"
REFS = SKILL / "references"


def run(*args: str) -> tuple[int, list[str]]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False,
                          timeout=60)
    assert "Traceback" not in done.stderr, done.stderr
    return done.returncode, done.stdout.splitlines()


def only_last_is_passes(lines: list[str]) -> bool:
    return lines[-1].startswith("Passes:") and not any(line.startswith("Passes:") for line in lines[:-1])


def test_utf16_and_utf8_bom_read_like_utf8(tmp_path):
    text = (REFS / "good-rule-cases.yaml").read_text(encoding="utf-8")
    expected = run(str(REFS / "good-rule-cases.yaml"))
    encoded = (("utf16.yaml", text.encode("utf-16")), ("bom.yaml", b"\xef\xbb\xbf" + text.encode("utf-8")))
    for name, data in encoded:
        path = tmp_path / name
        path.write_bytes(data)
        assert run(str(path)) == expected
    query = tmp_path / "query.kql"
    query.write_bytes("DeviceProcessEvents | take 1".encode("utf-16"))
    code, lines = run(str(REFS / "good-rule-cases.yaml"), "--query", str(query))
    assert code == 0


def test_names_and_keys_cannot_forge_a_line(tmp_path):
    cases = {"cases": [
        {"name": "a\nPasses: all", "expect": "alert", "rows": {"T": [{"x": 1}]}, "bad\rFAIL none": 1},
        {"name": "b\u2028FAIL none", "expect": "no_alert", "rows": {"T\nPasses: x": [{"x": 2}]}},
    ]}
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(cases), encoding="utf-8")
    code, lines = run(str(path))
    assert code == 1 and only_last_is_passes(lines)
    assert not any(line.startswith("FAIL none") for line in lines)


def test_wrong_types_are_failures_not_crashes(tmp_path):
    for cases in ({"cases": 5}, {"cases": [{"name": 3, "expect": ["alert"], "rows": 7}]},
                  {"cases": [{"name": "a", "expect": "alert", "rows": {"T": "text"}, "count": "two"}]}):
        path = tmp_path / "cases.json"
        path.write_text(json.dumps(cases), encoding="utf-8")
        code, lines = run(str(path))
        assert code == 1 and any(line.startswith("FAIL") for line in lines), cases


def test_oversize_deep_and_undecodable_input_are_refused(tmp_path):
    for name, data, words in (("big.yaml", b"cases: []\n" + b"#" * 5_000_001, "larger than"),
                              ("deep.json", b'{"cases": ' + b"[" * 200 + b"]" * 200 + b"}", "nested deeper"),
                              ("bad.yaml", b"cases: \xff\xfa", "cannot read it")):
        path = tmp_path / name
        path.write_bytes(data)
        code, lines = run(str(path))
        assert code == 2 and lines[0].startswith("FAIL file") and words in lines[0], (name, lines)
