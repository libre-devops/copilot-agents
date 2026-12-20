#!/usr/bin/env python3
"""Find Azure operation strings by words, so a role is written from the published list.

Every word must appear in the operation string or its description (case-insensitive). Prints
the operation, its plane and its description, then INFO and Passes lines. Standard library only,
no network.

    python scripts/find_operations.py restart --provider Microsoft.Web
    python scripts/find_operations.py blob read --plane data

Exit codes: 0 something found, 1 nothing found, 2 the data cannot be read.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rbac_ops import PLANES, REFS, Operations  # noqa: E402 (path set above)
from safe_io import q  # noqa: E402 (path set above)

MAX_WORD = 200


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Find Azure operation strings by words.")
    parser.add_argument("words", nargs="+")
    parser.add_argument("--provider", help="limit to one resource provider, for example Microsoft.Web")
    parser.add_argument("--plane", choices=PLANES, help="control (Actions) or data (DataActions)")
    parser.add_argument("--limit", type=int, default=40)
    parser.add_argument("--refs", default=str(REFS), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        ops = Operations(Path(args.refs))
    except (OSError, KeyError, ValueError) as exc:
        print(f"FAIL data: cannot read the reference data: {exc}")
        print("Passes: none")
        return 2
    if any(len(w) > MAX_WORD for w in args.words) or (args.provider and len(args.provider) > MAX_WORD):
        print(f"FAIL input: a word is longer than {MAX_WORD} characters")
        print("Passes: none")
        return 1
    words = [w.lower() for w in args.words]
    provider = args.provider.lower() if args.provider else None
    hits = []
    for plane in (args.plane,) if args.plane else PLANES:
        for key, (operation, description) in ops.rows[plane].items():
            if provider and key.split("/", 1)[0] != provider:
                continue
            haystack = f"{key} {description.lower()}"
            if all(word in haystack for word in words):
                hits.append((operation, plane, description))
    hits.sort(key=lambda h: (h[0].count("/"), h[0].lower()))
    print("| Operation | Plane | Description |")
    print("|---|---|---|")
    for operation, plane, description in hits[: args.limit]:
        print(f"| `{operation}` | {plane} | {description} |")
    print()
    more = f"; the first {args.limit} are shown, narrow with --provider or more words" if len(hits) > args.limit else ""
    print(f"INFO {len(hits)} operation(s) match {' and '.join(q(w) for w in words)}{more}")
    print(f"INFO data: {ops.source['repository']} at {ops.source['commit'][:12]}, read {ops.source['read']}")
    print("Passes: " + ("operation search" if hits else "none"))
    return 0 if hits else 1


if __name__ == "__main__":
    sys.exit(main())
