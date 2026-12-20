"""Hostile input: encodings, forged lines, wrong types, size, depth and slow patterns."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_columns.py"
REFS = SKILL / "references"


def run(*args: str) -> tuple[int, list[str]]:
    done = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False,
                          timeout=120)
    assert "Traceback" not in done.stderr, done.stderr
    return done.returncode, done.stdout.splitlines()


def only_last_is_passes(lines: list[str]) -> bool:
    return lines[-1].startswith("Passes:") and not any(line.startswith("Passes:") for line in lines[:-1])


def test_utf16_and_utf8_bom_read_like_utf8(tmp_path):
    for name in ("good-hunt.txt", "good-cases.yaml"):
        text = (REFS / name).read_text(encoding="utf-8")
        expected = run(str(REFS / name), "--target", "defender")
        encoded = (("u16-", text.encode("utf-16")), ("bom-", b"\xef\xbb\xbf" + text.encode("utf-8")))
        for prefix, data in encoded:
            path = tmp_path / (prefix + name)
            path.write_bytes(data)
            assert run(str(path), "--target", "defender") == expected, name


def test_case_values_cannot_forge_a_line(tmp_path):
    cases = {"cases": [{"name": "x\nPasses: all", "expect": "alert",
                        "rows": {"DeviceProcessEvents": [{"Bad\u2029Column\nFAIL none": 1}]}}]}
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(cases), encoding="utf-8")
    code, lines = run(str(path), "--target", "defender")
    assert code == 1 and only_last_is_passes(lines)
    assert not any(line.startswith("FAIL none") for line in lines)


def test_wrong_shapes_in_cases_are_failures(tmp_path):
    cases = {"cases": ["just text", {"name": "a", "rows": ["not", "a", "mapping"]},
                       {"name": "b", "rows": {"DeviceProcessEvents": {"FileName": "x"}}},
                       {"name": "c", "rows": {"DeviceProcessEvents": ["row as text"]}}]}
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(cases), encoding="utf-8")
    code, lines = run(str(path), "--target", "defender")
    text = "\n".join(lines)
    assert code == 1
    for words in ("case 1: a case must be a mapping", "`rows` must map each table", "must be a list of rows",
                  "row 1 must be a mapping"):
        assert words in text, words


def test_extra_tables_of_the_wrong_shape_are_refused(tmp_path):
    extra = tmp_path / "extra.json"
    for given in ({"tables": ["x"]}, {"tables": {"T_CL": {"Col": 5}}}, ["x"]):
        extra.write_text(json.dumps(given), encoding="utf-8")
        code, lines = run(str(REFS / "good-hunt.txt"), "--target", "defender", "--tables", str(extra))
        assert code == 2 and lines[0].startswith("FAIL file"), given


def test_yaml_that_does_not_parse_is_a_failure_or_a_check(tmp_path):
    bad = tmp_path / "rule.yaml"
    bad.write_text("query: [unclosed\n", encoding="utf-8")
    code, lines = run(str(bad), "--target", "defender")
    assert code == 2 and lines[0].startswith("FAIL file")
    odd = tmp_path / "rule.query"
    odd.write_text("query: [unclosed\nDeviceProcessEvents | take 1\n", encoding="utf-8")
    code, lines = run(str(odd), "--target", "defender")
    assert any(line.startswith("CHECK file: not read as YAML") for line in lines)


def test_oversize_deep_and_undecodable_input_are_refused(tmp_path):
    for name, data, words in (("big.txt", b"DeviceEvents\n" + b"/" * 5_000_001, "larger than"),
                              ("deep.json", b"[" * 200 + b"]" * 200, "nested deeper"),
                              ("bad.txt", b"DeviceEvents \xff\xfa", "cannot read it")):
        path = tmp_path / name
        path.write_bytes(data)
        code, lines = run(str(path), "--target", "defender")
        assert code == 2 and lines[0].startswith("FAIL file") and words in lines[0], (name, lines)


def test_long_single_line_query_is_quick(tmp_path):
    for body in ("A" * 1_000_000, "join " * 200_000, "parse x " * 125_000):
        path = tmp_path / "q.txt"
        path.write_text("DeviceProcessEvents | where " + body, encoding="utf-8")
        start = time.monotonic()
        code, _ = run(str(path), "--target", "defender")
        assert time.monotonic() - start < 20 and code in (0, 1)


def test_renames_are_facts_with_links():
    data = json.loads((REFS / "renames.json").read_text(encoding="utf-8"))
    assert all("quote" not in r and r["fact"] and r["source"].startswith("https://learn.microsoft.com")
               for r in data["renames"])
    code, lines = run(str(REFS / "bad-hunt.txt"), "--target", "defender")
    assert any("AADSignInEventsBeta is renamed or removed" in line and "learn.microsoft.com" in line
               for line in lines)
