"""Check PowerShell against the approved verbs, PSScriptAnalyzer rules and the house standard.

Usage: python check_powershell.py PATH [PATH ...] [--prefix PREFIX] [--kind script|module]

PATH is a .ps1 or .psm1 file, or a Markdown or text file holding PowerShell (each ```powershell,
```pwsh or ```ps1 block is checked on its own; with no block the whole file is PowerShell).
--prefix is the noun prefix exported functions carry. --kind decides the preamble rule: a script
sets strict mode at the top, a module sets it in each function (default: module for .psm1).

Reads the code with the standard library, without PowerShell: comments and strings are masked,
functions and their param blocks are found by brace matching, and commands are words in command
position. Prints FAIL, CHECK and INFO lines, then "Passes:" with the checks that found nothing.
Exit code 0 with no FAIL, 1 with any FAIL, 2 when nothing could be read.
"""

from __future__ import annotations

import argparse
import bisect
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inputs import InputError, emit, read_text  # noqa: E402

REFS = Path(__file__).resolve().parent.parent / "references"
RULES = json.loads((REFS / "powershell-rules.json").read_text(encoding="utf-8"))
QUOTES = RULES["quotes"]
VERBS = {v.lower(): v for v in RULES["verbs"]}
RESERVED = {v.lower(): v for v in RULES["reserved_verbs"]}
STATE_CHANGING = {v.lower() for v in RULES["state_changing_verbs"]}
PASSWORD_NAMES = [n.lower() for n in RULES["password_names"]]
ALIASES = {a["alias"].lower(): a for a in RULES["aliases"]}
SYNONYMS: dict[str, list[str]] = {}
for _verb, _facts in RULES["verbs"].items():
    for _synonym in _facts["synonyms_to_avoid"]:
        if _synonym.lower() not in VERBS:
            SYNONYMS.setdefault(_synonym.lower(), []).append(_verb)

GROUPS = [
    "naming",
    "binding and help",
    "parameters",
    "should process",
    "preamble",
    "secrets",
    "aliases",
    "output and errors",
]
KEYWORDS = {
    "begin",
    "process",
    "end",
    "clean",
    "dynamicparam",
    "param",
    "function",
    "filter",
    "workflow",
    "if",
    "elseif",
    "else",
    "switch",
    "foreach",
    "for",
    "while",
    "do",
    "until",
    "try",
    "catch",
    "finally",
    "trap",
    "throw",
    "return",
    "break",
    "continue",
    "exit",
    "data",
    "class",
    "enum",
    "using",
    "in",
    "hidden",
    "static",
    "configuration",
    "parallel",
    "sequence",
    "inlinescript",
    "default",
    "base",
}
# Commands with a state-changing verb that change nothing outside the session.
SESSION_ONLY = {
    "set-strictmode",
    "set-variable",
    "new-variable",
    "remove-variable",
    "set-location",
    "new-object",
    "new-timespan",
    "new-guid",
    "start-sleep",
    "set-alias",
    "new-alias",
    "update-typedata",
    "update-formatdata",
    "set-psdebug",
    "update-list",
}
SECRET_NAME = re.compile(
    r"(password|passwd|passphrase|secret|token|apikey|api_key|clientsecret|"
    r"connectionstring|accountkey|sastoken)",
    re.I,
)
NOT_SECRET = re.compile(
    r"(name|type|path|uri|url|id|file|version|expiry|expiration|length|count|"
    r"lifetime|endpoint)$",
    re.I,
)
LITERAL_SECRET = re.compile(
    r"AccountKey=|SharedAccessSignature=|[?&]sig=[^&\s'\"]+|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    re.I,
)
CMD = re.compile(r"(?m)(?P<pre>^|\|\||&&|\||;|\{|\(|=|&)[ \t]*(?P<word>[A-Za-z_][\w-]*|[?%](?=[\s{]))")
HELP_KEYWORD = re.compile(
    r"(?im)^\s*#?\s*\.(SYNOPSIS|DESCRIPTION|PARAMETER|EXAMPLE|OUTPUTS|INPUTS|NOTES|"
    r"LINK|COMPONENT|ROLE|FUNCTIONALITY)\b[ \t]*([\w-]*)"
)
FENCE = re.compile(r"(?ms)^```(?:powershell|pwsh|ps1|ps|posh)[ \t]*\n(.*?)^```")


