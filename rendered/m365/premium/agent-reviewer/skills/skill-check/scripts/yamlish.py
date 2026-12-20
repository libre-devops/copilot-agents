"""Read the YAML that rule, hunt, test and manifest files use, with the standard library only.

The skill sandbox has no PyYAML, so this reads the subset those files need: block mappings and
sequences, flow collections, single and double quoted scalars, plain scalars over several lines,
literal and folded block scalars, anchors and aliases on values, and comments. Plain scalars resolve
as YAML 1.2 does (so `on` and `yes` stay text), and an anchor may be defined again, as YAML 1.2
allows. Tags, anchors on keys, complex keys and more than one document are refused with the line
number, and so is a key given twice. Input is treated as hostile: text over 5,000,000 characters,
nesting deeper than 64 levels and aliases that expand past 1,000,000 nodes are refused, and error
messages carry no raw control characters, so they cannot start a new output line.

    from yamlish import load, YamlError
    data = load(text)
"""
from __future__ import annotations

import re

__all__ = ["YamlError", "load"]

_INT = re.compile(r"[-+]?[0-9]+$")
_OCT = re.compile(r"0o[0-7]+$")
_HEX = re.compile(r"0x[0-9a-fA-F]+$")
_FLOAT = re.compile(r"[-+]?(\.[0-9]+|[0-9]+(\.[0-9]*)?)([eE][-+]?[0-9]+)?$")
_ANCHOR = re.compile(r"[&*]([^\s,\[\]{}]+)")
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")
MAX_CHARS = 5_000_000
MAX_DEPTH = 64
MAX_NODES = 1_000_000


class YamlError(ValueError):
    """The text is not YAML this reader accepts. `line` is 1-based, or 0 when unknown."""

    def __init__(self, message: str, line: int = 0):
        message = _CONTROL.sub(lambda m: f"\\x{ord(m.group(0)):02x}", message)
        if len(message) > 300:
            message = message[:297] + "..."
        super().__init__(f"line {line}: {message}" if line else message)
        self.line = line


def resolve(text: str):
    """Resolve a plain scalar as the YAML 1.2 core schema does."""
    if text in ("", "~", "null", "Null", "NULL"):
        return None
    if text in ("true", "True", "TRUE"):
        return True
    if text in ("false", "False", "FALSE"):
        return False
    if _INT.match(text):
        return int(text)
    if _OCT.match(text):
        return int(text[2:], 8)
    if _HEX.match(text):
        return int(text[2:], 16)
    if _FLOAT.match(text) and any(c.isdigit() for c in text):
        return float(text)
    if text in (".inf", ".Inf", ".INF", "+.inf"):
        return float("inf")
    if text in ("-.inf", "-.Inf", "-.INF"):
        return float("-inf")
    if text in (".nan", ".NaN", ".NAN"):
        return float("nan")
    return text


def _strip_comment(line: str) -> str:
    """Drop a trailing comment that is outside quotes, and trailing spaces."""
    quote = ""
    i = 0
    while i < len(line):
        c = line[i]
        if quote == '"':
            if c == "\\":
                i += 2
                continue
            if c == '"':
                quote = ""
        elif quote == "'":
            if c == "'":
                if i + 1 < len(line) and line[i + 1] == "'":
                    i += 2
                    continue
                quote = ""
        elif c in "\"'" and (i == 0 or line[i - 1] in " \t[{,:-"):
            quote = c
        elif c == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i].rstrip()
        i += 1
    return line.rstrip()


def _key_split(content: str):
    """Split `key: value` at the first mapping indicator outside quotes and brackets."""
    depth = 0
    quote = ""
    i = 0
    while i < len(content):
        c = content[i]
        if quote == '"':
            if c == "\\":
                i += 2
                continue
            if c == '"':
                quote = ""
        elif quote == "'":
            if c == "'":
                if i + 1 < len(content) and content[i + 1] == "'":
                    i += 2
                    continue
                quote = ""
        elif c in "\"'" and (i == 0 or content[i - 1] in " \t[{,"):
            quote = c
        elif c in "[{":
            depth += 1
        elif c in "]}":
            depth -= 1
        elif c == ":" and depth == 0 and (i + 1 == len(content) or content[i + 1] in " \t"):
            return content[:i].rstrip(), content[i + 1 :].strip()
        i += 1
    return None


