---
name: hunt-file
description: >-
  Checks a Microsoft Defender XDR advanced hunting query kept as a file in the xdr-detections
  hunt layout: title, question, ATT&CK techniques, the tables it reads, the query, triage notes
  and whether it could become a rule. Catches missing parts, tables the query reads but the file
  does not list, time ranges past what advanced hunting keeps, and techniques without their
  tactic. Use when writing, reviewing or sharing a threat hunt, saving a query for others to
  rerun, or deciding whether a hunt should become a detection. Skill version 1.0.
license: MIT; data MIT (xdr-detections, Azure-Sentinel) and facts from Microsoft Learn, see references/sources.md
compatibility: Python 3.10 or later, standard library only. The sandbox Python version is not published.
---

# Hunt file

A hunt file keeps a hunting query with the question it answers and what to do with its rows, so
someone else can rerun it and act on the result. This skill checks the file against the
xdr-detections hunt schema and a few rules the schema cannot express. It does not run the query
or say whether it finds anything.

## Files

| File | What it is |
|---|---|
| `references/sources.md` | Where each reference and asset came from, its licence, date and sha256 |
| `scripts/check_hunt.py` | The check. Prints `FAIL`, `CHECK` and `INFO` lines, then `Passes:` with the checks that found nothing |
| `scripts/schema_lite.py`, `scripts/yamlish.py` | JSON Schema and YAML readers, standard library only |
| `references/hunt.schema.json` | The hunt schema from xdr-detections (MIT) |
| `references/hunt-facts.json` | How far back advanced hunting reads, with its link, and the ATT&CK technique to tactic map from the Azure-Sentinel template validator (MIT) |
| `references/good-hunt.yaml` | A hunt that passes |
| `references/bad-hunt.yaml` | A hunt with the mistakes the check catches |
| `assets/hunt.yaml` | The xdr-detections hunt template |

## Steps

1. **Write the question first.** One question an analyst would ask, answered by the rows.
2. **Write the query.** Bound the time with `ago()` (a `let` duration works). Advanced hunting
   reads 30 days of Defender data, or 90 days of supported data with an eligible ISOC licence.
   Keep the columns an analyst needs to act on a row.
3. **Fill the rest.** `tables` lists every table the query reads. `triage` says what makes a row
   benign and what makes it worth escalating. `promote` says whether a rule could do the job.
4. **Run the check.** `python scripts/check_hunt.py <file>`. Fix every `FAIL`, then read each
   `CHECK`.
5. **Check the columns and write the tests.** Run `kql-column-check` on the file with
   `--target defender`, and write hunt test cases with `test-cases`.
6. **Report.** Give the file, the tests and the check's last line. Name the gate: a person runs the
   hunt in advanced hunting and reads the rows.

## Reading the output

- `FAIL`: the file breaks the schema or does not list a table it reads.
- `CHECK`: allowed but likely wrong: a time range past retention, a table listed but not read, a
  technique under another tactic.
- `INFO`: the tables read; a missing `promote`.
- `Passes:` the checks that found nothing. A pass means the file is complete, not that the hunt works.

## If the script cannot run

Answer from the files in `references/` instead, and mark the result "not checked by script".

## Do not

- Do not say a hunt was run or found anything. Nothing here runs KQL.
- Do not leave out `triage`: a hunt with no next step is a query, not a hunt.
- Do not invent a column or table: mark it `UNVERIFIED` until `kql-column-check` or the tenant confirms it.