def quote(rule: str) -> str:
    return f' [{rule}: "{QUOTES[rule]["quote"]}"]'


class Report:
    """Findings in a fixed order (FAIL, CHECK, INFO), then the groups that found nothing."""

    def __init__(self) -> None:
        self.lines: dict[str, list[str]] = {"FAIL": [], "CHECK": [], "INFO": []}
        self.dirty: set[str] = set()

    def add(self, level: str, group: str | None, where: str, message: str) -> None:
        line = f"{level} {where}: {message}"
        if line not in self.lines[level]:
            self.lines[level].append(line)
        if group and level != "INFO":
            self.dirty.add(group)

    def emit(self) -> int:
        for level in ("FAIL", "CHECK", "INFO"):
            for line in self.lines[level]:
                emit(line)
        clean = [g for g in GROUPS if g not in self.dirty]
        emit("Passes: " + (", ".join(clean) if clean else "none"))
        return 1 if self.lines["FAIL"] else 0


# ---------------------------------------------------------------- reading


def end_single(text: str, i: int) -> int:
    """The index after the closing quote, or len(text) + 1 when the string is not closed."""
    j = i + 1
    while j < len(text):
        if text[j] == "'":
            if text[j + 1 : j + 2] == "'":
                j += 2
                continue
            return j + 1
        j += 1
    return len(text) + 1  # not closed


def end_double(text: str, i: int) -> int:
    j = i + 1
    while j < len(text):
        c = text[j]
        if c == "`":
            j += 2
            continue
        if c == '"':
            if text[j + 1 : j + 2] == '"':
                j += 2
                continue
            return j + 1
        if text.startswith("$(", j):
            j = end_subexpression(text, j + 2)
            continue
        j += 1
    return len(text) + 1  # not closed


def end_subexpression(text: str, j: int) -> int:
    depth = 1
    while j < len(text):
        c = text[j]
        if c == "'":
            j = end_single(text, j)
            continue
        if c == '"':
            j = end_double(text, j)
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    return len(text) + 1  # not closed


@dataclass
class Source:
    """One piece of PowerShell: its text, the text with comments and strings blanked, and where they were."""

    name: str
    text: str
    kind: str
    code: str = ""
    comments: list = field(default_factory=list)
    strings: list = field(default_factory=list)
    newlines: list = field(default_factory=list)
    unclosed: list = field(default_factory=list)

    def __post_init__(self) -> None:
        out = list(self.text)
        text, n, i = self.text, len(self.text), 0

        def blank(a: int, b: int) -> None:
            for k in range(a, b):
                if out[k] != "\n":
                    out[k] = " "

        while i < n:
            c = text[i]
            if text.startswith("<#", i):
                j = text.find("#>", i + 2)
                if j == -1:
                    self.unclosed.append((i, "a <# block comment"))
                j = n if j == -1 else j + 2
                self.comments.append((i, j, text[i:j]))
                blank(i, j)
            elif c == "#" and (i == 0 or text[i - 1] in " \t\r\n;(){}|"):
                j = text.find("\n", i)
                j = n if j == -1 else j
                self.comments.append((i, j, text[i:j]))
                blank(i, j)
            elif (
                c == "@"
                and text[i + 1 : i + 2] in ("'", '"')
                and text[i + 2 : i + 4].lstrip("\r")[:1] == "\n"
            ):
                m = re.compile(r"\n" + re.escape(text[i + 1]) + "@").search(text, i + 2)
                if not m:
                    self.unclosed.append((i, "a here-string"))
                j = m.end() if m else n
                self.strings.append((i, j, text[i:j]))
                blank(i + 2, j - 2 if m else j)
            elif c in ("'", '"'):
                j = end_single(text, i) if c == "'" else end_double(text, i)
                if j > n:
                    self.unclosed.append((i, "a quoted string"))
                    j = n
                    blank(i + 1, n)
                else:
                    blank(i + 1, j - 1)
                self.strings.append((i, j, text[i:j]))
            elif c == "`":
                j = i + 2
            else:
                j = i + 1
            i = max(j, i + 1)
        self.code = "".join(out)
        self.newlines = [k for k, ch in enumerate(text) if ch == "\n"]

    def line(self, offset: int) -> int:
        return bisect.bisect_right(self.newlines, offset - 1) + 1

    def where(self, offset: int, what: str = "") -> str:
        return f"{self.name}:{self.line(offset)}" + (f" {what}" if what else "")

    def string_at(self, offset: int) -> str | None:
        for start, _, raw in self.strings:
            if start == offset:
                return raw
            if start > offset:
                break
        return None


