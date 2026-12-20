#!/usr/bin/env python3
"""Derive the skill-check limits and file types from the published pages.

Reads the Microsoft Learn page on skills in declarative agents (as Markdown) for the support
matrix, the supported file and script types and the SKILL.md size limit, and the Agent Skills
specification (as Markdown) for the front matter rules. Writes references/skill-rules.json with
each source URL, the sha256 of what was read, the page's own update date where it gives one,
and the read date. Stops with an error when a row or rule it expects is missing, so a changed
page is noticed rather than silently half read.

Usage (network needed):
    python extract/build_skill_rules.py [--read-date YYYY-MM-DD] [--learn FILE] [--spec FILE]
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

LEARN_URL = "https://learn.microsoft.com/en-us/plugins/declarative-agent-skills"
SPEC_URL = "https://agentskills.io/specification.md"
OUT = Path(__file__).resolve().parent.parent / "references" / "skill-rules.json"


def read(url: str, local: str | None) -> str:
    if local:
        return Path(local).read_text(encoding="utf-8")
    request = urllib.request.Request(url, headers={"User-Agent": "skill-rules-extractor",
                                                   "Accept": "text/markdown"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8")


def table_rows(text: str) -> dict[str, list[str]]:
    rows = {}
    for line in text.splitlines():
        if line.startswith("|") and not re.match(r"\|\s*-", line):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            rows[cells[0]] = cells[1:]
    return rows


def number(text: str, pattern: str, what: str) -> int:
    m = re.search(pattern, text)
    if not m:
        raise SystemExit(f"cannot find {what}: the page has changed, read it and update this script")
    return int(m.group(1).replace(",", ""))


def fact(cell: str, expected: str, words: str) -> str:
    """Our own wording of a fact, once the page's cell is confirmed to still say it."""
    if expected not in cell.lower():
        raise SystemExit(f"the page no longer says {expected!r}: read it and update this script")
    return words


def learn(text: str) -> dict:
    rows = table_rows(text)

    def row(name: str) -> list[str]:
        if name not in rows:
            raise SystemExit(f"row {name!r} is missing: the page has changed")
        return rows[name]

    def types(name: str) -> list[str]:
        return re.findall(r"`(\.[a-z0-9]+)`", row(name)[0])

    updated = re.search(r"^updated_at:\s*(\S+)", text, re.MULTILINE)
    return {
        "page_updated": updated.group(1)[:10] if updated else None,
        "max_skills_per_agent": number(row("Maximum skills per agent")[0], r"(\d+)", "skills"),
        "builder_zip_max_mb": number(row("Skill package")[0], r"maximum (\d+) MB", "zip size"),
        "toolkit_zip_supported": "isn't supported" not in row("Skill package")[1],
        "builder_file_max_mb": number(row("Maximum file size")[0], r"(\d+) MB", "file size"),
        "toolkit_app_package_max_mb": number(row("Maximum file size")[1], r"(\d+) MB",
                                             "app package size"),
        "max_files_across_skills": number(row("Maximum files per package")[0], r"([\d,]+) files",
                                          "file count"),
        "max_directory_depth": number(row("Directory hierarchy")[0], r"depth is (\d+)", "depth"),
        "skill_md_max_chars": number(text, r"must be under ([\d,]+) characters",
                                     "the SKILL.md size"),
        "resource_types": types("Instructions and resource files"),
        "script_types": types("Scripts and binaries"),
        # Facts in our own words, not the page's sentences: the page's text is not ours to copy.
        "sandbox_network": fact(row("Internet or network access from scripts")[0],
                                "no network access",
                                "scripts cannot reach the network at run time, except for "
                                "browser use"),
        "sandbox_package_install": fact(row("Package installation")[0], "not supported",
                                        "scripts cannot install packages at run time"),
    }


def spec(text: str) -> dict:
    rows = table_rows(text)
    fields = [re.sub(r"`", "", k) for k in rows if k.startswith("`")]
    for needed in ("name", "description"):
        if needed not in fields:
            raise SystemExit(f"front matter field {needed!r} is missing: the page has changed")
    required = [re.sub(r"`", "", k) for k, v in rows.items() if k.startswith("`") and v[0] == "Yes"]
    name_rules = text[text.index("#### `name` field"):]
    return {
        "fields": fields,
        "required": required,
        "name_max": number(rows["`name`"][1], r"Max (\d+)", "name length"),
        "description_max": number(rows["`description`"][1], r"Max (\d+)", "description length"),
        "compatibility_max": number(rows["`compatibility`"][1], r"Max (\d+)",
                                    "compatibility length"),
        "name_pattern": "^[a-z0-9]+(-[a-z0-9]+)*$",
        "name_matches_folder": "Must match the parent directory name" in name_rules,
        "no_consecutive_hyphens": "Must not contain consecutive hyphens" in name_rules,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--read-date", default=dt.date.today().isoformat())
    parser.add_argument("--learn")
    parser.add_argument("--spec")
    args = parser.parse_args()
    learn_text = read(LEARN_URL, args.learn)
    spec_text = read(SPEC_URL, args.spec)
    rules = {
        "read": args.read_date,
        "extracted_by": "m365/skills/skill-check/extract/build_skill_rules.py",
        "sources": [
            {"name": "Skills in declarative agents (Microsoft Learn)", "url": LEARN_URL,
             "sha256": hashlib.sha256(learn_text.encode("utf-8")).hexdigest()},
            {"name": "Agent Skills specification", "url": SPEC_URL,
             "sha256": hashlib.sha256(spec_text.encode("utf-8")).hexdigest()},
        ],
        "microsoft": learn(learn_text),
        "agent_skills": spec(spec_text),
    }
    OUT.write_text(json.dumps(rules, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
