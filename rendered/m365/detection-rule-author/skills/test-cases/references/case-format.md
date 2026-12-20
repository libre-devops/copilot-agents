# The test case format

The format `ldo xdr detections test` and `ldo xdr hunts test` (ldo-cli, MIT) run in the Kusto
emulator, as the `xdr-detections` repository writes it. Source: `docs/testing.md` and
`templates/test.yaml`, `templates/hunt-test.yaml` in libre-devops/xdr-detections (MIT), and the
case keys in ldo-cli `microsoft/detections/testing.py`, read on 20 December 2026.

## A file

One mapping with one key, `cases`: a list of cases. A rule's file sits under `tests/` with the
rule's own file name, so the run finds it by name.

## A case

| Key | Rule cases | Hunt cases | What it holds |
|---|---|---|---|
| `name` | required | required | unique in the file; a run picks a case by name |
| `description` | optional | optional | why the case matters; for a lookalike, why it is fine |
| `expect` | `alert` or `no_alert` | `rows` or `no_rows` | what the query must do with these rows |
| `count` | optional, `alert` only | optional, `rows` only | exactly this many rows |
| `columns` | not used | optional | these columns must be in the result |
| `rows` | required | required | each table the case loads, and its rows |
| `inputs` | optional | optional | values for a Security Copilot KQL skill's inputs (copilot-agents only) |

## Rows

- `rows` maps a table name to a list of rows. A table can be given empty: `DeviceEvents: []`.
- A row maps column to value. A column not given is empty (null).
- Times: `now`, an offset back from now (`-10m`, `-2h`, `-1d`, `-1h30m`), or an ISO time with its
  zone (`2026-12-07T09:00:00Z`).
- Strings are quoted when YAML would read them as something else: `"True"`, `"{default}"`.
- JSON held in a text column is written as text, in quotes.

## What a rule case proves, and what it does not

With `expect: alert` the query returns at least one row (exactly `count` if given); with
`no_alert` none. The result must also hold the columns Defender needs to raise an alert:
`Timestamp`, `ReportId` unless the query reads only `Alert` tables, `DeviceId` when it reads a
`Device` table, and every column the rule maps in `entity_mappings` and `custom_details`.

The emulator queries every row a case gives, where Defender reads only the rule's look-back, so a
case cannot show that an old event is ignored. Rows are the author's idea of what Defender writes:
if the rows and the query share a mistake, both agree. Copy `ActionType` values from the schema
reference, not from memory.

## House rules for good cases

- Write the behaviour first (`alert` or `rows`), then the closest legitimate lookalikes, each with a
  `description` saying why it is fine.
- Every file has at least one case of each kind.
- A lookalike changes one thing that matters (the parent process, the account, the count), so the
  case shows which condition the query depends on.