def match_close(code: str, i: int) -> int:
    """i is at an opening bracket; returns the index of its partner (strings are already blank)."""
    pairs = {"(": ")", "[": "]", "{": "}"}
    stack = [pairs[code[i]]]
    j = i + 1
    while j < len(code) and stack:
        c = code[j]
        if c in pairs:
            stack.append(pairs[c])
        elif c in ")]}" and c == stack[-1]:
            stack.pop()
        j += 1
    return j - 1


@dataclass
class Param:
    name: str
    type: str | None
    attributes: list[str]
    default: str | None
    offset: int


@dataclass
class Function:
    name: str
    offset: int
    body_start: int
    body_end: int
    params: list[Param] = field(default_factory=list)
    attributes: list[str] = field(default_factory=list)
    has_param_block: bool = False
    help: dict = field(default_factory=dict)

    @property
    def verb(self) -> str:
        return self.name.split("-", 1)[0] if "-" in self.name else ""

    @property
    def noun(self) -> str:
        return self.name.split("-", 1)[1] if "-" in self.name else self.name


def skip_attributes(src: Source, i: int, end: int) -> tuple[int, list[str]]:
    """Skips whitespace, using lines and [attributes] from i; returns the next index and the attributes."""
    code, attributes = src.code, []
    while i < end:
        m = re.compile(r"\s+|using\s+[^\n]*\n", re.I).match(code, i)
        if m and m.end() > i:
            i = m.end()
            continue
        if code[i] == "[":
            close = match_close(code, i)
            attributes.append(src.text[i : close + 1])
            i = close + 1
            continue
        break
    return i, attributes


def parse_params(src: Source, start: int, end: int) -> list[Param]:
    """Parameters between start and end (inside the param parentheses)."""
    code, pieces, depth, last = src.code, [], 0, start
    for k in range(start, end):
        c = code[k]
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif c == "," and depth == 0:
            pieces.append((last, k))
            last = k + 1
    pieces.append((last, end))
    params = []
    for a, b in pieces:
        i, attributes = skip_attributes(src, a, b)
        m = re.compile(r"\$(?:\w+:)?(\w+)").match(code, i)
        if not m:
            continue
        types = [x[1:-1].strip() for x in attributes if "(" not in x]
        rest = code[m.end() : b]
        default = None
        eq = rest.find("=")
        if eq != -1:
            default = src.text[m.end() + eq + 1 : b].strip()
        params.append(
            Param(
                m.group(1),
                types[-1] if types else None,
                [x for x in attributes if "(" in x],
                default,
                m.start(),
            )
        )
    return params


def help_keywords(text: str) -> dict:
    found: dict[str, list[str]] = {}
    for m in HELP_KEYWORD.finditer(text):
        found.setdefault(m.group(1).upper(), []).append(m.group(2))
    return found


def comments_before(src: Source, offset: int) -> str:
    """The comment block that ends just before offset, with at most one blank line between."""
    texts = []
    pos = offset
    for start, end, raw in reversed(src.comments):
        if end > pos:
            continue
        gap = src.text[end:pos]
        if gap.strip() or gap.count("\n") > 2:
            break
        texts.insert(0, raw)
        pos = start
    return "\n".join(texts)


def find_functions(src: Source) -> list[Function]:
    found = []
    pattern = re.compile(
        r"(?i)(?<![\w$-])(function|filter)\s+(?:(?:global|script|local|private):)?"
        r"([\w][\w-]*)\s*(\()?"
    )
    for m in pattern.finditer(src.code):
        i = m.end()
        inline = []
        if m.group(3):
            close = match_close(src.code, m.end() - 1)
            inline = parse_params(src, m.end(), close)
            i = close + 1
        brace = src.code.find("{", i)
        if brace == -1 or src.code[i:brace].strip():
            continue
        end = match_close(src.code, brace)
        fn = Function(m.group(2), m.start(), brace + 1, end, params=inline)
        j, fn.attributes = skip_attributes(src, fn.body_start, end)
        pm = re.compile(r"(?i)param\s*\(").match(src.code, j)
        if pm:
            close = match_close(src.code, pm.end() - 1)
            fn.params = parse_params(src, pm.end(), close)
            fn.has_param_block = True
        inside = "\n".join(raw for s, e, raw in src.comments if fn.body_start <= s < end)
        fn.help = help_keywords(comments_before(src, m.start()) + "\n" + inside)
        found.append(fn)
    return found


