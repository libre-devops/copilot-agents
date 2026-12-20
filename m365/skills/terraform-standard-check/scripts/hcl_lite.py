"""Read the structure of HCL (Terraform) text with the standard library.

Finds blocks (type, labels, body) and attributes (name, expression text) with their line numbers,
the comment lines just above each item and whether a blank line separates it from the one before.
Expressions are kept as text: this is enough to check layout and style, not to evaluate anything.
Handles strings with ${ } and %{ } templates, heredocs, and #, // and /* */ comments.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")
HEREDOC = re.compile(r"<<(-?)([A-Za-z_][A-Za-z0-9_]*)[ \t]*\r?\n")


class HclError(ValueError):
    """The text is not HCL this reader understands. `line` is 1-based."""

    def __init__(self, message: str, line: int) -> None:
        super().__init__(f"line {line}: {message}")
        self.line = line


@dataclass
class Attr:
    name: str
    expr: str
    line: int
    end_line: int
    blank_before: bool = False
    comment: str = ""


@dataclass
class Block:
    type: str
    labels: list[str]
    body: list = field(default_factory=list)
    line: int = 0
    end_line: int = 0
    blank_before: bool = False
    comment: str = ""
    file: str = ""

    def attrs(self) -> dict[str, Attr]:
        return {item.name: item for item in self.body if isinstance(item, Attr)}

    def blocks(self, kind: str | None = None) -> list[Block]:
        return [item for item in self.body if isinstance(item, Block) and (kind is None or item.type == kind)]


class _Reader:
    def __init__(self, text: str) -> None:
        self.s = text.replace("\r\n", "\n")
        self.n = len(self.s)

    def line_of(self, i: int) -> int:
        return self.s.count("\n", 0, i) + 1

    # ---- strings, heredocs and comments

    def string(self, i: int) -> int:
        """i is at an opening quote; returns the index after the closing quote."""
        s = self.s
        i += 1
        while i < self.n:
            c = s[i]
            if c == "\\":
                i += 2
                continue
            if c == '"':
                return i + 1
            if c in "$%" and s.startswith("{", i + 1):
                if i > 0 and s[i - 1] == c:  # $${ and %%{ are escapes
                    i += 2
                    continue
                i = self.template(i + 2)
                continue
            if c == "\n":
                raise HclError("a quoted string runs past the end of the line", self.line_of(i))
            i += 1
        raise HclError("a quoted string is not closed", self.line_of(i))

    def template(self, i: int) -> int:
        """i is just inside ${ or %{; returns the index after the matching }."""
        depth = 1
        while i < self.n:
            c = self.s[i]
            if c == '"':
                i = self.string(i)
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return i + 1
            i += 1
        raise HclError("a template interpolation is not closed", self.line_of(i))

    def heredoc(self, i: int) -> int | None:
        m = HEREDOC.match(self.s, i)
        if not m:
            return None
        marker = m.group(2)
        j = m.end()
        while j <= self.n:
            end = self.s.find("\n", j)
            line = self.s[j:] if end == -1 else self.s[j:end]
            if line.strip() == marker:
                return j + len(line)
            if end == -1:
                break
            j = end + 1
        raise HclError(f"heredoc <<{marker} is not closed", self.line_of(i))

    def comment_end(self, i: int) -> int | None:
        s = self.s
        if s[i] == "#" or s.startswith("//", i):
            end = s.find("\n", i)
            return self.n if end == -1 else end
        if s.startswith("/*", i):
            end = s.find("*/", i + 2)
            if end == -1:
                raise HclError("a /* comment is not closed", self.line_of(i))
            return end + 2
        return None

    # ---- expressions

    def expression(self, i: int) -> int:
        """Scan an expression from i; stop at a newline or a closing } at depth 0."""
        s = self.s
        depth = 0
        while i < self.n:
            c = s[i]
            if c == '"':
                i = self.string(i)
                continue
            if c == "<" and s.startswith("<<", i):
                end = self.heredoc(i)
                if end is not None:
                    i = end
                    continue
            end = self.comment_end(i) if c in "#/" else None
            if end is not None:
                if depth == 0 and not s.startswith("/*", i):
                    return i
                i = end
                continue
            if c in "([{":
                depth += 1
            elif c in ")]}":
                if depth == 0:
                    return i
                depth -= 1
            elif c == "\n" and depth == 0:
                return i
            i += 1
        if depth:
            raise HclError("brackets are not balanced", self.line_of(i))
        return i

    # ---- bodies

    def body(self, i: int, closing: bool) -> tuple[list, int]:
        """Parse items until the closing } (when `closing`) or the end of the text."""
        s = self.s
        items: list = []
        comment_lines: list[str] = []
        newlines = 0
        saw_blank = False
        while True:
            # whitespace and comments between items
            while i < self.n:
                c = s[i]
                if c == "\n":
                    newlines += 1
                    if newlines >= 2:
                        comment_lines = []
                        saw_blank = True
                    i += 1
                elif c in " \t\r,":
                    i += 1
                elif c in "#/" and self.comment_end(i) is not None:
                    end = self.comment_end(i)
                    if newlines or not items:  # a comment after an item on its own line trails it
                        comment_lines.append(s[i:end])
                    newlines = 0
                    i = end
                else:
                    break
            if i >= self.n:
                if closing:
                    raise HclError("a block is not closed", self.line_of(i))
                return items, i
            if s[i] == "}":
                if not closing:
                    raise HclError("unexpected }", self.line_of(i))
                return items, i + 1
            blank = saw_blank
            m = IDENT.match(s, i)
            if not m:
                raise HclError(f"expected an argument or a block, found {s[i]!r}", self.line_of(i))
            name = m.group(0)
            start_line = self.line_of(i)
            j = m.end()
            while j < self.n and s[j] in " \t":
                j += 1
            comment = "\n".join(comment_lines)
            if j < self.n and s[j] == "=" and not s.startswith("==", j):
                k = j + 1
                end = self.expression(k)
                expr = s[k:end].strip()
                items.append(Attr(name, expr, start_line, self.line_of(end), blank, comment))
                i = end
            else:
                labels = []
                while j < self.n and s[j] != "{":
                    if s[j] == '"':
                        end = self.string(j)
                        labels.append(s[j + 1 : end - 1])
                        j = end
                    elif s[j] in " \t":
                        j += 1
                    else:
                        lm = IDENT.match(s, j)
                        if not lm:
                            raise HclError(f"unexpected {s[j]!r} after {name}", self.line_of(j))
                        labels.append(lm.group(0))
                        j = lm.end()
                if j >= self.n:
                    raise HclError(f"block {name} has no {{", start_line)
                inner, end = self.body(j + 1, True)
                items.append(Block(name, labels, inner, start_line, self.line_of(end - 1), blank, comment))
                i = end
            comment_lines = []
            newlines = 0
            saw_blank = False


def parse(text: str, file: str = "") -> list:
    """Parse HCL text into a list of Attr and Block items. Raises HclError."""
    items, _ = _Reader(text).body(0, False)
    for item in items:
        if isinstance(item, Block):
            item.file = file
    return items


def walk(items: list):
    """Every block in the tree, depth first, without recursion."""
    stack = [iter(items)]
    while stack:
        item = next(stack[-1], None)
        if item is None:
            stack.pop()
        elif isinstance(item, Block):
            yield item
            stack.append(iter(item.body))
