#!/usr/bin/env python3
"""Build references/standard-rules.json from the published Terraform standard.

Reads the house Terraform standard (MDX source in the public libredevops-dot-org repository, MIT)
and writes one entry per rule the check enforces: the rule id, the section it sits in and the
sentence that states it. A rule is written only when its sentence is on the page, so a changed
standard stops the build rather than leaving the check quoting words that are gone. Records the
source URL, licence, read date and the sha256 of what was read.

Usage (network needed, from the skill folder):
    python extract/build_standard.py [--source FILE] [--read-date YYYY-MM-DD]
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

URL = ("https://raw.githubusercontent.com/libre-devops/libredevops-dot-org/main/"
       "content/docs/documents/terraform-standards.mdx")
PAGE = "https://libredevops.org/docs/documents/terraform-standards"
LICENCE = "MIT (libre-devops/libredevops-dot-org)"
OUT = Path(__file__).resolve().parent.parent / "references" / "standard-rules.json"

# id, section, the sentence as the standard states it (Markdown emphasis and code marks kept).
RULES = [
    ("module-files", "File Structure", "Every module must contain these files:"),
    ("file-split", "File Structure",
     "Never put variable declarations in `main.tf` or resource definitions in `variables.tf`."),
    ("terraform-tf", "Provider Pinning",
     "Every `terraform.tf` must declare `required_version` and `required_providers` with explicit "
     "version constraints."),
    ("upper-bound", "Provider Pinning",
     "Never use `>= X` alone without an upper bound in a module."),
    ("exact-pin", "Provider Pinning",
     "Only for a diagnosed provider regression - overly brittle, blocks security fixes"),
    ("provider-in-root", "Provider Pinning",
     "The provider **configuration** block (`features {}`, credentials, alias) belongs in the "
     "workspace root, not in a reusable module."),
    ("azapi-comment", "Provider selection",
     "use azapi only for that resource and azurerm for everything else. Document the exception in "
     "a code comment."),
    ("oidc", "Provider authentication",
     "All CI/CD pipelines must authenticate to Azure using **OIDC (federated identity)** - never a "
     "client secret, certificate, or long-lived key."),
    ("snake-case", "Variables", "Use `snake_case` for all names."),
    ("bool-prefix", "Variables",
     "Booleans: prefix with `enable_`, `create_`, or `is_`"),
    ("variable-type-description", "Variables",
     "Include `type` and `description` for every variable without exception."),
    ("validation", "Variables",
     "Add `validation` blocks to catch bad inputs at plan time, before any API call."),
    ("local-wraps-var", "Locals",
     "A local that wraps a single variable reference (`local.name = var.name`) adds no value and "
     "adds an indirection layer for readers."),
    ("locals-file", "Locals",
     "If the locals block exceeds ~10 entries, move it to `locals.tf`. Do not put locals in `main.tf`."),
    ("this-label", "Resources",
     'When a module manages exactly one resource of a given type, name it `"this"`.'),
    ("no-type-echo", "Resources", "Do not echo the resource type in the label"),
    ("for-each", "Resources",
     'Use `count` only for genuinely boolean resource existence: "create this resource or not". '
     "Use `for_each` for any named collection."),
    ("meta-first", "Resources", "Meta-arguments first, separated by a blank line from the rest"),
    ("dynamic-after-arguments", "Resources", "4. Nested dynamic blocks"),
    ("lifecycle-last", "Resources", "Meta-argument blocks last, separated by blank line"),
    ("null-check", "Resources",
     "When `optional()` is declared with a default, the value is **never null** at resource "
     "evaluation time. Do not null-check it:"),
    ("output-description", "Outputs", "**Include `description` for every output.**"),
    ("output-sensitive", "Outputs",
     "**Mark `sensitive = true`** for any output containing credentials, private keys, connection "
     "strings, or SAS tokens."),
    ("backend-file", "State Management", "Configure a remote backend in `backend.tf`."),
    ("no-secrets", "File Structure", "Non-sensitive defaults only. Never commit secrets."),
]


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", help="read a saved copy instead of the network")
    parser.add_argument("--read-date", default=dt.date.today().isoformat())
    args = parser.parse_args()
    if args.source:
        raw = Path(args.source).read_bytes()
    else:
        request = urllib.request.Request(URL, headers={"User-Agent": "standard-rules-extractor"})
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = response.read()
    text = flat(raw.decode("utf-8"))
    missing = [rule_id for rule_id, _, quote in RULES if flat(quote) not in text]
    if missing:
        raise SystemExit(f"the standard no longer states these rules: {missing}. Read the page and "
                         "update RULES (and the check) before writing anything.")
    data = {
        "name": "Terraform standard rules",
        "source": URL,
        "page": PAGE,
        "licence": LICENCE,
        "read": args.read_date,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "extracted_by": "extract/build_standard.py",
        "note": "Each quote is the standard's own sentence, checked on the page when this file was built.",
        "rules": {rule_id: {"section": section, "quote": quote} for rule_id, section, quote in RULES},
    }
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(RULES)} rules)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