def commands(src: Source, start: int = 0, end: int | None = None):
    """(offset, word, pre) for each word in command position."""
    end = len(src.code) if end is None else end
    for m in CMD.finditer(src.code, start, end):
        word = m.group("word")
        after = src.code[m.end("word") : m.end("word") + 40]
        if re.match(r"\s*=(?!=)", after) or after.startswith(":"):
            continue
        low = word.lower()
        if low in KEYWORDS and not (m.group("pre") == "|" and low == "foreach"):
            continue
        yield m.start("word"), word, m.group("pre")


def statement(src: Source, offset: int) -> str:
    """The original text from offset to the end of the statement, following backtick continuations."""
    end = offset
    while True:
        nl = src.code.find("\n", end)
        if nl == -1:
            end = len(src.code)
            break
        if src.code[:nl].rstrip(" \t\r").endswith("`"):
            end = nl + 1
            continue
        end = nl
        break
    for sep in (";", "|"):
        k = src.code.find(sep, offset, end)
        if k != -1:
            end = k
    return src.text[offset:end]


# ---------------------------------------------------------------- checks


def owner(functions: list[Function], offset: int) -> Function | None:
    inside = [f for f in functions if f.body_start <= offset < f.body_end]
    return max(inside, key=lambda f: f.body_start) if inside else None


def check_naming(src: Source, fn: Function, exported: bool, prefix: str | None, report: Report) -> None:
    where = src.where(fn.offset, fn.name)
    if not fn.verb:
        report.add("FAIL", "naming", where, "not Verb-Noun" + quote("verb-noun"))
        return
    low = fn.verb.lower()
    if low in RESERVED:
        report.add("FAIL", "naming", where, f"{fn.verb} is a reserved verb" + quote("reserved-verbs"))
    elif low not in VERBS:
        hint = SYNONYMS.get(low)
        use = f": use {' or '.join(hint)}" if hint else ": run Get-Verb for the list"
        report.add(
            "FAIL", "naming", where, f"{fn.verb} is not an approved verb{use}" + quote("UseApprovedVerbs")
        )
    elif VERBS[low] != fn.verb:
        report.add("CHECK", "naming", where, f"write the verb as {VERBS[low]}")
    noun = fn.noun
    if not re.fullmatch(r"[A-Z][A-Za-z0-9]*", noun):
        report.add("CHECK", "naming", where, "the noun is not PascalCase" + quote("verb-noun"))
    last = re.findall(r"[A-Z][a-z0-9]*|[a-z0-9]+", noun)
    word = last[-1] if last else noun
    if word.endswith("s") and not word.endswith(("ss", "us", "is")):
        report.add("CHECK", "naming", where, f"{noun} looks plural" + quote("UseSingularNouns"))
    if prefix and not noun.startswith(prefix):
        level = "FAIL" if exported and src.kind == "module" else "CHECK"
        report.add(level, "naming", where, f"the noun does not start with {prefix}" + quote("prefix"))


def check_binding_and_help(src: Source, fn: Function, report: Report) -> None:
    where = src.where(fn.offset, fn.name)
    if not any(re.match(r"\[\s*CmdletBinding\b", a, re.I) for a in fn.attributes):
        report.add("FAIL", "binding and help", where, "no [CmdletBinding()]" + quote("cmdletbinding"))
    if fn.params and not fn.has_param_block:
        report.add("FAIL", "binding and help", where, "parameters after the name: use a param() block")
    missing = [k for k in ("SYNOPSIS", "DESCRIPTION", "EXAMPLE") if k not in fn.help]
    if missing:
        report.add(
            "FAIL",
            "binding and help",
            where,
            "help has no " + ", ".join(f".{k}" for k in missing) + quote("help"),
        )
    documented = {p.lower() for p in fn.help.get("PARAMETER", [])}
    for p in fn.params:
        if p.name.lower() not in documented:
            report.add(
                "FAIL",
                "binding and help",
                src.where(p.offset, f"{fn.name} -{p.name}"),
                "no .PARAMETER help" + quote("help"),
            )
    if fn.help and "OUTPUTS" not in fn.help:
        report.add("CHECK", "binding and help", where, "help has no .OUTPUTS" + quote("help"))


