#!/usr/bin/env python3
"""Build references/exclusion-rules.json, the facts mde-exclusion-check applies.

Reads Microsoft's Defender for Endpoint pages from Microsoft Learn as Markdown (the
MicrosoftDocs/defender-docs repository they were published from returned 404 on 20 December 2026):

- the exclusions to avoid: folders, extensions and processes on Windows, Linux and macOS;
- the Defender Antivirus exclusions overview: wildcard limits, contextual exclusion keywords, and
  the system environment variables with what each resolves to under LocalSystem;
- the Windows Server page: built-in and automatic server role exclusions;
- the attack surface reduction overview: which rules honour antivirus file and folder exclusions;
- the Linux and macOS exclusions pages: exclusion types and wildcards.

Only facts are kept: paths, extensions, process names, variables and what they resolve to, limits,
keywords, ASR rule names, server role lists, page titles and section headings. No sentence of the
pages is stored. The licence of their text cannot be confirmed (see LICENCE), so each rule the
check applies is stated in our own words, with the page and the section that hold it. The build
stops when a section is missing, when a short phrase that marks the rule is no longer in its
section, or when a list comes back short.

Usage (from the skill folder):
    python extract/build_exclusion_rules.py [--read-date YYYY-MM-DD]       # network needed
    python extract/build_exclusion_rules.py --pages DIR --read-date DATE   # saved <page>.md files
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

LEARN = "https://learn.microsoft.com/en-us/defender-endpoint"
PAGES = {
    "avoid": "defender-endpoint-exclusions-common-mistakes",
    "overview": "microsoft-defender-antivirus-exclusions-overview",
    "server": "microsoft-defender-antivirus-exclusions-windows-server",
    "asr": "attack-surface-reduction-rules-overview",
    "linux": "linux-exclusions",
    "macos": "mac-exclusions",
}
LICENCE = (
    "Microsoft Learn content, (c) Microsoft. The page names MicrosoftDocs/defender-docs (CC BY 4.0) "
    "as its source, but that repository returned 404 on 20 December 2026, and the Microsoft Learn "
    "terms of use (https://learn.microsoft.com/en-us/legal/termsofuse) default to personal, "
    "non-commercial use. So only facts about the product are recorded, and none of the page's text"
)
OUT = Path(__file__).resolve().parent.parent / "references" / "exclusion-rules.json"
NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8}
TITLE_SUFFIX = " - Microsoft Defender for Endpoint"
# Our short names for the pages, used when the check cites one.
SHORT = {
    "avoid": "Exclusions to avoid",
    "overview": "Antivirus exclusions",
    "server": "Windows Server exclusions",
    "asr": "ASR rules overview",
    "linux": "Linux exclusions",
    "macos": "macOS exclusions",
}

# id, page, section heading (None: the page's opening, before its first section), the rule in our
# own words, and a short phrase that must still be in that section. The phrase is only matched,
# never written out. {max_wildcards} is filled from the page.
RULES = [
    (
        "never-exclude",
        "avoid",
        None,
        "Microsoft lists folders, file extensions and processes never to exclude, even when trusted.",
        r"even if you trust",
    ),
    (
        "never-folders",
        "avoid",
        "Folders you shouldn't exclude",
        "These folders are never excluded, on Windows or on Linux and macOS.",
        r"\*\*Windows\*\*",
    ),
    (
        "never-extensions",
        "avoid",
        "File extensions you shouldn't exclude",
        "These file extensions are never excluded.",
        r"`\.exe`",
    ),
    (
        "image-types",
        "avoid",
        "File extensions you shouldn't exclude",
        "Image file types may be excluded only where software is current and strictly updated.",
        r"strict update policies",
    ),
    (
        "never-processes",
        "avoid",
        "Processes you shouldn't exclude",
        "These processes are never excluded, on Windows or on Linux and macOS.",
        r"\*\*Windows\*\*",
    ),
    (
        "full-path",
        "avoid",
        "Don't exclude file names without a full path",
        "On Windows a file name without its path is not a reliable exclusion: give the full path.",
        r"reliable file exclusion",
    ),
    (
        "name-only-unix",
        "avoid",
        "Don't exclude file names without a full path",
        "On Linux and macOS a file-name exclusion matches that name in every folder.",
        r"file-name exclusion option",
    ),
    (
        "one-list",
        "avoid",
        "Don't use one exclusion list for multiple server workloads",
        "Each server workload has its own exclusion list.",
        r"single exclusion list",
    ),
    (
        "system-context",
        "avoid",
        "Don't use environment variables that resolve to unexpected system locations",
        "Defender Antivirus resolves environment variables as LocalSystem, not as the signed-in user.",
        r"\(LocalSystem\) account",
    ),
    (
        "process-blast",
        "overview",
        "Important points about exclusions",
        "A process exclusion also stops network protection and ASR rules acting on that process.",
        r"Process exclusions on any platform",
    ),
    (
        "iocs",
        "overview",
        "Important points about exclusions",
        "An exclusion also stops file and certificate indicators of compromise for what it covers.",
        r"certificate\s+IOCs",
    ),
    (
        "mapped-drives",
        "overview",
        "Important points about exclusions",
        "Exclude the real network path, never a mapped drive letter.",
        r"mapped network drives",
    ),
    (
        "folder-subfolders",
        "overview",
        "File and folder exclusions",
        "A folder exclusion reaches every file and subfolder below it, except reparse points.",
        r"every file and subfolder",
    ),
    (
        "extension-anywhere",
        "overview",
        "File extension exclusions",
        "An extension exclusion applies to files with that extension anywhere on the device.",
        r"anywhere on the device",
    ),
    (
        "image-name",
        "overview",
        "Process exclusions",
        "An image name process exclusion matches that process name run from any location.",
        r"no matter where it runs",
    ),
    (
        "image-name-wildcards",
        "overview",
        "Wildcards in process exclusions",
        "An image name process exclusion takes no wildcards.",
        r"Image name exclusions",
    ),
    (
        "max-wildcards",
        "overview",
        "Wildcards in Microsoft Defender Antivirus exclusions",
        "One entry takes at most {max_wildcards} wildcards.",
        r"maximum of \w+ wildcards",
    ),
    (
        "drive-letter",
        "overview",
        "Wildcards in Microsoft Defender Antivirus exclusions",
        "A wildcard never stands for the drive letter.",
        r"in place of a drive letter",
    ),
    (
        "contextual-windows-only",
        "overview",
        "Contextual exclusions",
        "Contextual exclusions exist on Windows only.",
        r"Windows-only feature",
    ),
    (
        "contextual-backslash",
        "overview",
        "Contextual exclusions",
        "A contextual exclusion has a backslash just before the colon that opens its restrictions.",
        r"always required",
    ),
    (
        "contextual-case",
        "overview",
        "Contextual exclusions",
        "Contextual keywords and their values are case sensitive.",
        r"case sensitive",
    ),
    (
        "contextual-and",
        "overview",
        "Contextual exclusions",
        "One keyword given twice in a contextual exclusion needs both values at once (AND).",
        r"AND logic",
    ),
    (
        "all-asr-honour-process",
        "asr",
        "File and folder exclusions for ASR rules",
        "Every ASR rule honours a Defender Antivirus process exclusion.",
        r"All ASR rules honor",
    ),
    (
        "server-rtp-only",
        "server",
        "Automatic server role exclusions",
        "Automatic server role exclusions cover real-time protection only.",
        r"apply only to \[?real-time protection",
    ),
    (
        "server-2016",
        "server",
        "Automatic server role exclusions",
        "Windows Server 2016 and later exclude server role files automatically.",
        r"Windows Server 2016 and later",
    ),
    (
        "symlinks",
        "linux",
        "Supported exclusion types",
        "On Linux an exclusion path is a hard link, never a symbolic link.",
        r"not symbolic links",
    ),
]


def fetch(page: str, pages: Path | None) -> bytes:
    if pages:
        return (pages / f"{page}.md").read_bytes()
    request = urllib.request.Request(
        f"{LEARN}/{page}", headers={"Accept": "text/markdown", "User-Agent": "exclusion-rules-extractor"}
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def section(text: str, heading: str, level: str = "## ") -> str:
    start = text.index(f"\n{heading}")
    rest = text[start + len(heading) + 1 :]
    m = re.search(rf"\n{re.escape(level)}(?!#)", rest)
    return rest[: m.start()] if m else rest


def title(text: str) -> str:
    name = re.search(r"^# (.+)$", text, re.M).group(1).strip()
    return name.removesuffix(TITLE_SUFFIX)


def section_of(text: str, heading: str | None) -> str:
    """The text under a heading, to the next heading of the same or a higher level; None is the
    page's opening, before its first section."""
    lines = text.splitlines()
    if heading is None:
        start = next(i for i, line in enumerate(lines) if line.startswith("# "))
        level = 1
    else:
        found = [i for i, line in enumerate(lines) if re.fullmatch(rf"#{{2,4}} {re.escape(heading)}", line)]
        if not found:
            raise SystemExit(f"the section '{heading}' is not on the page any more")
        start = found[0]
        level = len(lines[start]) - len(lines[start].lstrip("#"))
    body = []
    for line in lines[start + 1 :]:
        m = re.match(r"(#+) ", line)
        if m and (len(m.group(1)) <= level or heading is None):
            break
        body.append(line)
    return "\n".join(body)


