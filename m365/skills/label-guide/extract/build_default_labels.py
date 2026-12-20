"""Record the names and order of Microsoft Purview's default sensitivity labels.

Reads the Microsoft Learn page on the default labels and policies as Markdown, and writes
`references/microsoft-default-labels.json`: the label names in the page's order, the default label
of the default label policy, and the payment card counts of the default auto-labeling, with the
source URL, the page's own update date and the read date. It stores names and numbers only, never
the page's descriptions or other text (see the licence note below and in extract/README.md).

Every value is checked against the page before it is written: the run stops when the table or a
phrase it depends on is missing, so a change on the page shows up as a failed run, not as quietly
wrong data.

Usage:
    python extract/build_default_labels.py           # fetch and write
    python extract/build_default_labels.py --check   # exit 1 when the page's values have changed
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import urllib.request
from pathlib import Path

URL = "https://learn.microsoft.com/en-us/purview/default-sensitivity-labels-policies"
OUT = Path(__file__).resolve().parents[1] / "references" / "microsoft-default-labels.json"
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) docs-extract/1.0"
LICENCE = (
    "Microsoft Learn content, (c) Microsoft, under the Microsoft Learn terms of use "
    "(https://learn.microsoft.com/en-us/legal/termsofuse). No open licence was found for this "
    "page, so only label names, their order and counts are recorded, as facts about the product, "
    "and none of the page's text."
)
# The page's own sentences each value is read from. The run stops if any is missing.
DEFAULT_POLICY = re.compile(r"Default label of \*\*(.+?)\*\* \\ \*\*(.+?)\*\* for unlabeled")
CARD_RULE = re.compile(
    r"If there are ([0-9]+)-([0-9]+) instances of credit card numbers found in a document or "
    r"email, recommend the user applies the sensitivity label \*\*(.+?)\*\* \\ \*\*(.+?)\*\*"
)
CARD_RULE_HIGH = re.compile(
    r"If there are ([0-9]+) or more instances of credit card numbers found in a document or "
    r"email, recommend the user applies the sensitivity label \*\*(.+?)\*\* \\ \*\*(.+?)\*\*"
)


def fetch() -> str:
    request = urllib.request.Request(URL, headers={"User-Agent": USER_AGENT, "Accept": "text/markdown"})
    with urllib.request.urlopen(request, timeout=60) as response:
        kind = response.headers.get("Content-Type", "")
        if "markdown" not in kind:
            raise SystemExit(f"expected Markdown from {URL}, got {kind!r}")
        return response.read().decode("utf-8")


def label_name(cell: str) -> str:
    """`General  \\ Anyone (unrestricted)` as `General \\ Anyone (unrestricted)`."""
    parts = [" ".join(p.split()) for p in cell.split("\\")]
    return " \\ ".join(p for p in parts if p)


def parse(page: str) -> dict:
    updated = re.search(r"^updated_at:\s*(\S+)", page, re.MULTILINE)
    if not updated:
        raise SystemExit("no updated_at in the page's front matter")
    section = page.split("## Default sensitivity labels", 1)
    if len(section) != 2:
        raise SystemExit("no 'Default sensitivity labels' section")
    body = section[1].split("\n## ", 1)[0]
    rows = [line for line in body.splitlines() if line.startswith("| ")]
    if not rows or not rows[0].startswith("| Label name |"):
        raise SystemExit("the label table's first column is no longer 'Label name'")
    labels = []
    for row in rows[1:]:
        if set(row.replace("|", "").strip()) <= {"-", " "}:
            continue
        name = label_name(row.split("|")[1])
        parent, _, child = name.partition(" \\ ")
        labels.append({"name": name, "parent": parent if child else None, "table_row": len(labels) + 1})
    if len(labels) < 5:
        raise SystemExit(f"only {len(labels)} labels read from the table")
    names = {label["name"] for label in labels}

    policy = DEFAULT_POLICY.search(page)
    if not policy:
        raise SystemExit("the default label policy sentence was not found")
    default_label = f"{policy.group(1)} \\ {policy.group(2)}"
    low, high = CARD_RULE.search(page), CARD_RULE_HIGH.search(page)
    if not low or not high:
        raise SystemExit("the client-side auto-labeling card sentences were not found")
    card_rules = [
        {"from": int(low.group(1)), "to": int(low.group(2)), "label": f"{low.group(3)} \\ {low.group(4)}"},
        {"from": int(high.group(1)), "to": None, "label": f"{high.group(2)} \\ {high.group(3)}"},
    ]
    for name in [default_label] + [rule["label"] for rule in card_rules]:
        if name not in names:
            raise SystemExit(f"{name!r} is named in the page's text but not in its label table")
    return {
        "page_updated": updated.group(1)[:10],
        "labels": labels,
        "default_label": default_label,
        "payment_card_recommendation": card_rules,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare with the committed file")
    args = parser.parse_args(argv)
    values = parse(fetch())
    if args.check:
        committed = json.loads(OUT.read_text(encoding="utf-8"))
        keys = ("labels", "default_label", "payment_card_recommendation")
        changed = [k for k in keys if committed.get(k) != values[k]]
        if changed:
            print(f"changed on the page: {', '.join(changed)} (page updated {values['page_updated']})")
            return 1
        print(f"no change (page updated {values['page_updated']})")
        return 0
    data = {
        "about": "Names and order of Microsoft Purview's default sensitivity labels, written by "
                 "extract/build_default_labels.py. Never edit by hand.",
        "source_url": URL,
        "read": dt.date.today().isoformat(),
        "licence": LICENCE,
        **values,
    }
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(OUT.parents[1])}: {len(values['labels'])} labels")
    return 0


if __name__ == "__main__":
    sys.exit(main())
