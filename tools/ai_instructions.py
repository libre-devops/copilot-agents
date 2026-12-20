#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# ///
"""Write AGENTS.md from AI.md, so every coding assistant reads the same rules.

    uv run tools/ai_instructions.py            # write it (`just ai`)
    uv run tools/ai_instructions.py --check    # exit 1 when it is out of date (`just validate`)

AI.md is the file people edit. Most assistants read AGENTS.md, which cannot import another file,
so it is a copy with a note on top. CLAUDE.md imports AI.md instead, and
.github/copilot-instructions.md points to it.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEADER = "<!-- Generated from AI.md by 'just ai'. Edit AI.md, not this file. -->\n\n"


def render(root: Path = ROOT) -> str:
    """What AGENTS.md should hold: the note, then AI.md as it is."""
    return HEADER + (root / "AI.md").read_text(encoding="utf-8")


def write(root: Path = ROOT) -> None:
    (root / "AGENTS.md").write_text(render(root), encoding="utf-8", newline="\n")


def is_current(root: Path = ROOT) -> bool:
    target = root / "AGENTS.md"
    return target.is_file() and target.read_text(encoding="utf-8") == render(root)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write AGENTS.md from AI.md.")
    parser.add_argument("--check", action="store_true", help="only report whether AGENTS.md is current")
    parser.add_argument("--root", type=Path, default=ROOT, help="the repository")
    args = parser.parse_args(argv)
    if args.check:
        if is_current(args.root):
            return 0
        print("AGENTS.md is out of date with AI.md: run 'just ai'", file=sys.stderr)
        return 1
    write(args.root)
    print("wrote AGENTS.md from AI.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
