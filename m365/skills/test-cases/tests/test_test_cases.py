"""Tests for the test-cases skill: the check script over its good and bad examples, and yamlish."""
from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "check_cases.py"
SKILLS = SKILL.parent

sys.path.insert(0, str(SKILL / "scripts"))
import yamlish  # noqa: E402


def run(*args: str) -> tuple[int, list[str]]:
    done = subprocess.run(
        [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False
    )
    return done.returncode, done.stdout.splitlines()


@pytest.mark.parametrize(
    "name",
    ["good-rule-cases.yaml", "good-hunt-cases.yaml"],
)
def test_good_references_pass(name):
    code, lines = run(str(SKILL / "references" / name))
    assert code == 0, lines
    assert not [line for line in lines if line.startswith(("FAIL", "CHECK"))]
    assert lines[-1].startswith("Passes: ")


@pytest.mark.parametrize("name", ["rule-cases.yaml", "hunt-cases.yaml"])
def test_templates_pass(name):
    code, lines = run(str(SKILL / "assets" / name))
    assert code == 0, lines


def test_bad_rule_cases_fail_for_each_mistake():
    code, lines = run(str(SKILL / "references" / "bad-rule-cases.yaml"))
    text = "\n".join(lines)
    assert code == 1
    assert "`count` is 0" in text
    assert "Timestamp is '10 minutes ago'" in text
    assert "the name is used by case 1 too" in text
    assert "unknown keys ['severity']" in text
    assert "`expect` is 'quiet'" in text
    assert "no `rows`" in text
    assert "so the two cases cannot both pass" in text
    assert "CHECK case 2" in text
    assert lines[-1].startswith("Passes: ")


def test_bad_hunt_cases_fail_for_each_mistake():
    code, lines = run(str(SKILL / "references" / "bad-hunt-cases.yaml"))
    text = "\n".join(lines)
    assert code == 1
    assert "mixes rule expectations" in text
    assert "`columns` must be a list" in text
    assert "CloudAppEvents must be a list of rows" in text
    assert "no case expects no_rows" in text


def test_query_names_every_table(tmp_path):
    query = tmp_path / "q.kql"
    query.write_text("DeviceFileEvents | where FileName =~ 'x'", encoding="utf-8")
    code, lines = run(str(SKILL / "references" / "good-rule-cases.yaml"), "--query", str(query))
    assert code == 0
    assert any("DeviceProcessEvents, which the query never names" in line for line in lines)


def test_unreadable_file_exits_2(tmp_path):
    broken = tmp_path / "broken.yaml"
    broken.write_text("cases:\n  - name: [unclosed\n", encoding="utf-8")
    code, lines = run(str(broken))
    assert code == 2
    assert lines[0].startswith("FAIL file: cannot read it")


def test_json_input(tmp_path):
    path = tmp_path / "cases.json"
    path.write_text(
        '{"cases": [{"name": "a", "expect": "rows", "rows": {"T": [{"Timestamp": "now", "X": 1}]}},'
        ' {"name": "b", "description": "fine", "expect": "no_rows", "rows": {"T": []}}]}',
        encoding="utf-8",
    )
    code, lines = run(str(path))
    assert code == 0, lines


# yamlish --------------------------------------------------------------------------------------


def test_yamlish_matches_pyyaml_on_every_example():
    yaml = pytest.importorskip("yaml")
    files = sorted((SKILL / "references").glob("*.yaml")) + sorted((SKILL / "assets").glob("*.yaml"))
    assert files
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert yamlish.load(text) == yaml.safe_load(text), path.name


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("a: |\n  one\n  two\n", {"a": "one\ntwo\n"}),
        ("a: |-\n  one\n\n  two\n\n", {"a": "one\n\ntwo"}),
        ("a: >-\n  one\n  two\n\n  three\n", {"a": "one two\nthree"}),
        ("a: [x, 'y z', {b: 1}]\n", {"a": ["x", "y z", {"b": 1}]}),
        ("a:\n- 1\n- two\n", {"a": [1, "two"]}),
        ("- a: 1\n  b: [2,\n    3]\n- c\n", [{"a": 1, "b": [2, 3]}, "c"]),
        ('a: "x # not a comment" # comment\n', {"a": "x # not a comment"}),
        ("a: 'it''s'\n", {"a": "it's"}),
        ("a: plain text\n  over two lines\nb: ~\n", {"a": "plain text over two lines", "b": None}),
        ("on: yes\n", {"on": "yes"}),
        ("a: 1.5\nb: -3\nc: true\nd: 0x1f\n", {"a": 1.5, "b": -3, "c": True, "d": 31}),
        ("---\na: 1\n...\n", {"a": 1}),
        ('a: "\\u00e9\\n"\n', {"a": "\u00e9\n"}),
        ("a: &x\n  b: 1\nc: *x\nd: [&y 2, *y]\n", {"a": {"b": 1}, "c": {"b": 1}, "d": [2, 2]}),
        ("- &r {t: 1}\n- *r\n- &r {t: 2}\n- *r\n", [{"t": 1}, {"t": 1}, {"t": 2}, {"t": 2}]),
    ],
)
def test_yamlish_reads(text, expected):
    assert yamlish.load(text) == expected


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("a: *x\n", "no anchor before it"),
        ("&x a: 1\n", "on keys"),
        ("a: !!str 1\n", "tags"),
        ("a: 1\na: 2\n", "given twice"),
        ("a:\n\t- 1\n", "tab"),
        ("a: 1\n---\nb: 2\n", "more than one document"),
        ("? a\n: 1\n", "complex keys"),
        ("a: [1, 2\n", "not closed"),
    ],
)
def test_yamlish_refuses(text, message):
    with pytest.raises(yamlish.YamlError, match=message):
        yamlish.load(text)


def test_every_copy_of_yamlish_is_the_same():
    copies = sorted(SKILLS.glob("*/scripts/yamlish.py"))
    assert copies
    digests = {hashlib.sha256(p.read_bytes()).hexdigest() for p in copies}
    assert len(digests) == 1, [str(p.relative_to(SKILLS)) for p in copies]
