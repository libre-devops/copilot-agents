---
name: test-cases
description: >-
  Writes and checks the test cases that prove a detection rule or a hunting query: rows that must
  alert or return rows, and the closest legitimate lookalikes that must stay quiet. Use when asked
  to write tests for a rule or hunt, add a lookalike, check a test file, or turn a rule or hunt
  into something a pull request can prove. Covers the case format that the xdr-detections rule
  and hunt tests run in the Kusto emulator. Skill version 1.0.
license: MIT; all files are our own, see references/sources.md
compatibility: Python 3.10 or later, standard library only. The sandbox Python version is not published.
---

# Test cases

Writes test case files for a detection rule or a hunting query, and checks their shape with a
script. A case loads rows into the tables a query reads and says what the query must do with them.
The script checks the file, not the query: it cannot run KQL and does not know the tables. Use the
`kql-column-check` skill for columns and value types.

## Files

| File | What it is |
|---|---|
| `references/sources.md` | Where each reference and asset came from, its licence, date and sha256 |
| `scripts/check_cases.py` | Checks a case file. Prints `FAIL`, `CHECK` and `INFO` lines, then `Passes:` with the checks that found nothing |
| `scripts/yamlish.py` | Reads YAML with the standard library; used by the check |
| `references/case-format.md` | The format: keys, row values, times, what a case proves and what it does not |
| `references/good-rule-cases.yaml`, `references/good-hunt-cases.yaml` | Files that pass, to copy the shape from |
| `references/bad-rule-cases.yaml`, `references/bad-hunt-cases.yaml` | Files with the mistakes the check catches |
| `assets/rule-cases.yaml`, `assets/hunt-cases.yaml` | Empty templates to fill |

## Steps

1. **Read the query.** Name the tables it reads and the condition that makes it fire. For a rule,
   note the columns it maps in `entity_mappings` and `custom_details`.
2. **Write the behaviour case.** Fill the template with rows the attack leaves behind, in the
   columns the table records them in. Use `expect: alert` for a rule, `expect: rows` for a hunt.
   Give `count` when the number of rows matters.
3. **Write the lookalikes.** Add at least one case for the closest legitimate activity, with
   `expect: no_alert` or `expect: no_rows` and a `description` saying why it is fine. Change one
   condition per lookalike, so each case shows what the query depends on.
4. **Run the check.** Save the file and run
   `python scripts/check_cases.py <file> --query <query file>`. Fix every `FAIL`. Read each `CHECK`
   and either fix it or say why it stands.
5. **Hand over.** Give the whole file with its path (`tests/<category>/<rule name>.yaml` in an
   `xdr-detections` style repository). List the assumptions you made about field values after the
   file, and name the gate a human runs: `just test` (rules) or `just test-hunts` (hunts) in the
   Kusto emulator.

## Reading the output

- `FAIL`: the file is wrong and the run would fail or prove nothing. Fix it.
- `CHECK`: a judgement for a person, such as a lookalike with no reason given.
- `INFO`: what the script read.
- `Passes:` the checks that found nothing. It is not a statement that the query is right.

## If the script cannot run

Answer from the files in `references/` instead, and mark the result "not checked by script".

## Do not

- Do not say a case passes, or that a query was tested. Nothing here runs KQL.
- Do not invent `ActionType` values or column names. Take them from the table's schema reference,
  and mark any you could not confirm `UNVERIFIED`.
- Do not write a lookalike with the same rows as the behaviour case.
- Do not leave a file with only one kind of case.
