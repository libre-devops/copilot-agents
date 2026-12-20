# The evidence index format

An evidence index is a CSV file with one row per evidence item. The first row holds the column
names. Commas, semicolons or tabs separate the columns; quote a value that holds the separator.

| Column | Required | What it holds |
|---|---|---|
| `control_id` | yes | The control the evidence supports: an SP 800-53 Rev 5 id (`AC-2`, `AC-2(1)`; `ac-2.1` and `AC-02` are read the same way) or a CSF 2.0 subcategory id (`PR.AA-01`) |
| `evidence_item` | yes | What the evidence is, in a few words |
| `owner` | yes | The person or team who answers for it |
| `location` | yes | Where an auditor can open it: a path, a library, a ticket |
| `collected` | yes | The date it was collected, `YYYY-MM-DD` |
| `method` | no | `graph`, `powershell`, `azcli`, `kql`, `portal` or `record` |
| `collect` | no | The command, query or portal path that produced it |
| `source` | no | The page that documents the command |
| `notes` | no | Anything else |

Other columns are kept and reported as extra.

## What the check finds

| Finding | Level |
|---|---|
| A required column missing | FAIL |
| A control id that is not in NIST's list, or is withdrawn | FAIL |
| No evidence item, owner, location or collected date | FAIL |
| A collected date that is not `YYYY-MM-DD`, or is after the check date | FAIL |
| Evidence older than the age limit (365 days unless `--max-age` says otherwise) | FAIL |
| Evidence within 30 days of the age limit | CHECK |
| The same evidence item listed twice for one control | FAIL |
| A control in the scope with no row | FAIL, grouped by family or category |
| An enhancement whose only evidence is its base control's | CHECK |

The control lists come from NIST (public domain); see `controls.json`, which records each source,
its sha256 and the date it was read. The `evidence-plan` skill writes an index in this format,
ready to fill in.

## What it cannot find

Whether the evidence shows the control operating. A row only says the evidence exists and where.
An auditor or control owner opens each item and judges it.
