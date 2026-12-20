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

## The evidence library listing (`--library`)

A CSV with one row per file in the evidence library. Header names are matched without regard to
case; other columns are ignored.

| Column | What it holds |
|---|---|
| `name` | The file name |
| `url` or `path` | Where the file is |
| `modified` | The date it was last changed, `YYYY-MM-DD` |
| `modified_by` | Who changed it |

Each index `location` is matched to a listing `url` or `path` (the end of the address is enough),
then to a file `name`. Locations that are not a file, and web addresses on another site, are not
compared.

| Finding | Level |
|---|---|
| An index location that is not in the listing | FAIL |
| A library file modified after the index item's `collected` date | CHECK |
| A library file named for a control in scope (`AC-2 review.xlsx`, `PR.AA-01 users.csv`) that is not in the index; any control when there is no scope | CHECK |
| A `modified` date that is not `YYYY-MM-DD` | CHECK |

## The auditor's request list (`--requests`)

A CSV with the columns `control`, `request`, `requested_by`, `received` and `due` (any may be
empty), or a text file with one request per line. A line that starts with `#` is skipped. Ids in
the `control` column (or on a text line) are all checked; ids in the `request` text count only
when they are in NIST's list.

| Finding | Level |
|---|---|
| A requested control with no evidence in the index | FAIL |
| A requested control id that is not in NIST's list, or is withdrawn | FAIL |
| A requested control whose every evidence item is stale or undated | CHECK |
| A requested enhancement with evidence only through its base control | CHECK |
| A request due within `--due-days` days (7 unless set), or past due | CHECK |
| A request that names no control id | CHECK |
| A requested control with current evidence | INFO |

## What it cannot find

Whether the evidence shows the control operating. A row only says the evidence exists and where.
An auditor or control owner opens each item and judges it.

The listing and the request list are only as complete as the search that built them: a file the
search did not return shows as missing, and a request the mail search did not find is not checked.