def check_params(src: Source, owner_name: str, params: list[Param], report: Report) -> None:
    for p in params:
        where = src.where(p.offset, f"{owner_name} -{p.name}")
        ptype = (p.type or "").lower().removeprefix("system.").removesuffix("[]")
        if not p.type:
            report.add("FAIL", "parameters", where, "no type" + quote("typed-parameters"))
        if any(n in p.name.lower() for n in PASSWORD_NAMES) and ptype in ("", "string", "object"):
            report.add(
                "FAIL",
                "parameters",
                where,
                f"typed {p.type or 'object'}: use [SecureString] or "
                "[PSCredential]" + quote("AvoidUsingPlainTextForPassword"),
            )
        if p.default and SECRET_NAME.search(p.name) and not NOT_SECRET.search(p.name):
            raw = p.default.strip()
            if raw[:1] in ("'", '"') and len(raw) > 2 and "$" not in raw:
                report.add("FAIL", "secrets", where, "a literal default for a secret" + quote("secrets"))


def check_should_process(src: Source, fn: Function, functions: list[Function], report: Report) -> None:
    where = src.where(fn.offset, fn.name)
    binding = next((a for a in fn.attributes if re.match(r"\[\s*CmdletBinding\b", a, re.I)), "")
    supports = bool(re.search(r"SupportsShouldProcess(?!\s*=\s*\$false)", binding, re.I))
    body = src.code[fn.body_start : fn.body_end]
    calls_it = re.search(r"\$PSCmdlet\.Should(Process|Continue)\s*\(", body, re.I)
    if fn.verb.lower() in STATE_CHANGING and not supports:
        report.add(
            "FAIL",
            "should process",
            where,
            f"{fn.verb} changes state but there is no "
            "SupportsShouldProcess" + quote("UseShouldProcessForStateChangingFunctions"),
        )
    if supports and not calls_it:
        report.add(
            "FAIL",
            "should process",
            where,
            "SupportsShouldProcess without a $PSCmdlet.ShouldProcess() gate" + quote("should-process"),
        )
    if not supports and fn.verb.lower() not in STATE_CHANGING:
        for offset, word, _ in commands(src, fn.body_start, fn.body_end):
            if owner(functions, offset) is not fn or "-" not in word:
                continue
            if word.split("-")[0].lower() in STATE_CHANGING and word.lower() not in SESSION_ONLY:
                report.add(
                    "CHECK",
                    "should process",
                    src.where(offset, fn.name),
                    f"calls {word} without SupportsShouldProcess" + quote("should-process"),
                )


def check_preamble(src: Source, functions: list[Function], report: Report) -> None:
    top = list(src.code)
    for fn in functions:
        for k in range(fn.offset, min(fn.body_end + 1, len(top))):
            if top[k] != "\n":
                top[k] = " "
    top_code = "".join(top)
    strict = re.compile(r"(?i)Set-StrictMode\s+-Version\s+Latest")
    preference = re.compile(r"(?i)\$ErrorActionPreference\s*=")
    if src.kind == "script":
        if not strict.search(top_code):
            report.add(
                "FAIL",
                "preamble",
                src.where(0, "script"),
                "no Set-StrictMode -Version Latest at the top" + quote("preamble"),
            )
        if not preference.search(top_code):
            report.add(
                "FAIL",
                "preamble",
                src.where(0, "script"),
                "no $ErrorActionPreference at the top" + quote("preamble"),
            )
        return
    for fn in functions:
        body = src.code[fn.body_start : fn.body_end]
        missing = [
            x
            for x, rx in (("Set-StrictMode -Version Latest", strict), ("$ErrorActionPreference", preference))
            if not rx.search(body)
        ]
        if missing:
            report.add(
                "CHECK",
                "preamble",
                src.where(fn.offset, fn.name),
                "no " + " or ".join(missing) + " in the function" + quote("preamble"),
            )


