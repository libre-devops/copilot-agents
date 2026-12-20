#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# ///
"""Refresh the vendored Microsoft schemas, or check them for upstream drift.

The three schemas in schema/microsoft/ are kept byte for byte as Microsoft publishes them, and
schema/microsoft/README.md records the URL, version, date and sha256 of each. Refreshing rewrites
both. Checking downloads each schema and compares the parsed JSON with the vendored copy, so a
change in line endings or key order is not reported as drift.

Usage:
    uv run tools/update_schema.py            # download, write, update the README table
    uv run tools/update_schema.py --check    # exit 1 and print a diff summary on drift

Exit codes: 0 current (or refreshed), 1 drift or a download failed, 2 usage.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "schema" / "microsoft"
README = TARGET / "README.md"
START, END = "<!-- sources:start -->", "<!-- sources:end -->"

# (file, what it is, version, published URL)
SOURCES = [
    (
        "declarative-agent-1.9.schema.json",
        "Declarative agent manifest",
        "v1.9",
        "https://developer.microsoft.com/json-schemas/copilot/declarative-agent/v1.9/schema.json",
    ),
    (
        "app-manifest-1.31.schema.json",
        "Microsoft 365 app manifest",
        "1.31",
        "https://developer.microsoft.com/json-schemas/teams/v1.31/MicrosoftTeams.schema.json",
    ),
    (
        "plugin-2.4.schema.json",
        "API and MCP plugin manifest",
        "v2.4",
        "https://developer.microsoft.com/json-schemas/copilot/plugin/v2.4/schema.json",
    ),
]


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "copilot-agents-schema-check"})
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 (fixed https URLs)
        return response.read()


def table(rows: list[tuple[str, str, str, str, str, str]]) -> str:
    lines = [
        "| File | Schema | Version | Downloaded | sha256 | Published URL |",
        "|---|---|---|---|---|---|",
    ]
    for file, what, version, when, digest, url in rows:
        lines.append(f"| `{file}` | {what} | {version} | {when} | `{digest}` | <{url}> |")
    return "\n".join(lines)


def current_dates() -> dict[str, str]:
    """The download date recorded for each file, so an unchanged schema keeps its date."""
    dates: dict[str, str] = {}
    if not README.is_file():
        return dates
    for line in README.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 6 and cells[0].startswith("`") and cells[0].endswith(".json`"):
            dates[cells[0].strip("`")] = cells[3]
    return dates


def refresh() -> int:
    today = date.today().isoformat()
    previous = current_dates()
    rows = []
    for file, what, version, url in SOURCES:
        data = fetch(url)
        json.loads(data)  # refuse to vendor something that is not JSON
        path = TARGET / file
        changed = not path.is_file() or path.read_bytes() != data
        if changed:
            path.write_bytes(data)
        when = today if changed or file not in previous else previous[file]
        digest = hashlib.sha256(data).hexdigest()
        rows.append((file, what, version, when, digest, url))
        print(f"  {file}: {'updated' if changed else 'unchanged'} ({digest[:12]})")
    text = README.read_text(encoding="utf-8")
    head, _, rest = text.partition(START)
    _, _, tail = rest.partition(END)
    README.write_text(f"{head}{START}\n{table(rows)}\n{END}{tail}", encoding="utf-8")
    return 0


def check() -> int:
    drift = 0
    for file, _what, version, url in SOURCES:
        try:
            upstream = json.loads(fetch(url))
        except Exception as exc:  # noqa: BLE001 (advisory job: report any failure plainly)
            print(f"::warning::could not download {url}: {exc}")
            drift += 1
            continue
        vendored = json.loads((TARGET / file).read_bytes())
        if upstream == vendored:
            print(f"  {file}: matches the published {version}")
            continue
        drift += 1
        print(f"::warning::{file} differs from the published {version}. Run 'just update-schema'.")
        for key in sorted(set(upstream) | set(vendored)):
            if upstream.get(key) != vendored.get(key):
                print(f"    top-level key differs: {key}")
    return 1 if drift else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Refresh or check the vendored Microsoft schemas.")
    parser.add_argument("--check", action="store_true", help="report drift instead of refreshing")
    args = parser.parse_args()
    return check() if args.check else refresh()


if __name__ == "__main__":
    sys.exit(main())
