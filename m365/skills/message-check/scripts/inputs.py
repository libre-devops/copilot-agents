"""Reading untrusted input, and writing findings the input cannot forge. Standard library only.

Every file is read as UTF-8 (a byte order mark is dropped) or as UTF-16 with a byte order mark,
which is what Windows PowerShell writes with `>`. Files over MAX_BYTES, binary files and JSON
nested deeper than MAX_DEPTH are refused with an InputError, which the checks print as a FAIL.

Every output line goes through `line()`: control, format and line separator characters become
visible escapes, so text from the input can never start a line of its own (such as a forged
`Passes:` or `FAIL`), and over-long lines are cut.
"""

from __future__ import annotations

import codecs
import json
import unicodedata
from pathlib import Path

MAX_BYTES = 2_000_000
MAX_DEPTH = 64
MAX_LINE = 2_000
HIDDEN = {"Cc", "Cf", "Zl", "Zp"}


class InputError(ValueError):
    """The input cannot be read safely. The message says why, in plain words."""


def decode(raw: bytes) -> str:
    if len(raw) > MAX_BYTES:
        raise InputError(f"it is larger than {MAX_BYTES} bytes")
    try:
        if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
            text = raw.decode("utf-16")
        elif raw.startswith(codecs.BOM_UTF8):
            text = raw[len(codecs.BOM_UTF8) :].decode("utf-8")
        else:
            text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InputError(f"it is not UTF-8 or UTF-16 with a byte order mark ({exc.reason})") from None
    if "\x00" in text:
        raise InputError("it holds NUL characters, so it is not a text file")
    return text


def read_text(path: Path) -> str:
    """A text file, or InputError. OSError (missing, unreadable) is left to the caller."""
    if path.stat().st_size > MAX_BYTES:
        raise InputError(f"it is larger than {MAX_BYTES} bytes")
    return decode(path.read_bytes())


def depth(value: object) -> int:
    """How deeply a parsed JSON value nests, without recursion."""
    deepest = 0
    stack = [(value, 1)]
    while stack:
        item, level = stack.pop()
        if isinstance(item, (dict, list)):
            deepest = max(deepest, level)
            if level > MAX_DEPTH:
                return level
            children = item.values() if isinstance(item, dict) else item
            stack.extend((child, level + 1) for child in children)
    return deepest


def load_json(text: str, object_pairs_hook=None) -> object:
    """Parsed JSON, or InputError when it is not JSON or nests deeper than MAX_DEPTH."""
    try:
        data = json.loads(text, object_pairs_hook=object_pairs_hook)
    except RecursionError:
        raise InputError(f"it nests more than {MAX_DEPTH} levels deep") from None
    except json.JSONDecodeError as exc:
        raise InputError(f"it is not valid JSON ({exc.msg}, line {exc.lineno} column {exc.colno})") from None
    if depth(data) > MAX_DEPTH:
        raise InputError(f"it nests more than {MAX_DEPTH} levels deep")
    return data


def line(text: str) -> str:
    """One output line: hidden characters escaped, cut at MAX_LINE characters."""
    out = []
    for ch in text:
        if unicodedata.category(ch) in HIDDEN:
            code = ord(ch)
            out.append(f"\\x{code:02x}" if code <= 0xFF else f"\\u{code:04x}")
        else:
            out.append(ch)
    shown = "".join(out)
    return shown if len(shown) <= MAX_LINE else shown[:MAX_LINE] + " [cut]"


def emit(text: str) -> None:
    print(line(text))