def platform_lists(block: str) -> dict:
    """The backticked values under the **Windows** and **Linux and macOS** bullets of a block.
    Only the values are kept. A bullet that also has words is kept only when they introduce an
    example that stands for any app (`any_app`); any other words stop the build for review."""
    out = {"windows": [], "unix": []}
    current = None
    for line in block.splitlines():
        if "**Windows**" in line:
            current = "windows"
            continue
        if "**Linux and macOS**" in line:
            current = "unix"
            continue
        stripped = line.strip()
        if current and stripped.startswith("- "):
            forms = re.findall(r"`([^`]+)`", stripped)
            words = re.sub(r"`[^`]+`|,|\bor\b|\band\b", " ", stripped[2:]).split()
            entry = {"forms": forms}
            if words:
                if "example" not in " ".join(words).lower():
                    raise SystemExit(f"a list entry has words the build does not know: {stripped[:60]}")
                entry["any_app"] = True
            out[current].append(entry)
    return out


def extensions(block: str) -> list[str]:
    found = []
    for line in block.splitlines():
        if line.startswith("- "):
            found += re.findall(r"`(\.[^`]+)`", line)
    return found


def variables(text: str) -> dict:
    out = {}
    for line in section(text, "### System environment variables", "### ").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("| `%") and len(cells) >= 3:
            name = cells[0].strip("`")
            out[name.upper()] = {
                "name": name,
                "resolves_to": cells[1].strip("`"),
                "same_as_user": cells[2].lower().startswith("yes"),
            }
    return out


