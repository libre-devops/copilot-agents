#!/usr/bin/env python3
"""Build references/workflow-rules.json, the facts logic-app-workflow-check applies.

Reads, from public sources:

- the 2016-06-01 workflow definition schema, annotated and corrected (MIT): the operation types and
  the run-after statuses it accepts;
- Microsoft's Logic Apps pages in MicrosoftDocs/azure-docs (CC BY 4.0): the limits, the expression
  function names, the parameter types, the Terminate statuses, the run-after statuses, the actions
  that cannot secure inputs or outputs, and the sentences behind the run-time rules;
- the house Logic App standard (MIT): the sentences behind the house rules.

Every limit and rule is written only when its sentence is on its page, with the sentence quoted.
Each source is recorded with its URL, licence and the sha256 of what was read.

Usage (network needed, from the skill folder):
    python extract/build_workflow_rules.py [--read-date YYYY-MM-DD]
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

DOCS = "https://raw.githubusercontent.com/MicrosoftDocs/azure-docs/main/articles/logic-apps"
LEARN = "https://learn.microsoft.com/en-us/azure/logic-apps"
SOURCES = {
    "schema": ("https://raw.githubusercontent.com/libre-devops/terraform-azapi-logic-app-workflow/main/"
               "schema/workflowdefinition.annotated.schema.json", "MIT", None),
    "limits": (f"{DOCS}/logic-apps-limits-and-config.md", "CC BY 4.0",
               f"{LEARN}/logic-apps-limits-and-config"),
    "functions": (f"{DOCS}/expression-functions-reference.md", "CC BY 4.0",
                  f"{LEARN}/expression-functions-reference"),
    "actions": (f"{DOCS}/logic-apps-workflow-actions-triggers.md", "CC BY 4.0",
                f"{LEARN}/logic-apps-workflow-actions-triggers"),
    "schema_reference": (f"{DOCS}/workflow-definition-language-schema.md", "CC BY 4.0",
                         f"{LEARN}/workflow-definition-language-schema"),
    "security": (f"{DOCS}/set-up-security-permissions.md", "CC BY 4.0",
                 f"{LEARN}/set-up-security-permissions"),
    "errors": (f"{DOCS}/error-exception-handling.md", "CC BY 4.0", f"{LEARN}/error-exception-handling"),
    "loops": (f"{DOCS}/logic-apps-control-flow-loops.md", "CC BY 4.0",
              f"{LEARN}/logic-apps-control-flow-loops"),
    "variables": (f"{DOCS}/logic-apps-create-variables-store-values.md", "CC BY 4.0",
                  f"{LEARN}/logic-apps-create-variables-store-values"),
    "house": ("https://raw.githubusercontent.com/libre-devops/libredevops-dot-org/main/content/docs/"
              "documents/azure-logic-app-standards.mdx", "MIT",
              "https://libredevops.org/docs/documents/azure-logic-app-standards"),
}
OUT = Path(__file__).resolve().parent.parent / "references" / "workflow-rules.json"

# Sentences behind the run-time rules: (id, source, sentence as written on the page).
QUOTES = [
    ("variables-in-parallel-loops", "loops",
     "**Increment variable**, **Decrement variable**, and **Append to variable** might return "
     "unpredictable results in parallel loops."),
    ("sequential-for-variables", "loops",
     "if you have nested loops or have variables inside loops where you expect predictable results, "
     "you must run those loops one at a time sequentially."),
    ("until-runs-first", "loops",
     "Your workflow first runs all the actions in the loop, and then checks the condition or state."),
    ("variables-global-only", "variables",
     "You can declare variables only at the workflow global level, not in scopes, conditions, and loops."),
    ("union-no-duplicates", "functions",
     "A collection with all the items from the specified collections - no duplicates"),
    ("secure-parameter-types", "schema_reference",
     "For all passwords, keys, and secrets, use the `securestring` or `secureobject` types because the "
     "`GET` operation doesn't return these types."),
    ("parameters-visible-in-history", "security",
     "If you use a parameter in a request header or body, this parameter might be visible when you view "
     "your workflow's run history and outgoing HTTP request."),
    ("run-after-statuses", "errors",
     "the action runs when the predecessor's status is **Succeeded**, **Failed**, **Skipped**, "
     "**TimedOut**, or all these statuses."),
    ("failure-marks-run", "errors",
     "If any branch ends in failure, the entire workflow run is marked **Failed**."),
    ("terminate-statuses", "actions",
     'The status to return for the run: "Failed", "Cancelled", or "Succeeded"'),
    ("terminate-after-catch", "house",
     "**Always end a failure handler with a `Terminate` action** set to `Failed`. Without this, the "
     "workflow run reports `Succeeded` even though the main logic failed - this silently swallows errors."),
    ("descriptions-always", "house", "**Descriptive names and `description` fields, always**"),
    ("connections-parameter", "house",
     "Never hardcode connection ids in trigger bodies; reference "
     "`@parameters('$connections')['<connector>']['connectionId']`"),
]


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "workflow-rules-extractor"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def row(text: str, name: str) -> list[str]:
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and cells and cells[0] == name:
            return cells
    raise SystemExit(f"row {name!r} is missing: the limits page has changed")


def number(text: str, pattern: str, what: str) -> int:
    m = re.search(pattern, text)
    if not m:
        raise SystemExit(f"cannot find {what} in {text!r}: the page has changed")
    return int(m.group(1).replace(",", ""))


def limits(text: str) -> dict:
    out = {}

    def put(key: str, name: str, pattern: str, cell: int = 1) -> None:
        cells = row(text, name)
        out[key] = {"value": number(cells[cell], pattern, key), "row": " | ".join(cells)}

    put("action_name_max", "Single trigger or action - Maximum name length", r"([\d,]+) characters")
    put("actions_max", "Actions per workflow", r"([\d,]+) actions")
    put("nesting_max", "Actions nesting depth", r"([\d,]+) actions")
    put("expression_max", "Expression character limit", r"([\d,]+) characters")
    put("description_max", "`description` - Maximum length", r"([\d,]+) characters")
    put("outputs_max", "`outputs` - Maximum number of outputs", r"([\d,]+) outputs")
    put("parameters_max_consumption", "`parameters` - Maximum number of parameters per workflow",
        r"Consumption: ([\d,]+) parameters")
    put("parameters_max_standard", "`parameters` - Maximum number of parameters per workflow",
        r"Standard: ([\d,]+) parameters")
    put("triggers_max_consumption", "Triggers per workflow", r"Consumption \(JSON\): ([\d,]+) triggers")
    put("triggers_max_standard", "Triggers per workflow", r"Standard: ([\d,]+) trigger")
    put("foreach_concurrency_max", "Concurrent iterations", r"Max: ([\d,]+)")
    put("foreach_concurrency_min", "Concurrent iterations", r"Min: ([\d,]+)")
    put("until_iterations_max", "Iterations", r"Max: ([\d,]+)")
    put("until_iterations_max_stateless", "Iterations", r"Stateless workflow:.*?Max: ([\d,]+)", 2)
    put("until_iterations_default", "Iterations", r"Default: ([\d,]+)")
    cells = row(text, "Timeout")
    m = re.search(r"Default: (PT\w+)", cells[1])
    if not m:
        raise SystemExit("the Until timeout row has changed")
    out["until_timeout_default"] = {"value": m.group(1), "row": " | ".join(cells)}
    put("switch_cases_max", "Maximum number of cases per action", r"([\d,]+)")
    put("variables_max", "Variables per workflow", r"([\d,]+) variables")
    return out


def functions(text: str) -> list[str]:
    alphabetical = text.split("## All functions - alphabetical list")[1]
    names = set(re.findall(r"^### (\w+)\s*$", alphabetical, re.M))
    names |= set(re.findall(r"\[(\w+)\]\(#\w+\)", text.split("## All functions - alphabetical list")[0]))
    names.discard("Base64")
    if len(names) < 120:
        raise SystemExit(f"only {len(names)} functions read: the page has changed")
    return sorted(names, key=str.lower)


def secure_unsupported(text: str) -> dict:
    header = "| Secure Inputs - Unsupported | Secure Outputs - Unsupported |"
    lines = text.split(header)[1].splitlines()
    cells = [c.strip() for c in lines[2].strip().strip("|").split("|")]
    split = [[x.strip() for x in re.split(r"<br\s*/?>", c) if x.strip()] for c in cells]
    if len(split) != 2 or not all(split):
        raise SystemExit("the secure inputs and outputs table has changed")
    return {"inputs": split[0], "outputs": split[1]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--read-date", default=dt.date.today().isoformat())
    args = parser.parse_args()
    raw = {key: fetch(url) for key, (url, _, _) in SOURCES.items()}
    text = {key: value.decode("utf-8") for key, value in raw.items()}

    schema = json.loads(raw["schema"])
    operation = schema["properties"]["actions"]["additionalProperties"]["allOf"]
    types = operation[1]["properties"]["type"]["enum"]
    statuses = operation[0]["properties"]["runAfter"]["additionalProperties"]["items"]["enum"]
    root_keys = sorted(schema["properties"])

    m = re.search(r"\| <\*parameter-type\*> \| Yes \| ([^|]+?) <br>", text["schema_reference"])
    if not m:
        raise SystemExit("the parameter types row has changed")
    parameter_types = [t.strip() for t in m.group(1).split(",")]

    quotes = {}
    for quote_id, source, sentence in QUOTES:
        if flat(sentence) not in flat(text[source]):
            raise SystemExit(f"{quote_id}: the sentence is not on {SOURCES[source][0]} any more")
        quotes[quote_id] = {"source": source, "quote": sentence}

    data = {
        "name": "Workflow definition rules",
        "read": args.read_date,
        "extracted_by": "extract/build_workflow_rules.py",
        "sources": {key: {"url": url, "page": page, "licence": licence,
                          "sha256": hashlib.sha256(raw[key]).hexdigest()}
                    for key, (url, licence, page) in SOURCES.items()},
        "root_keys": root_keys + ["staticResults"],
        "operation_types": types,
        "run_after_statuses_schema": statuses,
        "run_after_statuses": ["Succeeded", "Failed", "Skipped", "TimedOut"],
        "terminate_statuses": ["Failed", "Cancelled", "Succeeded"],
        "parameter_types": parameter_types,
        "functions": functions(text["functions"]),
        "limits": limits(text["limits"]),
        "secure_unsupported": secure_unsupported(text["security"]),
        "quotes": quotes,
    }
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    counts = f"{len(types)} types, {len(data['functions'])} functions, {len(data['limits'])} limits"
    print(f"wrote {OUT}: {counts}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