def _unquote_double(body: str, line: int) -> str:
    out = []
    i = 0
    escapes = {
        "n": "\n", "t": "\t", "r": "\r", "0": "\0", "\\": "\\", '"': '"', "/": "/", " ": " ",
        "a": "\a", "b": "\b", "e": "\x1b", "f": "\f", "v": "\v", "N": "\x85", "_": "\xa0",
    }
    while i < len(body):
        c = body[i]
        if c == "\\":
            if i + 1 >= len(body):
                raise YamlError("a double quoted string ends with a backslash", line)
            n = body[i + 1]
            if n in escapes:
                out.append(escapes[n])
                i += 2
                continue
            width = {"x": 2, "u": 4, "U": 8}.get(n)
            if width:
                digits = body[i + 2 : i + 2 + width]
                try:
                    out.append(chr(int(digits, 16)))
                except ValueError:
                    raise YamlError(f"bad escape \\{n}{digits}", line) from None
                i += 2 + width
                continue
            raise YamlError(f"unknown escape \\{n}", line)
        out.append(c)
        i += 1
    return "".join(out)


def _fold_quoted(raw: str) -> str:
    """Fold the line breaks of a quoted scalar written over several lines."""
    parts = raw.split("\n")
    if len(parts) == 1:
        return raw
    out = parts[0].rstrip()
    blank = 0
    for part in parts[1:]:
        stripped = part.strip()
        if not stripped:
            blank += 1
            continue
        out += ("\n" * blank) if blank else " "
        out += stripped
        blank = 0
    return out


class _Flow:
    """A flow collection or scalar, read from one string."""

    def __init__(self, text: str, line: int, anchors: dict | None = None):
        self.s = text
        self.i = 0
        self.line = line
        self.anchors = {} if anchors is None else anchors

    def error(self, message: str) -> YamlError:
        return YamlError(message, self.line)

    def ws(self) -> None:
        while self.i < len(self.s) and self.s[self.i] in " \t\n":
            self.i += 1

    def value(self):
        self.ws()
        if self.i >= len(self.s):
            return None
        c = self.s[self.i]
        if c == "[":
            return self.sequence()
        if c == "{":
            return self.mapping()
        if c == '"':
            return self.double()
        if c == "'":
            return self.single()
        if c == "!":
            raise self.error("tags are not supported")
        if c in "&*":
            match = _ANCHOR.match(self.s, self.i)
            if not match:
                raise self.error("an anchor or alias with no name")
            self.i = match.end()
            name = match.group(1)
            if c == "*":
                if name not in self.anchors:
                    raise self.error(f"alias *{name} has no anchor before it")
                return self.anchors[name]
            value = self.value()
            self.anchors[name] = value
            return value
        return resolve(self.plain())

    def double(self) -> str:
        self.i += 1
        start = self.i
        while self.i < len(self.s):
            if self.s[self.i] == "\\":
                self.i += 2
                continue
            if self.s[self.i] == '"':
                body = self.s[start : self.i]
                self.i += 1
                return _unquote_double(_fold_quoted(body), self.line)
            self.i += 1
        raise self.error("a double quoted string is not closed")

    def single(self) -> str:
        self.i += 1
        out = []
        while self.i < len(self.s):
            c = self.s[self.i]
            if c == "'":
                if self.s[self.i + 1 : self.i + 2] == "'":
                    out.append("'")
                    self.i += 2
                    continue
                self.i += 1
                return _fold_quoted("".join(out))
            out.append(c)
            self.i += 1
        raise self.error("a single quoted string is not closed")

    def plain(self, in_key: bool = False) -> str:
        start = self.i
        while self.i < len(self.s):
            c = self.s[self.i]
            if c in ",]}":
                break
            if c == ":" and (self.i + 1 == len(self.s) or self.s[self.i + 1] in " ,]}\n"):
                break
            if c == "#" and self.i > start and self.s[self.i - 1] in " \t":
                break
            self.i += 1
        return " ".join(self.s[start : self.i].split())

    def sequence(self) -> list:
        self.i += 1
        items = []
        while True:
            self.ws()
            if self.i >= len(self.s):
                raise self.error("a flow sequence is not closed with ]")
            if self.s[self.i] == "]":
                self.i += 1
                return items
            item = self.value()
            self.ws()
            if self.i < len(self.s) and self.s[self.i] == ":":
                self.i += 1
                item = {item: self.value()}
                self.ws()
            items.append(item)
            if self.i < len(self.s) and self.s[self.i] == ",":
                self.i += 1
            elif self.i < len(self.s) and self.s[self.i] != "]":
                raise self.error(f"expected , or ] in a flow sequence, found {self.s[self.i]!r}")

    def mapping(self) -> dict:
        self.i += 1
        out: dict = {}
        while True:
            self.ws()
            if self.i >= len(self.s):
                raise self.error("a flow mapping is not closed with }")
            if self.s[self.i] == "}":
                self.i += 1
                return out
            c = self.s[self.i]
            if c == '"':
                key = self.double()
            elif c == "'":
                key = self.single()
            else:
                key = resolve(self.plain(in_key=True))
            self.ws()
            value = None
            if self.i < len(self.s) and self.s[self.i] == ":":
                self.i += 1
                value = self.value()
                self.ws()
            if key in out:
                raise self.error(f"key {key!r} is given twice")
            out[key] = value
            if self.i < len(self.s) and self.s[self.i] == ",":
                self.i += 1
            elif self.i < len(self.s) and self.s[self.i] != "}":
                raise self.error(f"expected , or }} in a flow mapping, found {self.s[self.i]!r}")

    def done(self) -> None:
        self.ws()
        if self.i < len(self.s):
            raise self.error(f"unexpected text after a value: {self.s[self.i:]!r}")


