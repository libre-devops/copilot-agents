#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""Build the knowledge packs that agents upload into Agent Builder.

Agent Builder grounds an agent in uploaded files, and accepts .doc .docx .ppt .pptx .xls .xlsx
.txt and .pdf. It does not accept Markdown, MDX or JSON. So the source documents are fetched and
converted to plain text here, and the result is committed: a render needs no network, and the exact
bytes an agent is grounded in are reviewable in a diff.

This matters more than it sounds. Scoped web search reads only what Bing indexes, so it cannot see
private documentation and cannot be relied on for anything behind a login. Uploaded knowledge is the
one grounding route that needs no connector, no admin, and no public indexing.

Every source names its licence in sources.yaml, and the licence is written into each file's
header and into ATTRIBUTION.md. A `frozen` copy came from a public repository that is now gone: it
is kept as fetched and never refreshed, and only its header follows sources.yaml. Its `current`
Learn page, and any `licence: unconfirmed` source, is saved in the gitignored local/ folder for an
organisation's own use and is never committed. `format: learn` fetches a Learn page as Markdown.

Usage:
    uv run tools/fetch_knowledge.py            # refresh every source
    uv run tools/fetch_knowledge.py --check    # fail if the committed copies are stale

Exit codes: 0 clean, 1 stale or a fetch failed, 2 usage.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE = ROOT / "m365" / "knowledge"
LOCAL = KNOWLEDGE / "local"
SOURCES = KNOWLEDGE / "sources.yaml"
ATTRIBUTION = KNOWLEDGE / "ATTRIBUTION.md"

UNCONFIRMED = "unconfirmed"
LICENCE_NAMES = {"MIT": "MIT", "CC-BY-4.0": "CC BY 4.0", "MPL-2.0": "MPL 2.0"}
# Notices a licence asks to travel with each copy.
NOTICES = {
    "MPL-2.0": (
        "This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a "
        "copy of the MPL was not distributed with this file, You can obtain one at "
        "https://mozilla.org/MPL/2.0/."
    ),
}
CHANGES = "front matter, imports and page components removed; saved as plain text"

# Agent Builder allows 20 uploaded files, and each embedded .txt may be up to 512 MB. The practical
# limit is comprehension, not storage: Microsoft's own guidance is to keep uploaded documents
# concise, so a source ballooning past this is worth looking at rather than shipping blindly.
WARN_BYTES = 400_000


def strip_mdx(text: str) -> str:
    """Reduce MDX to the prose and code a language model can use.

    Frontmatter, import statements and JSX component tags carry no meaning once the page is not
    being rendered, and they cost tokens. Fenced code blocks are kept verbatim: for a standards
    document they are the most valuable part.
    """
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
    text = re.sub(r"^import\s+.*?from\s+['\"].*?['\"]\s*$", "", text, flags=re.M)
    text = re.sub(r"^export\s+const\s+.*$", "", text, flags=re.M)

    # Protect fenced code before stripping tags, so JSX-looking generics inside code survive.
    blocks: list[str] = []

    def stash(match: re.Match[str]) -> str:
        blocks.append(match.group(0))
        return f"\x00BLOCK{len(blocks) - 1}\x00"

    text = re.sub(r"```.*?```", stash, text, flags=re.S)
    text = re.sub(r"<([A-Z][\w.]*)\b[^>]*/>", "", text)
    text = re.sub(r"</?([A-Z][\w.]*)\b[^>]*>", "", text)
    text = re.sub(r"\{/\*.*?\*/\}", "", text, flags=re.S)
    for i, block in enumerate(blocks):
        text = text.replace(f"\x00BLOCK{i}\x00", block)

    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"


def render_json(text: str, title: str) -> str:
    """Pretty print a JSON schema so it reads as text rather than one enormous line."""
    try:
        return f"# {title}\n\n" + json.dumps(json.loads(text), indent=2) + "\n"
    except json.JSONDecodeError:
        return f"# {title}\n\n{text}\n"


def fetch(url: str, learn: bool = False) -> str:
    headers = {"User-Agent": "copilot-agents-knowledge"}
    if learn:
        # Microsoft Learn serves a page's Markdown source for this Accept header.
        headers["Accept"] = "text/markdown"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
        return response.read().decode("utf-8")


def local_only(source: dict) -> bool:
    return source.get("licence") == UNCONFIRMED


def target_for(source: dict) -> Path:
    return (LOCAL if local_only(source) else KNOWLEDGE) / source["name"]


def header(source: dict) -> str:
    """The lines above every knowledge file: where it came from and under which licence."""
    lines = [f"Source: {source['url']}"]
    if source.get("frozen"):
        lines.append(
            f"Fetched on {source['frozen']} from a public repository that is now gone. "
            f"Archived copy: {source['archive']}"
        )
    if local_only(source):
        lines.append(
            "Licence: not confirmed for redistribution. For your organisation's own use: never "
            "commit or publish this file."
        )
    else:
        licence = source["licence"]
        name = LICENCE_NAMES.get(licence, licence)
        lines.append(
            f"Licence: {name} ({source['licence_url']}), copyright {source['copyright']}. "
            f"Changes: {CHANGES}."
        )
        if licence in NOTICES:
            lines.append(NOTICES[licence])
        if source.get("notice_file"):
            notice = (KNOWLEDGE / source["notice_file"]).read_text(encoding="utf-8")
            lines.append("The source repository's LICENSE file at that time:")
            lines.append(notice.rstrip("\n"))
    if source.get("frozen"):
        lines.append("Frozen copy, never refreshed. Do not edit by hand.")
    else:
        lines.append("Fetched by tools/fetch_knowledge.py. Do not edit by hand.")
    return "\n".join(lines) + "\n\n"


