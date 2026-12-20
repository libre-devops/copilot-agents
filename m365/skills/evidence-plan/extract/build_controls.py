#!/usr/bin/env python3
"""Build the control lists the evidence-plan and evidence-index-check skills read.

Reads NIST's own machine-readable publications and keeps only what the skills need:

- NIST SP 800-53 Rev 5: the OSCAL catalog and the LOW, MODERATE and HIGH baseline profiles from
  usnistgov/oscal-content. Each control and enhancement keeps its label (AC-2, AC-2(1)), title,
  family, whether it is withdrawn, its baselines, and for base controls the statement text with
  parameters shown as [Assignment: ...] or [Selection: ...].
- NIST CSF 2.0: the OSCAL catalog from the same repository (functions, categories, subcategories
  and statements), plus the SP 800-53 families NIST lists as informative references for each
  subcategory, from the NIST Cybersecurity and Privacy Reference Tool (CPRT) export.

Both are works of the United States government, in the public domain in the United States; the
OSCAL repository also waives rights worldwide under CC0 1.0 (its LICENSE.md).

Usage (network needed; writes into both skills):
    python extract/build_controls.py [--read-date YYYY-MM-DD]

The output is m365/skills/evidence-plan/references/controls.json and an identical copy in
m365/skills/evidence-index-check/references/controls.json. Read the diff before committing.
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

OSCAL = "https://raw.githubusercontent.com/usnistgov/oscal-content/main/nist.gov"
SOURCES = {
    "catalog": f"{OSCAL}/SP800-53/rev5/json/NIST_SP-800-53_rev5_catalog.json",
    "low": f"{OSCAL}/SP800-53/rev5/json/NIST_SP-800-53_rev5_LOW-baseline_profile.json",
    "moderate": f"{OSCAL}/SP800-53/rev5/json/NIST_SP-800-53_rev5_MODERATE-baseline_profile.json",
    "high": f"{OSCAL}/SP800-53/rev5/json/NIST_SP-800-53_rev5_HIGH-baseline_profile.json",
    "csf": f"{OSCAL}/CSF/v2.0/json/NIST_CSF_v2.0_catalog.json",
    "cprt": "https://csrc.nist.gov/extensions/nudp/services/json/nudp/framework/version/"
            "csf_2_0_0/export/json?element=all",
}
LICENCE = (
    "Public domain: a work of the United States government (NIST). The OSCAL content repository "
    "also waives rights worldwide under CC0 1.0 (usnistgov/oscal-content LICENSE.md)."
)
SKILLS = Path(__file__).resolve().parents[2]
OUTPUTS = [
    SKILLS / "evidence-plan" / "references" / "controls.json",
    SKILLS / "evidence-index-check" / "references" / "controls.json",
]
INSERT = re.compile(r"\{\{\s*insert:\s*param,\s*([A-Za-z0-9_.\-]+)\s*\}\}")
STATEMENT_LIMIT = 700


def fetch(url: str) -> tuple[bytes, dict]:
    request = urllib.request.Request(url, headers={"User-Agent": "control-list-extractor"})
    with urllib.request.urlopen(request, timeout=120) as response:
        body = response.read()
    return body, json.loads(body)


def label_of(item: dict) -> str | None:
    for prop in item.get("props", []):
        if prop.get("name") == "label" and "class" not in prop:
            return prop["value"]
    return None


def withdrawn(item: dict) -> bool:
    return any(p.get("name") == "status" and p.get("value") == "withdrawn"
               for p in item.get("props", []))


def param_text(params: dict, pid: str) -> str:
    param = params.get(pid)
    if not param:
        return "[Assignment: organization-defined value]"
    if "select" in param:
        choices = param["select"].get("choice", [])
        rendered = "; ".join(INSERT.sub(lambda m: param_text(params, m.group(1)), c) for c in choices)
        return f"[Selection: {rendered}]"
    return f"[Assignment: organization-defined {param.get('label', 'value')}]"


def render_parts(parts: list, params: dict, depth: int = 0) -> list[str]:
    out: list[str] = []
    for part in parts:
        if part.get("name") not in ("statement", "item"):
            continue
        prefix = label_of(part) or ""
        prose = INSERT.sub(lambda m: param_text(params, m.group(1)), part.get("prose", ""))
        text = " ".join(x for x in (prefix, prose) if x).strip()
        if text:
            out.append(text)
        out.extend(render_parts(part.get("parts", []), params, depth + 1))
    return out


def statement(control: dict) -> str:
    params = {p["id"]: p for p in control.get("params", [])}
    lines = render_parts([p for p in control.get("parts", []) if p.get("name") == "statement"],
                         params)
    text = " ".join(lines)
    if len(text) > STATEMENT_LIMIT:
        head = text[:STATEMENT_LIMIT]
        cut = head.rfind("; ")
        head = head[: cut + 1] if cut > STATEMENT_LIMIT // 2 else head.rsplit(" ", 1)[0]
        text = head + " (shortened: read the full text at the source)"
    return text


def baseline_ids(profile: dict) -> set[str]:
    ids: set[str] = set()
    for imp in profile["profile"]["imports"]:
        for inc in imp.get("include-controls", []):
            ids.update(inc.get("with-ids", []))
    return ids


def build_800_53(catalog: dict, baselines: dict[str, set[str]]) -> dict:
    controls: dict[str, dict] = {}

    def add(item: dict, family: str, parent: str | None) -> None:
        label = label_of(item)
        if not label:
            return
        entry = {
            "id": item["id"],
            "title": item.get("title", ""),
            "family": family,
            "withdrawn": withdrawn(item),
            "baselines": [b for b in ("low", "moderate", "high") if item["id"] in baselines[b]],
        }
        if parent:
            entry["parent"] = parent
        elif not entry["withdrawn"]:
            entry["statement"] = statement(item)
        controls[label] = entry
        for child in item.get("controls", []):
            add(child, family, label)

    for group in catalog["catalog"]["groups"]:
        for control in group.get("controls", []):
            add(control, group["title"], None)
    return controls


def build_csf(catalog: dict, cprt: dict) -> dict:
    refs: dict[str, set[str]] = {}
    for rel in cprt["response"]["elements"]["relationships"]:
        if rel.get("relationship_identifier") == "external_reference" and \
                rel.get("dest_doc_identifier", "").startswith("SP_800_53"):
            refs.setdefault(rel["source_element_identifier"], set()).add(rel["dest_element_identifier"])
    controls: dict[str, dict] = {}
    for function in catalog["catalog"]["groups"]:
        for category in function.get("controls", []):
            for sub in category.get("controls", []):
                text = " ".join(p.get("prose", "") for p in sub.get("parts", [])
                                if p.get("name") == "statement")
                entry = {
                    "function": function["title"].title(),
                    "category": f"{category['title']} ({category['id']})",
                    "withdrawn": withdrawn(sub),
                }
                if text:
                    entry["statement"] = text
                if sub["id"] in refs:
                    entry["sp800_53_families"] = sorted(refs[sub["id"]])
                controls[sub["id"]] = entry
    return controls


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--read-date", default=dt.date.today().isoformat())
    args = parser.parse_args()
    raw: dict[str, bytes] = {}
    data: dict[str, dict] = {}
    for key, url in SOURCES.items():
        print(f"reading {url}", file=sys.stderr)
        raw[key], data[key] = fetch(url)
    baselines = {b: baseline_ids(data[b]) for b in ("low", "moderate", "high")}
    meta = data["catalog"]["catalog"]["metadata"]
    csf_meta = data["csf"]["catalog"]["metadata"]
    out = {
        "read": args.read_date,
        "licence": LICENCE,
        "style": "Em dashes in NIST titles are written as colons, per house style.",
        "extracted_by": "m365/skills/evidence-plan/extract/build_controls.py",
        "sources": [
            {"name": key, "url": url, "sha256": hashlib.sha256(raw[key]).hexdigest()}
            for key, url in SOURCES.items()
        ],
        "frameworks": {
            "800-53": {
                "title": meta["title"],
                "version": meta.get("version"),
                "last_modified": meta.get("last-modified"),
                "controls": build_800_53(data["catalog"], baselines),
            },
            "csf": {
                "title": csf_meta["title"],
                "version": csf_meta.get("version"),
                "last_modified": csf_meta.get("last-modified"),
                "note": "sp800_53_families are the informative references NIST lists for each "
                        "subcategory in the CPRT export (SP 800-53 Rev 5.1.1), at family level.",
                "controls": build_csf(data["csf"], data["cprt"]),
            },
        },
    }
    text = json.dumps(out, indent=1, ensure_ascii=False, sort_keys=False) + "\n"
    # House style has no em or en dashes: NIST's "A \u2014 B" titles become "A: B", and an en
    # dash between numbers becomes "to".
    text = re.sub(r"\s*\u2014\s*", ": ", text)
    text = re.sub(r"(\d)\s*\u2013\s*(\d)", r"\1 to \2", text)
    text = re.sub(r"\s*\u2013\s*", ", ", text)
    for path in OUTPUTS:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        print(f"wrote {path} ({len(text)} bytes)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
