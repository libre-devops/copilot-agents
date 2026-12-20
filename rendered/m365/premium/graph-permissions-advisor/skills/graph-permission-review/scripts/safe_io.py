"""Reading untrusted input, and showing it back without letting it forge an output line.

Every script in this skill reads files a user pasted or wrote. This module is the one place that:

- reads text as UTF-8 (with or without a byte order mark) or UTF-16 or UTF-32 with one;
- refuses a file over a size limit, and JSON nested deeper than a limit;
- quotes user text with repr(), so a newline or a control character in it can never start a new
  `FAIL`, `CHECK`, `INFO` or `Passes:` line.

Standard library only.
"""
from __future__ import annotations

import codecs
import json
from pathlib import Path

MAX_BYTES = 5 * 1024 * 1024
MAX_DEPTH = 64
MAX_SHOWN = 200


class InputError(ValueError):
    """The input cannot be read as given. Scripts report it as a FAIL and exit 2."""


def decode(data: bytes) -> str:
    if data.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        encoding = "utf-32"
    elif data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encoding = "utf-16"
    else:
        encoding = "utf-8-sig"
    try:
        return data.decode(encoding)
    except UnicodeDecodeError as exc:
        raise InputError(f"not readable as {encoding.upper()}: byte {exc.start}") from None


def read_text(path: str | Path, max_bytes: int = MAX_BYTES) -> str:
    target = Path(path)
    try:
        size = target.stat().st_size
        if size > max_bytes:
            raise InputError(f"{size} bytes, the limit is {max_bytes}")
        return decode(target.read_bytes())
    except OSError as exc:
        raise InputError(f"cannot open it: {exc.strerror or exc}") from None


def depth(value: object) -> int:
    """How deeply lists and objects nest, counted without recursion."""
    deepest = 0
    stack = [(value, 1)]
    while stack:
        item, level = stack.pop()
        if isinstance(item, (dict, list)):
            deepest = max(deepest, level)
            children = item.values() if isinstance(item, dict) else item
            stack.extend((child, level + 1) for child in children)
    return deepest


def parse_json(text: str, max_depth: int = MAX_DEPTH) -> object:
    try:
        value = json.loads(text)
    except RecursionError:
        raise InputError(f"JSON nested deeper than {max_depth} levels") from None
    except json.JSONDecodeError as exc:
        raise InputError(f"not valid JSON: {exc.msg} at line {exc.lineno}, column {exc.colno}") from None
    if depth(value) > max_depth:
        raise InputError(f"JSON nested deeper than {max_depth} levels")
    return value


def load_json(path: str | Path, max_bytes: int = MAX_BYTES, max_depth: int = MAX_DEPTH) -> object:
    return parse_json(read_text(path, max_bytes), max_depth)


def q(value: object) -> str:
    """User text, quoted and escaped, and cut to MAX_SHOWN characters. A value that is not text is
    shown with its type, so 5 and '5' read differently."""
    if not isinstance(value, str):
        shown = repr(value)
        cut = f" (cut, {len(shown)} characters)" if len(shown) > MAX_SHOWN else ""
        return f"{type(value).__name__} {shown[:MAX_SHOWN]}{cut}"
    text = value
    if len(text) > MAX_SHOWN:
        return repr(text[:MAX_SHOWN]) + f" (cut, {len(text)} characters)"
    return repr(text)


def cell(value: object) -> str:
    """User text for a Markdown table cell: quoted, escaped, and with pipes escaped."""
    return q(value).replace("|", "\\|")
