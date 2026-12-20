#!/usr/bin/env python3
"""Check every item in references/evidence-map.yaml against the page it cites.

For each item with a `verify` term, fetches `source` (as Markdown from Microsoft Learn, which
answers with a page's Markdown when asked for it) and checks the term appears on the page. With
--write, sets each item's `verified` to today's date when the term is found and to UNVERIFIED
when it is not, in place, keeping the file's comments.

Usage (network needed):
    python extract/verify_evidence.py            # report only; exit 1 if a verified item fails
    python extract/verify_evidence.py --write    # also update the verified values
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAP = HERE.parent / "references" / "evidence-map.yaml"
sys.path.insert(0, str(HERE.parent / "scripts"))
from yamlish import load  # noqa: E402

_cache: dict[str, str] = {}


def page(url: str) -> str:
    if url not in _cache:
        request = urllib.request.Request(
            url, headers={"User-Agent": "evidence-map-check", "Accept": "text/markdown"}
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                _cache[url] = response.read().decode("utf-8", "replace")
        except urllib.error.URLError as exc:
            _cache[url] = ""
            print(f"  cannot read {url}: {exc}", file=sys.stderr)
        time.sleep(0.3)
    return _cache[url]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    data = load(MAP.read_text(encoding="utf-8"))
    today = dt.date.today().isoformat()
    results: list[str] = []
    failed = 0
    for control, entry in data["controls"].items():
        for item in entry["evidence"]:
            term = item.get("verify") or ""
            if not term:
                results.append(item.get("verified", "not applicable"))
                continue
            found = term in page(item["source"])
            results.append(today if found else "UNVERIFIED")
            mark = "ok  " if found else "MISS"
            print(f"{mark} {control}: {item['item']}: {term!r} at {item['source']}")
            if not found and item.get("verified") not in ("UNVERIFIED", None):
                failed += 1
    if args.write:
        lines = MAP.read_text(encoding="utf-8").split("\n")
        index = 0
        for n, line in enumerate(lines):
            match = re.match(r"(\s*)verified: .*$", line)
            if match:
                value = results[index]
                quoted = f'"{value}"' if re.match(r"\d{4}-\d{2}-\d{2}$", value) else value
                lines[n] = f"{match.group(1)}verified: {quoted}"
                index += 1
        MAP.write_text("\n".join(lines), encoding="utf-8")
    print(f"{sum(1 for r in results if r == 'UNVERIFIED')} item(s) not found on their page")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
