---
name: logic-app-workflow-check
description: >-
  Checks an Azure Logic Apps workflow definition (bare, portal code view, Standard workflow.json,
  ARM resource or ARM template) before it is deployed: run-after edges and loops, names every
  expression references, expression function names, Until limits, For each concurrency and
  variables in parallel loops, variables declared outside scopes, Terminate status, failure
  handlers that end in Terminate Failed, connections through $connections, secure parameter types,
  literal secrets, Key Vault reads without secure outputs, secure inputs and outputs on actions that
  cannot have them, descriptions, and Microsoft's workflow limits. Use when writing, reviewing or
  debugging a Logic App or Sentinel playbook. Skill version 1.0.
license: MIT; data CC BY 4.0 and MIT, see references/sources.md
compatibility: Python 3.10 or later, standard library only. The sandbox Python version is not published.
---

# Logic App workflow check

Checks one workflow definition against Microsoft's Logic Apps limits and reference pages, the
2016-06-01 schema and the house Logic App standard, read into `references/workflow-rules.json` on
the date it records. It reads the JSON only: it cannot tell whether a connector operation accepts
its inputs, or whether an expression returns what the next action expects.

## Files

| File | What it is |
|---|---|
| `scripts/check_workflow.py` | The check. Prints `FAIL`, `CHECK` and `INFO` lines, then `Passes:` with the checks that found nothing |
| `references/workflow-rules.json` | Limits, function names, operation types, statuses, the actions that cannot secure inputs or outputs, and the sentences behind each rule |
| `references/sources.md` | Where each data file comes from, its licence, read date and sha256 |
| `references/how-it-works.md` | Every check, its source, and what the check cannot see |
| `references/good-workflow.json` | A Sentinel playbook that passes: try and catch scopes, a sequential loop, a Key Vault read with secure outputs |
| `references/bad-workflow.json` | A workflow with the mistakes the check catches, a plain-text password among them |

## Steps

1. **Get the whole definition.** Ask for the code view or the file. A fragment of actions is
   checked as a bare definition, and references to actions outside it fail.
2. **Save and run.** `python scripts/check_workflow.py workflow.json`. Add `--hosting standard`
   or `--hosting consumption` when the shape does not say.
3. **Fix every FAIL**, then each `CHECK`, and run the check again on the corrected definition.
4. **Report.** Give the corrected JSON whole, the `INFO` line with the read date and the last
   line. Name the gates still to come: the deployment validation and a test run.

## Reading the output

- `FAIL`: the deployment or the run would fail, a limit is exceeded, or a secret is exposed.
- `CHECK`: a house rule, a default that applies silently, or a pattern that is usually a mistake
  (`union()` over pages, a create call with no body). Fix it or give the reason.
- `INFO`: the shape and hosting found, the read date, and what is not assessed.
- `Passes:` the checks that found nothing.

## If the script cannot run

Answer from the files in `references/` instead, and mark the result "not checked by script".

## Do not

- Do not keep a literal password, key, signature or token in a definition. Use a `securestring`
  parameter, a Key Vault read with secure outputs, or the managed identity.
- Do not raise a limit from memory: the values are in `references/workflow-rules.json` with the
  row they were read from.
- Do not treat a `CHECK` as a pass.