class _Parser:
    def __init__(self, text: str):
        if text.startswith("\ufeff"):
            text = text[1:]
        self.raw = text.split("\n")
        self.lines = [_strip_comment(line) for line in self.raw]
        self.i = 0
        self.anchors: dict = {}
        for n, line in enumerate(self.raw, 1):
            stripped = line.lstrip(" ")
            if stripped.startswith("\t") and stripped.strip():
                raise YamlError("a tab is used for indentation", n)

    # Line helpers -------------------------------------------------------------------------------

    def skip_blank(self) -> None:
        while self.i < len(self.lines) and not self.lines[self.i].strip():
            self.i += 1

    def peek(self):
        """The next significant line as (indent, content), or None at the end."""
        self.skip_blank()
        if self.i >= len(self.lines):
            return None
        line = self.lines[self.i]
        content = line.lstrip(" ")
        return len(line) - len(content), content

    def at_marker(self) -> bool:
        """True when the next significant line is a document marker at column 0."""
        nxt = self.peek()
        return nxt is not None and nxt[0] == 0 and (
            nxt[1] in ("---", "...") or nxt[1].startswith("--- ")
        )

    @staticmethod
    def is_seq(content: str) -> bool:
        return content == "-" or content.startswith("- ")

    # Document -----------------------------------------------------------------------------------

    def document(self):
        started = False
        while True:
            self.skip_blank()
            if self.i >= len(self.lines):
                return None
            content = self.lines[self.i].strip()
            if content.startswith("%"):
                raise YamlError("directives are not supported", self.i + 1)
            if content == "---" and not started:
                self.i += 1
                started = True
                continue
            if content.startswith("--- "):
                self.lines[self.i] = content[4:]
            break
        nxt = self.peek()
        if nxt is None:
            return None
        value = self.block(nxt[0])
        self.skip_blank()
        if self.i < len(self.lines):
            content = self.lines[self.i].strip()
            if content == "...":
                self.i += 1
                self.skip_blank()
            if self.i < len(self.lines):
                if self.lines[self.i].strip() == "---":
                    raise YamlError("more than one document is not supported", self.i + 1)
                raise YamlError(
                    f"unexpected text at indent {self.peek()[0]}: {self.lines[self.i].strip()!r}",
                    self.i + 1,
                )
        return value

    # Blocks -------------------------------------------------------------------------------------

    def block(self, indent: int):
        nxt = self.peek()
        if nxt is None:
            return None
        n, content = nxt
        if self.is_seq(content):
            return self.sequence(n)
        if content.startswith("? "):
            raise YamlError("complex keys are not supported", self.i + 1)
        if _key_split(content) is not None and content[0] not in "[{":
            return self.mapping(n)
        return self.scalar_lines(n - 1)

    def mapping(self, indent: int) -> dict:
        out: dict = {}
        while True:
            nxt = self.peek()
            if self.at_marker():
                return out
            if nxt is None or nxt[0] < indent:
                return out
            n, content = nxt
            if n > indent:
                raise YamlError(f"unexpected indent {n}, expected {indent}", self.i + 1)
            if self.is_seq(content):
                if out:
                    raise YamlError("a list item where a key was expected", self.i + 1)
                return out
            split = _key_split(content)
            if split is None:
                raise YamlError(f"expected a key, found {content!r}", self.i + 1)
            key_text, rest = split
            line_no = self.i + 1
            key = self.key(key_text, line_no)
            if key in out:
                raise YamlError(f"key {key!r} is given twice", line_no)
            self.i += 1
            out[key] = self.value_after(rest, indent, line_no, in_mapping=True)

    def sequence(self, indent: int) -> list:
        out: list = []
        while True:
            nxt = self.peek()
            if self.at_marker():
                return out
            if nxt is None or nxt[0] < indent:
                return out
            n, content = nxt
            if n > indent:
                raise YamlError(f"unexpected indent {n}, expected {indent}", self.i + 1)
            if not self.is_seq(content):
                return out
            line_no = self.i + 1
            rest = content[1:].lstrip(" ")
            if not rest:
                self.i += 1
                out.append(self.child(indent, line_no, allow_same_indent_seq=False))
                continue
            offset = indent + (len(content) - len(rest))
            if self.is_seq(rest) or (
                _key_split(rest) is not None and rest[0] not in "[{\"'|>"
            ) or (rest[0] in "\"'" and _key_split(rest) is not None and self.quoted_key(rest)):
                # The item is itself a mapping or a sequence: re-read the line at its own indent.
                self.lines[self.i] = " " * offset + rest
                out.append(self.block(offset))
                continue
            self.i += 1
            out.append(self.value_after(rest, indent, line_no, in_mapping=False))

    @staticmethod
    def quoted_key(rest: str) -> bool:
        quote = rest[0]
        end = rest.find(quote, 1)
        while quote == "'" and end != -1 and rest[end + 1 : end + 2] == "'":
            end = rest.find(quote, end + 2)
        return end != -1 and rest[end + 1 : end + 2] == ":"

    def key(self, text: str, line: int):
        if not text:
            raise YamlError("an empty key", line)
        if text[0] in "&*!":
            raise YamlError("anchors, aliases and tags on keys are not supported", line)
        if text[0] in "\"'":
            flow = _Flow(text, line, self.anchors)
            value = flow.value()
            flow.done()
            return value
        return resolve(text)

    def child(self, indent: int, line_no: int, allow_same_indent_seq: bool):
        nxt = self.peek()
        if nxt is None:
            return None
        n, content = nxt
        if n > indent:
            return self.block(n)
        if allow_same_indent_seq and n == indent and self.is_seq(content):
            return self.sequence(n)
        return None

    def value_after(self, rest: str, indent: int, line_no: int, in_mapping: bool):
        if not rest:
            return self.child(indent, line_no, allow_same_indent_seq=in_mapping)
        c = rest[0]
        if c == "!":
            raise YamlError("tags are not supported", line_no)
        if c == "*":
            match = _ANCHOR.match(rest)
            name = match.group(1) if match else ""
            if not name or rest[match.end():].strip():
                raise YamlError("an alias must stand alone", line_no)
            if name not in self.anchors:
                raise YamlError(f"alias *{name} has no anchor before it", line_no)
            return self.anchors[name]
        if c == "&":
            match = _ANCHOR.match(rest)
            if not match:
                raise YamlError("an anchor with no name", line_no)
            value = self.value_after(rest[match.end():].strip(), indent, line_no, in_mapping)
            self.anchors[match.group(1)] = value
            return value
        if c in "|>":
            return self.block_scalar(rest, indent, line_no)
        if c in "[{\"'":
            return self.flow(rest, indent, line_no)
        text = rest
        more = self.continuation(indent)
        if more:
            text = text + more
        return resolve(" ".join(text.split()) if "\n" not in text else text)

    def continuation(self, indent: int) -> str:
        """The rest of a plain scalar written over several lines, folded."""
        pieces: list[str] = []
        blank = 0
        j = self.i
        while j < len(self.lines):
            line = self.lines[j]
            if not line.strip():
                blank += 1
                j += 1
                continue
            n = len(line) - len(line.lstrip(" "))
            if n <= indent:
                break
            pieces.append(("\n" * blank if blank else " ") + line.strip())
            blank = 0
            j += 1
            self.i = j
        return "".join(pieces)

    def flow(self, rest: str, indent: int, line_no: int):
        # A flow collection or a quoted scalar may run over several lines: take lines until it
        # closes. Quoted scalars keep their raw text, since a # inside them is not a comment.
        # self.i already points at the line after the one the value starts on.
        text = rest
        if rest[0] in "\"'":
            raw = self.raw[line_no - 1]
            start = raw.rfind(rest, 0) if rest in raw else -1
            if start == -1:
                start = raw.find(rest[0])
            text = raw[start:]
        while True:
            try:
                flow = _Flow(text, line_no, self.anchors)
                value = flow.value()
                tail = flow.s[flow.i :].strip()
                if tail.startswith("#") or not tail:
                    return value
                flow.done()
                return value
            except YamlError as exc:
                closed = "not closed" not in str(exc)
                if closed or self.i >= len(self.lines):
                    raise
                if rest[0] in "\"'":
                    text = text + "\n" + self.raw[self.i]
                else:
                    text = text + "\n" + self.lines[self.i]
                self.i += 1

    def block_scalar(self, header: str, indent: int, line_no: int) -> str:
        style = header[0]
        chomp = "clip"
        explicit = 0
        for c in header[1:].strip():
            if c == "-":
                chomp = "strip"
            elif c == "+":
                chomp = "keep"
            elif c.isdigit():
                explicit = int(c)
            else:
                raise YamlError(f"bad block scalar header {header!r}", line_no)
        lines: list[str] = []
        content_indent = indent + explicit if explicit else 0
        j = self.i
        while j < len(self.raw):
            line = self.raw[j]
            if not line.strip():
                lines.append("")
                j += 1
                continue
            n = len(line) - len(line.lstrip(" "))
            if not content_indent:
                if n <= indent:
                    break
                content_indent = n
            if n < content_indent:
                break
            lines.append(line[content_indent:])
            j += 1
        self.i = j
        # Trailing blank lines belong to chomping, not to the content.
        trailing = 0
        while lines and lines[-1] == "":
            lines.pop()
            trailing += 1
        if style == "|":
            body = "\n".join(lines)
        else:
            body = ""
            prev_more = False
            for k, line in enumerate(lines):
                more = line.startswith(" ") or line.startswith("\t")
                if k == 0:
                    body = line
                elif line == "":
                    body += "\n"
                elif lines[k - 1] == "":
                    body += line if not (more or prev_more) else "\n" + line
                elif more or prev_more:
                    body += "\n" + line
                else:
                    body += " " + line
                if line != "":
                    prev_more = more
        if not lines:
            return "" if chomp != "keep" else "\n" * trailing
        if chomp == "strip":
            return body
        if chomp == "keep":
            return body + "\n" + "\n" * trailing
        return body + "\n"

    def scalar_lines(self, indent: int):
        nxt = self.peek()
        n, content = nxt
        line_no = self.i + 1
        if content[0] in "[{\"'":
            self.i += 1
            return self.flow(content, indent, line_no)
        if content[0] in "|>":
            self.i += 1
            return self.block_scalar(content, indent, line_no)
        self.i += 1
        return resolve(" ".join((content + self.continuation(indent)).split()))


