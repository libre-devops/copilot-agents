"""Small, best-effort KQL text helpers. None of this is a parser: where a query's shape is not one
these helpers understand, they return None and the caller warns rather than guesses."""

from __future__ import annotations

import re

# A literal time window, such as ago(7d), ago(24h) or now(-1d). Inputs and profile values are fine.
HARDCODED_WINDOW_RE = re.compile(
    r"\bago\s*\(\s*\d+(?:\.\d+)?\s*[a-z]*\s*\)|\bnow\s*\(\s*-\s*\d", re.IGNORECASE
)
IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
BRACKET_NAME_RE = re.compile(r"""^\[\s*(['"])(.+?)\1\s*\]$""")
EMPTY_DATATABLE_RE = re.compile(r"^\(?\s*datatable\s*\([^()]*\)\s*\[\s*\]\s*\)?$")
TRANSPARENT_OPS = ("take", "limit", "top", "sort", "order", "where", "filter", "sample", "serialize")


def strip_comments(kql: str) -> str:
    """Remove // comments, leaving string literals alone."""
    out: list[str] = []
    for line in kql.splitlines():
        quote = ""
        cut = len(line)
        i = 0
        while i < len(line):
            ch = line[i]
            if quote:
                if ch == "\\":
                    i += 2
                    continue
                if ch == quote:
                    quote = ""
            elif ch in "'\"":
                quote = ch
            elif line.startswith("//", i):
                cut = i
                break
            i += 1
        out.append(line[:cut])
    return "\n".join(out)


def split_top_level(text: str, sep: str) -> list[str]:
    """Split on `sep` outside brackets and string literals."""
    parts: list[str] = []
    depth = 0
    quote = ""
    start = 0
    i = 0
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == "\\":
                i += 2
                continue
            if ch == quote:
                quote = ""
        elif ch in "'\"":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == sep and depth == 0:
            parts.append(text[start:i])
            start = i + 1
        i += 1
    parts.append(text[start:])
    return parts


def _item_name(item: str) -> str | None:
    item = item.strip()
    if not item:
        return None
    pieces = split_top_level(item, "=")
    # `Name = expr` (and not `==`): the first piece is the name.
    named = len(pieces) > 1 and not item.split("=", 1)[1].startswith("=")
    candidate = pieces[0].strip() if named else item
    bracket = BRACKET_NAME_RE.match(candidate)
    if bracket:
        return bracket.group(2)
    return candidate if IDENT_RE.match(candidate) else None


def _names(body: str) -> list[str] | None:
    names: list[str] = []
    for item in split_top_level(body, ","):
        if not item.strip():
            continue
        name = _item_name(item)
        if name is None or "*" in item:
            return None
        names.append(name)
    return names


def output_columns(kql: str) -> list[str] | None:
    """The columns a query returns, read from its last projection. None when unknown."""
    ops = [op.strip() for op in split_top_level(strip_comments(kql), "|")]
    extended: list[str] = []
    for op in reversed(ops[1:]):
        word = op.split(None, 1)[0].lower() if op else ""
        rest = op[len(word) :].strip() if op else ""
        if word in TRANSPARENT_OPS:
            continue
        if word == "extend":
            names = _names(rest)
            if names is None:
                return None
            extended = names + extended
            continue
        if word in ("project", "project-keep", "distinct"):
            names = _names(rest)
            if names is None:
                return None
            merged = [n for n in names if n not in extended] + extended
            return merged
        return None
    return None


def hardcoded_windows(kql: str) -> list[str]:
    return [m.group(0) for m in HARDCODED_WINDOW_RE.finditer(strip_comments(kql))]


def is_empty_datatable(kql: str) -> bool:
    """True when the query is only a literal empty datatable, such as `datatable(Value: string) []`:
    it reads no table, so no rows can ever come back from it."""
    return bool(EMPTY_DATATABLE_RE.match(strip_comments(kql).strip()))
