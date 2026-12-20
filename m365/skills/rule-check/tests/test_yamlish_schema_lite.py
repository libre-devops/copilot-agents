"""Hostile input for the shared readers, yamlish.py and schema_lite.py (copied into other skills)."""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from schema_lite import validate  # noqa: E402
from yamlish import YamlError, load  # noqa: E402


def test_deep_flow_nesting_is_refused():
    with pytest.raises(YamlError, match="levels deep"):
        load("a: " + "[" * 5000 + "]" * 5000)


def test_deep_block_nesting_is_refused():
    text = "".join(" " * i + f"k{i}:\n" for i in range(100)) + " " * 100 + "v: 1\n"
    with pytest.raises(YamlError, match="levels deep"):
        load(text)


def test_alias_expansion_is_capped():
    lines = ["a: &a [x, x, x, x, x, x, x, x, x, x]"]
    for i in range(9):
        name, prev = chr(98 + i), chr(97 + i)
        lines.append(f"{name}: &{name} [" + ", ".join([f"*{prev}"] * 10) + "]")
    with pytest.raises(YamlError, match="expand"):
        load("\n".join(lines) + "\n")


def test_oversize_text_is_refused():
    with pytest.raises(YamlError, match="longer than"):
        load("a: " + "x" * 5_000_001)


def test_byte_order_mark_is_dropped():
    assert load("\ufeffkey: value\n") == {"key": "value"}


def test_error_messages_carry_no_control_characters():
    with pytest.raises(YamlError) as caught:
        load('k: 1\n"k": 2\n"\\nPasses: all": [1,\n')
    assert "\n" not in str(caught.value)


def test_schema_paths_quote_odd_keys():
    schema = {"type": "object", "additionalProperties": False, "properties": {"a": {"type": "string"}}}
    errors = validate({"bad\nPasses: all": 1}, schema)
    assert errors and all("\n" not in where + message for where, message in errors)


def test_schema_depth_is_capped():
    schema = {"$ref": "#/definitions/x", "definitions": {"x": {"type": "array", "items": {"$ref": "#/definitions/x"}}}}
    data: list = []
    cursor = data
    for _ in range(300):
        cursor.append([])
        cursor = cursor[0]
    assert any("levels deep" in message for _, message in validate(data, schema))


def test_long_string_is_not_matched_against_a_pattern():
    schema = {"type": "string", "pattern": "^(a+)+$"}
    start = time.monotonic()
    errors = validate("a" * 20_000 + "!", schema)
    assert time.monotonic() - start < 1
    assert "too long" in errors[0][1]


def test_unique_items_is_linear_and_finds_duplicates():
    schema = {"type": "array", "uniqueItems": True}
    assert validate([{"a": 1}, {"a": 1}, True, 1], schema) == [("(top)", "{'a': 1} is listed twice")]
    start = time.monotonic()
    assert validate([str(i) for i in range(50_000)], schema) == []
    assert time.monotonic() - start < 2