def _measure(value, depth: int, seen: dict) -> int:
    """Nodes in `value` with every alias expanded; raises YamlError past the depth or node limit."""
    if not isinstance(value, (dict, list)):
        return 1
    if depth > MAX_DEPTH:
        raise YamlError(f"nested more than {MAX_DEPTH} levels deep")
    key = id(value)
    if key not in seen:
        children = value.values() if isinstance(value, dict) else value
        seen[key] = 1 + sum(_measure(child, depth + 1, seen) for child in children)
        if seen[key] > MAX_NODES:
            raise YamlError(f"aliases expand to more than {MAX_NODES} nodes")
    return seen[key]


def load(text: str):
    """Parse one YAML document and return plain Python values."""
    if not isinstance(text, str):
        raise YamlError(f"expected text, not {type(text).__name__}")
    if len(text) > MAX_CHARS:
        raise YamlError(f"the text is longer than {MAX_CHARS} characters")
    if text.startswith("\ufeff"):
        text = text[1:]
    try:
        data = _Parser(text).document()
    except RecursionError:
        raise YamlError(f"nested more than {MAX_DEPTH} levels deep") from None
    if _measure(data, 0, {}) > MAX_NODES:
        raise YamlError(f"aliases expand to more than {MAX_NODES} nodes")
    return data


if __name__ == "__main__":
    import json
    import sys

    if len(sys.argv) < 2 or sys.argv[1] == "-":
        raw = sys.stdin.buffer.read()
    else:
        with open(sys.argv[1], "rb") as handle:
            raw = handle.read()
    source = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig")
    try:
        print(json.dumps(load(source), indent=2, ensure_ascii=False, default=str))
    except YamlError as exc:
        print(f"FAIL {exc}")
        sys.exit(1)
