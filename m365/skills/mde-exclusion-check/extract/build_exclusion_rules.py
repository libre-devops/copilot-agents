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

Every list is read from its page, and every quoted sentence is checked to be on its page.

Usage (network needed, from the skill folder):
    python extract/build_exclusion_rules.py [--read-date YYYY-MM-DD]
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
    "CC BY 4.0 as published in MicrosoftDocs/defender-docs, the source the page links to; that "
    "repository returned 404 on 20 December 2026, so the licence of the live page is not re-confirmed"
)
OUT = Path(__file__).resolve().parent.parent / "references" / "exclusion-rules.json"
NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8}

QUOTES = [
    (
        "never-exclude",
        "avoid",
        "Don't exclude the files, file types, folders, or processes described in this "
        "article, even if you trust that the items aren't malicious.",
    ),
    (
        "image-types",
        "avoid",
        "You can choose to exclude file types (for example, `.gif`, `.jpg`, `.jpeg`, or "
        "`.png`) if your organization uses modern, up-to-date software with strict "
        "update policies to handle vulnerabilities.",
    ),
    (
        "full-path",
        "avoid",
        "A bare file name like `Filename.exe` isn't a reliable file exclusion and doesn't "
        "dependably exclude the file.",
    ),
    (
        "name-only-unix",
        "avoid",
        "macOS and Linux provide a file-name exclusion option in addition to full-path exclusions.",
    ),
    (
        "one-list",
        "avoid",
        "Don't use a single exclusion list to define exclusions for multiple server workloads.",
    ),
    (
        "system-context",
        "avoid",
        "Microsoft Defender Antivirus resolves environment variables in exclusions by "
        "using the **system** (LocalSystem) account.",
    ),
    (
        "process-blast",
        "overview",
        "Process exclusions on any platform also prevent [network "
        "protection](network-protection) and [attack surface reduction (ASR) "
        "rules](attack-surface-reduction-rules-overview) from inspecting traffic or "
        "enforcing rules for the excluded processes.",
    ),
    (
        "iocs",
        "overview",
        "They also affect features that depend on the antivirus engine, such as malware "
        "protection, [file Indicators of Compromise (IOCs)](indicator-file), and [certificate "
        "IOCs](indicator-certificates).",
    ),
    (
        "all-asr-honour-process",
        "asr",
        "All ASR rules honor **process** exclusions in Microsoft Defender Antivirus.",
    ),
    (
        "folder-subfolders",
        "overview",
        "The exclusion covers every file and subfolder in the folder, except "
        "[reparse point](/en-us/windows/win32/fileio/reparse-points) subfolders.",
    ),
    (
        "extension-anywhere",
        "overview",
        "An extension exclusion, such as `.test` (the leading dot is optional), "
        "applies to any file with that extension, anywhere on the device.",
    ),
    (
        "image-name",
        "overview",
        "Excludes files opened by any process with that name, no matter where it runs "
        "from, including removable media.",
    ),
    ("image-name-wildcards", "overview", "**Image name exclusions**: Wildcards aren't allowed."),
    ("max-wildcards", "overview", "You can use a maximum of six wildcards per entry."),
    ("drive-letter", "overview", "You can't use a wildcard in place of a drive letter."),
    (
        "contextual-windows-only",
        "overview",
        "Contextual file and folder exclusions are a Windows-only feature.",
    ),
    (
        "contextual-backslash",
        "overview",
        "In contextual exclusions, a backslash (`\\`) is always required "
        "immediately before the colon (`:`) that separates the path and the "
        "`{}` restrictions",
    ),
    (
        "contextual-case",
        "overview",
        "The contextual keyword restrictions (such as `PathType`) and their values "
        "(such as `file`, `OnAccess`, and `BM`) are case sensitive",
    ),
    (
        "contextual-and",
        "overview",
        "Multiple `ScanType`, `ScanTrigger`, or `PathType` keyword-value pairs in the "
        "same contextual exclusion use AND logic.",
    ),
    (
        "mapped-drives",
        "overview",
        "Don't exclude mapped network drives. Specify the actual network path instead.",
    ),
    (
        "server-rtp-only",
        "server",
        "Automatic exclusions apply only to [real-time protection "
        "(RTP)](configure-protection-features-microsoft-defender-antivirus).",
    ),
    (
        "server-2016",
        "server",
        "On Windows Server 2016 and later, you don't need to define exclusions for server roles.",
    ),
    ("symlinks", "linux", "Exclusion paths must be hard links, not symbolic links."),
]


def fetch(page: str) -> bytes:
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


def platform_lists(block: str) -> dict:
    """The backticked values under the **Windows** and **Linux and macOS** bullets of a block."""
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
            out[current].append({"entry": stripped[2:], "forms": re.findall(r"`([^`]+)`", stripped)})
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
    args = parser.parse_args()
    raw = {key: fetch(page) for key, page in PAGES.items()}
    text = {key: value.decode("utf-8") for key, value in raw.items()}

    quotes = {}
    for quote_id, source, sentence in QUOTES:
        if flat(sentence) not in flat(text[source]):
            raise SystemExit(f"{quote_id}: the sentence is not on the {PAGES[source]} page any more")
        quotes[quote_id] = {"source": source, "quote": re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", sentence)}

    m = re.search(r"maximum of (\w+) wildcards per entry", text["overview"])
    data = {
        "name": "Defender exclusion rules",
        "read": args.read_date,
        "extracted_by": "extract/build_exclusion_rules.py",
        "sources": {
            key: {
                "url": f"{LEARN}/{page}",
                "licence": LICENCE,
                "updated_at": (re.search(r"updated_at: (\S+)", text[key]) or [None, None])[1],
                "sha256": hashlib.sha256(raw[key]).hexdigest(),
            }
            for key, page in PAGES.items()
        },
        "never_folders": platform_lists(section(text["avoid"], "## Folders you shouldn't exclude")),
        "never_extensions": extensions(section(text["avoid"], "## File extensions you shouldn't exclude")),
        "image_extensions": re.findall(r"`(\.\w+)`", quotes["image-types"]["quote"]),
        "never_processes": platform_lists(section(text["avoid"], "## Processes you shouldn't exclude")),
        "system_variables": variables(text["overview"]),
        "max_wildcards": NUMBERS[m.group(1)] if m else None,
        "contextual_keywords": contextual(text["overview"]),
        "asr_rules": asr_rules(text["asr"]),
        "server_exclusions": server_exclusions(text["server"]),
        "quotes": quotes,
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