def check_secrets(src: Source, report: Report) -> None:
    for m in re.finditer(r"(?<![\w-])\$?(?:\w+:)?(\w+)\s*=\s*(?=['\"@])", src.code):
        name = m.group(1)
        raw = src.string_at(m.end())
        if raw and SECRET_NAME.search(name) and not NOT_SECRET.search(name) and literal(raw):
            report.add("FAIL", "secrets", src.where(m.start(), name), "a literal secret" + quote("secrets"))
    for m in re.finditer(r"(?<![\w-])-(\w+):?\s*(?=['\"])", src.code):
        raw = src.string_at(m.end())
        if raw and SECRET_NAME.search(m.group(1)) and not NOT_SECRET.search(m.group(1)) and literal(raw):
            report.add(
                "FAIL",
                "secrets",
                src.where(m.start(), f"-{m.group(1)}"),
                "a literal secret passed as a parameter" + quote("secrets"),
            )
    for start, _, raw in src.strings:
        if LITERAL_SECRET.search(raw):
            report.add(
                "FAIL",
                "secrets",
                src.where(start),
                "a literal key, signature or private key" + quote("secrets"),
            )
    for offset, word, _ in commands(src):
        plain = re.search(r"-AsPlainText", statement(src, offset), re.I)
        if word.lower() == "convertto-securestring" and plain:
            report.add(
                "FAIL",
                "secrets",
                src.where(offset, word),
                "-AsPlainText puts the secret in the "
                "script" + quote("AvoidUsingConvertToSecureStringWithPlainText"),
            )


def literal(raw: str) -> bool:
    body = raw.strip("@'\"\r\n")
    return bool(body.strip()) and not (raw.startswith(('"', '@"')) and "$" in body)


def check_aliases(src: Source, report: Report) -> None:
    for offset, word, pre in commands(src):
        low = word.lower()
        if low in ("?", "%") and pre != "|":
            continue
        alias = ALIASES.get(low)
        if not alias:
            continue
        where = {
            "all": "",
            "windows": " on Windows only: Linux and macOS run the native command",
            "windows-powershell": " in Windows PowerShell 5.1 only: PowerShell 7 does not define it",
        }
        report.add(
            "FAIL",
            "aliases",
            src.where(offset, word),
            f"an alias for {alias['command']}{where[alias['where']]}" + quote("AvoidUsingCmdletAliases"),
        )


def check_output_and_errors(src: Source, functions: list[Function], report: Report) -> None:
    group = "output and errors"
    for offset, word, _ in commands(src):
        low = word.lower()
        fn = owner(functions, offset)
        if low == "write-host" and not (fn and fn.verb.lower() == "show"):
            report.add(
                "CHECK",
                group,
                src.where(offset, word),
                "Write-Host cannot be captured: use "
                "Write-Output for data, Write-Information or Write-Verbose for logs"
                + quote("AvoidUsingWriteHost"),
            )
        elif low in ("invoke-expression", "iex"):
            text = statement(src, offset)
            level = "FAIL" if "$" in text else "CHECK"
            report.add(
                level, group, src.where(offset, word), "runs a string as code" + quote("invoke-expression")
            )
        elif low.startswith("format-") and fn:
            report.add(
                "CHECK",
                group,
                src.where(offset, word),
                "formats inside a function: return objects" + quote("format-inside"),
            )
        elif low in ("install-module", "install-psresource") and not re.search(
            r"-(RequiredVersion|Version)\b", statement(src, offset), re.I
        ):
            report.add("CHECK", group, src.where(offset, word), "no exact version" + quote("pin-modules"))
    for m in re.finditer(r"(?i)\bcatch\b\s*(?:\[[^\]]*\]\s*(?:,\s*)?)*\{\s*\}", src.code):
        report.add(
            "FAIL",
            group,
            src.where(m.start(), "catch"),
            "an empty catch block" + quote("AvoidUsingEmptyCatchBlock") + quote("empty-catch"),
        )
    for m in re.finditer(r"(?i)-(ErrorAction|ea):?\s+(SilentlyContinue|0)\b", src.code):
        report.add(
            "CHECK",
            group,
            src.where(m.start(), "-ErrorAction"),
            "SilentlyContinue hides every error, not only the expected one" + quote("silently-continue"),
        )
    for m in re.finditer(r"\$\?", src.code):
        report.add(
            "CHECK",
            group,
            src.where(m.start(), "$?"),
            "use try and catch, or $LASTEXITCODE" + quote("dollar-question"),
        )
    for m in re.finditer(r"(?i)\$global:\w+\s*=(?!=)", src.code):
        report.add(
            "CHECK",
            group,
            src.where(m.start(), m.group(0).split("=")[0].strip()),
            "sets a global variable" + quote("AvoidGlobalVars"),
        )
    for m in re.finditer(r"(?m)`[ \t]*\r?$", src.code):
        report.add(
            "CHECK",
            group,
            src.where(m.start(), "`"),
            "a backtick line continuation: splat instead" + quote("backtick"),
        )


