#!/usr/bin/env python3
"""Build references/powershell-rules.json, the facts powershell-script-check applies.

Reads, from public sources:

- Microsoft's approved verbs page in MicrosoftDocs/PowerShell-Docs (CC BY 4.0): every approved
  verb with its group, alias prefix and the synonyms to avoid, and the reserved verbs;
- PowerShell's InitialSessionState.cs (MIT): the built-in aliases, with the ones PowerShell leaves
  out on Linux and macOS, and the ones PowerShell 7 leaves out;
- PSScriptAnalyzer (MIT): the state-changing verbs and password parameter names its rules use, and
  the description of each rule the check follows;
- the house PowerShell standard (MIT): the sentences behind the house rules.

Every quoted sentence is checked to be on its page. Each source is recorded with its URL, licence
and the sha256 of what was read.

Usage (network needed, from the skill folder):
    python extract/build_powershell_rules.py [--read-date YYYY-MM-DD]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path

PSSA = "https://raw.githubusercontent.com/PowerShell/PSScriptAnalyzer/main"
RULE_DOCS = ["UseApprovedVerbs", "UseSingularNouns", "UseShouldProcessForStateChangingFunctions",
             "AvoidUsingCmdletAliases", "AvoidUsingPlainTextForPassword",
             "AvoidUsingConvertToSecureStringWithPlainText", "AvoidUsingWriteHost",
             "AvoidUsingInvokeExpression",
             "AvoidUsingEmptyCatchBlock", "AvoidGlobalVars"]
SOURCES = {
    "verbs": ("https://raw.githubusercontent.com/MicrosoftDocs/PowerShell-Docs/main/reference/"
              "docs-conceptual/developer/cmdlet/approved-verbs-for-windows-powershell-commands.md",
              "CC BY 4.0", "https://learn.microsoft.com/en-us/powershell/scripting/developer/cmdlet/"
              "approved-verbs-for-windows-powershell-commands"),
    "aliases": ("https://raw.githubusercontent.com/PowerShell/PowerShell/master/src/"
                "System.Management.Automation/engine/InitialSessionState.cs", "MIT", None),
    "pssa_helper": (f"{PSSA}/Engine/Helper.cs", "MIT", None),
    "pssa_password": (f"{PSSA}/Rules/AvoidUsingPlainTextForPassword.cs", "MIT", None),
    "house": ("https://raw.githubusercontent.com/libre-devops/libredevops-dot-org/main/content/docs/"
              "documents/powershell-standards.mdx", "MIT",
              "https://libredevops.org/docs/documents/powershell-standards"),
}
for rule in RULE_DOCS:
    SOURCES[f"rule:{rule}"] = (f"{PSSA}/docs/Rules/{rule}.md", "MIT",
                               "https://learn.microsoft.com/en-us/powershell/utility-modules/"
                               f"psscriptanalyzer/rules/{rule.lower()}")
OUT = Path(__file__).resolve().parent.parent / "references" / "powershell-rules.json"

# The sentences behind the house rules: (id, sentence as written in the house standard).
HOUSE = [
    ("verb-noun", "Every function uses a single approved verb and a singular `PascalCase` noun."),
    ("prefix", "Prefix nouns in a shared module to avoid collisions"),
    ("no-aliases", "**Full cmdlet and parameter names, never aliases.**"),
    ("help", "**Comment-based help on every public function** - `.SYNOPSIS`, `.DESCRIPTION`, "
             "`.PARAMETER`, `.EXAMPLE`, `.OUTPUTS`."),
    ("preamble", "`Set-StrictMode -Version Latest` and `$ErrorActionPreference = 'Stop'` at the top of every "
                 "script and in the `begin` block of every module-level function."),
    ("cmdletbinding", "Use `[CmdletBinding()]` on every non-trivial function."),
    ("typed-parameters", "Constrain parameters with `[ValidateSet]`, `[ValidatePattern]`, `[ValidateRange]`, "
                         "and strong types - validation belongs at the boundary, not in the body."),
    ("should-process", "Any function that deletes, overwrites, or mutates external state declares "
                       "`SupportsShouldProcess` and gates the mutation behind `$PSCmdlet.ShouldProcess()`."),
    ("secrets", "Secrets are `SecureString`/`PSCredential` in memory and come from Key Vault (via managed "
                "identity) or `Microsoft.PowerShell.SecretManagement` - never plaintext literals"),
    ("invoke-expression", "Never build a command or script block from untrusted input and run it"),
    ("empty-catch", "**Bare `catch {}` that swallows the error** - hides failures that must propagate."),
    ("format-inside", "**Formatting inside functions (`Format-Table`/`Format-List`)**"),
    ("silently-continue", "**`-ErrorAction SilentlyContinue` applied broadly**"),
    ("dollar-question", "**Gating control flow on `$?`**"),
    ("backtick", "Backtick line continuation - fragile, trailing-whitespace bugs"),
    ("pin-modules", "Pin module versions (an unpinned `Install-Module Az` is non-reproducible and a "
                    "supply-chain risk)"),
    ("write-host", "**`Write-Host` for data or log lines** - it writes to the host, cannot be captured, "
                   "redirected, or suppressed"),
]
VERBS_QUOTES = [
    ("no-synonyms", "Don't use a synonym of an approved verb. For example, always use `Remove`, never use "
                    "`Delete` or `Eliminate`."),
    ("reserved-verbs", "Don't use the following reserved verbs or aliases."),
]


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "powershell-rules-extractor"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def ticks(cell: str) -> list[str]:
    return re.findall(r"`([^`]+)`", cell)


def verbs(text: str) -> tuple[dict, list[str]]:
    found: dict[str, dict] = {}
    group = None
    columns: list[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            group = line[3:].strip()
            columns = []
            continue
        if not line.startswith("|") or not group or not group.endswith("Verbs"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not columns:
            columns = [c.lower() for c in cells]
            continue
        m = re.match(r"\[`(\w+)`\]\[\d+\]\s*\(`([^`]+)`\)", cells[0])
        if not m:
            continue
        synonyms_column = next((i for i, c in enumerate(columns) if c.startswith("synonyms")), None)
        synonyms = ticks(cells[synonyms_column]) if synonyms_column is not None else []
        found[m.group(1)] = {"group": group.removesuffix(" Verbs"), "alias_prefix": m.group(2),
                             "synonyms_to_avoid": synonyms}
    reserved_block = text.split("Don't use the following reserved verbs or aliases.")[1].split("\n\n")[0]
    reserved = re.findall(r"^\s*- `(\w+)` \(`\w+`\)", reserved_block, re.M)
    if len(found) < 90 or not reserved:
        raise SystemExit(f"read {len(found)} verbs and {len(reserved)} reserved: the page has changed")
    return found, reserved


def aliases(text: str) -> list[dict]:
    start = text.index("internal static SessionStateAliasEntry[] BuiltInAliases")
    end = text.index("return builtInAliases.ToArray();", start)
    stack: list[str] = []
    out = []
    for line in text[start:end].splitlines():
        s = line.strip()
        if s.startswith("#if"):
            stack.append(s)
        elif s.startswith("#endif"):
            stack.pop()
        elif s.startswith("#el"):
            raise SystemExit("an #else in the alias table: teach the extract what it means")
        else:
            m = re.search(r'new SessionStateAliasEntry\("([^"]+)",\s*"([^"]+)"', s)
            if m:
                where = "all"
                if "#if !UNIX" in stack:
                    where = "windows"
                if "#if !CORECLR" in stack:
                    where = "windows-powershell"
                out.append({"alias": m.group(1), "command": m.group(2), "where": where})
    if len(out) < 120:
        raise SystemExit(f"read {len(out)} aliases: the source has changed")
    return out


def state_changing(text: str) -> list[str]:
    block = text.split("string[] stateChangingVerbs")[1].split("};")[0]
    found = [v.rstrip("-") for v in re.findall(r'"(\w+-)"', block)]
    if not found:
        raise SystemExit("the state-changing verb list has moved")
    return found


def password_names(text: str) -> list[str]:
    m = re.search(r"List<String> passwords = new List<String>\(\) \{([^}]+)\}", text)
    if not m:
        raise SystemExit("the password name list has moved")
    return re.findall(r'"(\w+)"', m.group(1))


def rule_sentence(text: str) -> str:
    body = text.split("## Description", 1)[1].strip()
    paragraph = re.sub(r"\[([^\]]+)\]\[\d+\]", r"\1", flat(body.split("\n\n")[0]))
    return paragraph.split(". ")[0].rstrip(".") + "."


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--read-date", default=dt.date.today().isoformat())
    args = parser.parse_args()
    raw = {key: fetch(url) for key, (url, _, _) in SOURCES.items()}
    text = {key: value.decode("utf-8-sig") for key, value in raw.items()}

    quotes = {}
    for quote_id, sentence in HOUSE:
        if flat(sentence) not in flat(text["house"]):
            raise SystemExit(f"{quote_id}: the sentence is not in the house standard any more")
        quotes[quote_id] = {"source": "house", "quote": sentence}
    for quote_id, sentence in VERBS_QUOTES:
        if flat(sentence) not in flat(text["verbs"]):
            raise SystemExit(f"{quote_id}: the sentence is not on the verbs page any more")
        quotes[quote_id] = {"source": "verbs", "quote": sentence}
    for rule in RULE_DOCS:
        quotes[rule] = {"source": f"rule:{rule}", "quote": rule_sentence(text[f"rule:{rule}"])}

    approved, reserved = verbs(text["verbs"])
    data = {
        "name": "PowerShell script rules",
        "read": args.read_date,
        "extracted_by": "extract/build_powershell_rules.py",
        "sources": {key: {"url": url, "page": page, "licence": licence,
                          "sha256": hashlib.sha256(raw[key]).hexdigest()}
                    for key, (url, licence, page) in SOURCES.items()},
        "verbs": approved,
        "reserved_verbs": reserved,
        "state_changing_verbs": state_changing(text["pssa_helper"]),
        "password_names": password_names(text["pssa_password"]),
        "aliases": aliases(text["aliases"]),
        "quotes": quotes,
    }
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT}: {len(approved)} verbs, {len(reserved)} reserved, {len(data['aliases'])} aliases, "
          f"{len(quotes)} quotes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