def contextual(text: str) -> dict:
    out = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if (
            line.startswith("|")
            and len(cells) == 3
            and cells[1].startswith("`")
            and "restriction" in cells[0]
        ):
            out[cells[1].strip("`")] = re.findall(r"`([^`]+)`", cells[2])
    return out


def asr_rules(text: str) -> list[dict]:
    rules = []
    for line in section(text, "## File and folder exclusions for ASR rules").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("| ") and len(cells) == 6 and cells[1] in ("Y", "N"):
            rules.append({"name": cells[0], "honours_antivirus_file_folder_exclusions": cells[1] == "Y"})
    return rules


def server_exclusions(text: str) -> list[dict]:
    out = []
    for part in ("## Built-in exclusions", "## Automatic server role exclusions"):
        block = section(text, part)
        for chunk in re.split(r"\n### ", block)[1:]:
            title, body = chunk.split("\n", 1)
            body = body.split("\n#### ")[0]
            values = []
            for line in body.splitlines():
                stripped = line.strip()
                if stripped.startswith("- ") and "HKEY_" not in stripped:
                    values += re.findall(r"`([^`]+)`", stripped)
            if values:
                out.append(
                    {"source": title.strip(), "built_in": part == "## Built-in exclusions", "values": values}
                )
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--read-date", default=dt.date.today().isoformat())
    parser.add_argument("--pages", type=Path, help="a folder of saved <page>.md files, read instead of Learn")
    args = parser.parse_args()
    raw = {key: fetch(page, args.pages) for key, page in PAGES.items()}
    text = {key: value.decode("utf-8") for key, value in raw.items()}

    m = re.search(r"maximum of (\w+) wildcards per entry", text["overview"])
    max_wildcards = NUMBERS[m.group(1)] if m else None
    rules = {}
    for rule_id, source, heading, statement, phrase in RULES:
        if not re.search(phrase, flat(section_of(text[source], heading))):
            raise SystemExit(f"{rule_id}: the {PAGES[source]} page no longer says this under '{heading}'")
        rules[rule_id] = {
            "rule": statement.format(max_wildcards=max_wildcards),
            "source": source,
            "section": heading or title(text[source]),
        }
    extensions_block = section_of(text["avoid"], "File extensions you shouldn't exclude")
    image_line = next(line for line in extensions_block.splitlines() if "strict update" in line)
    data = {
        "name": "Defender exclusion rules",
        "about": "Facts about Defender exclusions, written by extract/build_exclusion_rules.py. Never edit "
        "by hand. Each rule is stated in our own words, with the page and section that hold it.",
        "read": args.read_date,
        "extracted_by": "extract/build_exclusion_rules.py",
        "sources": {
            key: {
                "url": f"{LEARN}/{page}",
                "title": title(text[key]),
                "short": SHORT[key],
                "licence": LICENCE,
                "updated_at": (re.search(r"updated_at: (\S+)", text[key]) or [None, None])[1],
                "sha256": hashlib.sha256(raw[key]).hexdigest(),
            }
            for key, page in PAGES.items()
        },
        "never_folders": platform_lists(section(text["avoid"], "## Folders you shouldn't exclude")),
        "never_extensions": extensions(extensions_block),
        "image_extensions": re.findall(r"`(\.\w+)`", image_line),
        "never_processes": platform_lists(section(text["avoid"], "## Processes you shouldn't exclude")),
        "system_variables": variables(text["overview"]),
        "max_wildcards": max_wildcards,
        "contextual_keywords": contextual(text["overview"]),
        "asr_rules": asr_rules(text["asr"]),
        "server_exclusions": server_exclusions(text["server"]),
        "rules": rules,
    }
    checks = {
        "never_folders": len(data["never_folders"]["windows"]) >= 8 and data["never_folders"]["unix"],
        "never_extensions": len(data["never_extensions"]) >= 30,
        "never_processes": len(data["never_processes"]["windows"]) >= 30,
        "system_variables": len(data["system_variables"]) >= 10,
        "max_wildcards": data["max_wildcards"],
        "contextual_keywords": len(data["contextual_keywords"]) == 4,
        "asr_rules": len(data["asr_rules"]) >= 15,
        "server_exclusions": len(data["server_exclusions"]) >= 8,
    }
    missing = [k for k, ok in checks.items() if not ok]
    if missing:
        raise SystemExit(f"could not read {', '.join(missing)}: a page has changed")
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"wrote {OUT}: {len(data['never_extensions'])} extensions, "
        f"{len(data['never_processes']['windows'])} Windows processes, {len(data['asr_rules'])} ASR rules, "
        f"{len(data['server_exclusions'])} server lists"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