def current_source(source: dict) -> dict:
    """The live Learn page behind a frozen copy, fetched into local/ for your own use."""
    return {
        "name": source["name"],
        "title": source["title"],
        "url": source["current"],
        "format": "learn",
        "licence": UNCONFIRMED,
    }


def strip_front_matter(text: str) -> str:
    """A Learn page as Markdown: drop the front matter and keep the rest, which is plain Markdown.

    The MDX pass is not used here: it drops capitalised tags, which in a Learn page are
    placeholders such as <UserProfileName> inside a path the reader needs whole.
    """
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"


def build(source: dict) -> str:
    form = source.get("format")
    raw = fetch(source["url"], learn=form == "learn")
    title = source["title"]
    if form == "json":
        body = render_json(raw, title)
    elif form == "learn":
        body = f"# {title}\n\n" + strip_front_matter(raw)
    else:
        body = f"# {title}\n\n" + strip_mdx(raw)
    return header(source) + body


def reheader(source: dict) -> str:
    """A frozen copy with its header rebuilt from sources.yaml and its body exactly as fetched."""
    text = (KNOWLEDGE / source["name"]).read_text(encoding="utf-8")
    start = text.find(f"# {source['title']}\n")
    if start < 0:
        raise ValueError(f"{source['name']}: no '# {source['title']}' line to keep the body from")
    return header(source) + text[start:]


def attribution(sources: list[dict]) -> str:
    """ATTRIBUTION.md: every committed document and its licence, and what is fetched locally only."""
    lines = [
        "# Attribution",
        "",
        "Generated from `sources.yaml` by `tools/fetch_knowledge.py`. Do not edit by hand.",
        "",
        "Every document committed in this folder, its source and the licence it is redistributed",
        "under. Each file's header repeats the notice.",
        "",
        f"Changes in every file: {CHANGES}.",
        "",
        "| File | Source | Licence | Copyright |",
        "|---|---|---|---|",
    ]
    for source in sources:
        if local_only(source):
            continue
        licence = LICENCE_NAMES.get(source["licence"], source["licence"])
        where = f"[{source['title']}]({source['url']})"
        if source.get("frozen"):
            where = (
                f"{source['title']}, fetched {source['frozen']} from a repository now gone "
                f"([archived copy]({source['archive']}))"
            )
        notice = f", notice in `{source['notice_file']}`" if source.get("notice_file") else ""
        lines.append(
            f"| `{source['name']}` | {where} | [{licence}]({source['licence_url']}){notice} | "
            f"{source['copyright']} |"
        )
    local = [s for s in sources if local_only(s)] + [current_source(s) for s in sources if s.get("current")]
    if local:
        lines += [
            "",
            "## Fetched for your own use only",
            "",
            "The current Learn pages behind the frozen copies above, and any source whose licence is",
            "not confirmed. They are never committed. `just update-knowledge` saves them in `local/`",
            "(gitignored) for your organisation's own use, and a profile other than `default` ships",
            "them in place of the frozen copy. See [docs/knowledge.md](../../docs/knowledge.md).",
            "",
        ]
        lines += [f"- `local/{s['name']}`: [{s['title']}]({s['url']})" for s in local]
    return "\n".join(lines) + "\n"


def write(target: Path, content: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    size = len(content.encode("utf-8"))
    flag = "  (large, consider trimming)" if size > WARN_BYTES else ""
    where = "  (local only: licence not confirmed, never commit it)" if target.parent == LOCAL else ""
    print(f"  {target.relative_to(KNOWLEDGE)}: {size:,} bytes{flag}{where}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the agent knowledge packs.")
    parser.add_argument("--check", action="store_true", help="fail if the committed copies are stale")
    args = parser.parse_args()

    sources = (yaml.safe_load(SOURCES.read_text(encoding="utf-8")) or {}).get("sources", [])
    if not sources:
        print(f"no sources declared in {SOURCES}", file=sys.stderr)
        return 2
    missing = [s["name"] for s in sources if not s.get("licence")]
    if missing:
        print(f"ERROR no licence declared in sources.yaml for: {', '.join(missing)}", file=sys.stderr)
        return 2

    stale: list[str] = []
    expected = {ATTRIBUTION: attribution(sources)}
    try:
        expected.update({KNOWLEDGE / s["name"]: reheader(s) for s in sources if s.get("frozen")})
    except (OSError, ValueError) as exc:
        print(f"ERROR frozen copy: {exc}", file=sys.stderr)
        return 1
    for target, content in expected.items():
        if args.check:
            current = target.read_text(encoding="utf-8") if target.is_file() else ""
            if current != content:
                stale.append(target.name)
        elif not target.is_file() or target.read_text(encoding="utf-8") != content:
            write(target, content)

    for source in sources:
        if source.get("frozen"):
            if args.check or not source.get("current"):
                continue  # never refreshed; the live page goes to local/ only
            source = current_source(source)
        elif args.check and local_only(source):
            continue  # never committed, so there is nothing to compare
        target = target_for(source)
        try:
            content = build(source)
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as exc:
            print(f"ERROR fetching {source['url']}: {exc}", file=sys.stderr)
            return 1

        if args.check:
            current = target.read_text(encoding="utf-8") if target.is_file() else ""
            if current != content:
                stale.append(source["name"])
            continue
        write(target, content)

    if args.check:
        if stale:
            print("\nERROR knowledge packs are stale. Run `just update-knowledge`:", file=sys.stderr)
            for name in stale:
                print(f"  knowledge/{name}", file=sys.stderr)
            return 1
        print("knowledge packs are current.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