def exported_names(src: Source, functions: list[Function]) -> set[str]:
    m = re.search(r"(?is)Export-ModuleMember\b(.*?)(?:\n\s*\n|\Z)", src.text)
    if not m or "-function" not in m.group(1).lower():
        return {f.name for f in functions}
    names = re.findall(r"[\w*][\w*-]*-[\w*]+", m.group(1).split("-Variable")[0].split("-Alias")[0])
    if any("*" in n for n in names):
        return {f.name for f in functions}
    return set(names)


def check_source(src: Source, prefix: str | None, report: Report) -> None:
    for offset, what in src.unclosed:
        report.add(
            "FAIL",
            None,
            src.where(offset),
            f"{what} that is never closed: the rest of the file reads as part of it, so it was not checked",
        )
        report.dirty.update(GROUPS)
    functions = find_functions(src)
    exported = exported_names(src, functions) if src.kind == "module" else set()
    for fn in functions:
        check_naming(src, fn, fn.name in exported, prefix, report)
        check_binding_and_help(src, fn, report)
        check_params(src, fn.name, fn.params, report)
        check_should_process(src, fn, functions, report)
    j, _ = skip_attributes(src, 0, len(src.code))
    pm = re.compile(r"(?i)param\s*\(").match(src.code, j)
    if pm:
        check_params(src, "script", parse_params(src, pm.end(), match_close(src.code, pm.end() - 1)), report)
    check_preamble(src, functions, report)
    check_secrets(src, report)
    check_aliases(src, report)
    check_output_and_errors(src, functions, report)
    report.add("INFO", None, src.name, f"{src.kind}, {len(functions)} function(s)")


def sources(path: Path, kind: str | None) -> list[Source]:
    text = read_text(path)
    default = kind or ("module" if path.suffix.lower() == ".psm1" else "script")
    if path.suffix.lower() in (".md", ".txt", ".markdown"):
        blocks = FENCE.findall(text)
        if blocks:
            return [Source(f"{path.name} block {n}", b, default) for n, b in enumerate(blocks, 1)]
    return [Source(path.name, text, default)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("paths", nargs="+", help=".ps1, .psm1, or Markdown or text holding PowerShell")
    parser.add_argument("--prefix", help="the noun prefix exported functions carry")
    parser.add_argument("--kind", choices=["script", "module"], help="default: module for .psm1, else script")
    args = parser.parse_args(argv)
    report = Report()
    found: list[Source] = []
    for raw in args.paths:
        path = Path(raw)
        try:
            found.extend(sources(path, args.kind))
        except (OSError, InputError) as exc:
            report.add("FAIL", None, raw, f"cannot read it: {exc}")
        except RecursionError:
            report.add("FAIL", None, raw, "cannot read it: strings and subexpressions nest too deeply")
    if not found:
        report.emit()
        return 2
    report.add(
        "INFO",
        None,
        "rules",
        f"read {RULES['read']} from Microsoft's approved verbs page, "
        "PowerShell's alias table, PSScriptAnalyzer and the house PowerShell standard",
    )
    for src in found:
        try:
            check_source(src, args.prefix, report)
        except RecursionError:
            report.add("FAIL", None, src.name, "the checks stopped: blocks nest too deeply")
            report.dirty.update(GROUPS)
    report.add(
        "INFO",
        None,
        "not assessed",
        "parse errors, whether each cmdlet and parameter exists, and "
        "PSScriptAnalyzer's other rules: run Invoke-ScriptAnalyzer and Invoke-Pester",
    )
    return report.emit()


if __name__ == "__main__":
    sys.exit(main())
