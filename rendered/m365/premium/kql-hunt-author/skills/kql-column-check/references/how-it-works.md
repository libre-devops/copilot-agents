# How the column check works, and what it cannot see

## The references

| File | Holds | Source |
|---|---|---|
| `tables-defender.json` | every table in the Defender XDR advanced hunting schema reference, with column names and types | Each table's page under the [advanced hunting schema reference](https://learn.microsoft.com/en-us/defender-xdr/advanced-hunting-schema-tables) |
| `tables-sentinel.json` | the Sentinel (Log Analytics) workspace tables most rules and hunts read, including the workspace copies of the Defender tables | Each table's page in the [Azure Monitor Logs table reference](https://learn.microsoft.com/en-us/azure/azure-monitor/reference/tables/securityincident) |
| `renames.json` | tables, columns and `ActionType` values Microsoft renamed or removed, each with the sentence that says so | [Advanced hunting schema naming changes](https://learn.microsoft.com/en-us/defender-xdr/advanced-hunting-schema-changes) |

Each file records the date it was read. Only names and types are kept, which are facts about the
product; no description text is copied. `extract/build_tables.py` rebuilds all three.

## Two references, two copies of a table

A Defender table streamed into a Sentinel workspace is a different copy. The workspace copy adds
columns (`TimeGenerated`, `TenantId`, `Type`) and its reference page sometimes spells a column
differently (`ISP` where advanced hunting writes `Isp`). The Azure Monitor page for
`DeviceProcessEvents` lists `TimeGenerated` and no `Timestamp`. Kusto column names are case
sensitive, and only the tenant can say which spelling it has: run `TABLE | getschema`. The check
reports these as `CHECK`, not `FAIL`.

Some advanced hunting tables have no Azure Monitor page (the `DeviceTvm*` assessment tables,
`EntraIdSignInEvents`, `ExposureGraph*` and others: `not_found` in `tables-sentinel.json`).
Querying one with `--target sentinel` gives a `CHECK`.

## Reading a query without a parser

The script blanks comments and string literals, then reads names with patterns:

- **Tables** are the first name of each statement (after `let x =` too), the names after `union`,
  and the first name inside `join (...)`, `lookup (...)` and `materialize(...)`.
- **Names the query makes** are not columns: `let` names, anything assigned with `=`
  (`extend`, `project`, `summarize`, `project-rename`), `Name:type` declarations, `as` names, the
  names after `with` in `parse`, and `mv-expand` assignments.
- **Columns** are the remaining names that start with a capital letter or match a column of a
  table read, excluding function calls (a name followed by `(`) and properties (a name after `.`).

A name is a `FAIL` when every table the query reads is known and the name is in none of them. It
is a `CHECK` when the query also reads something unknown (a function, a watchlist, a custom
table) or reshapes rows (`evaluate`, `bag_unpack`, `parse_json`), since the name may come from
there.

## What it cannot see

- Which table a column belongs to when a query reads several: a column of any table read passes.
- Columns made by plugins, by `bag_unpack`, or by functions the reference does not describe.
- Lower case column names it does not already know (some Sentinel tables use them).
- Whether the tenant has the table at all, or its licence.
- The query's logic. Run it in the Kusto emulator (`ldo xdr detections test`) or in the product.

## Test case files

For a file with `cases`, every table in `rows` must be in the reference, every column in the
table, and every value of the column's type, as the case runner reads them:

| Type | Write |
|---|---|
| `string` | text, quoted when YAML would read it as something else; JSON held in a text column is written as text, in quotes |
| `int`, `long` | a whole number |
| `real` | a number |
| `bool` | `true` or `false` |
| `datetime` | `now`, an offset back from now (`-10m`, `-2h`, `-1h30m`), or an ISO time with its zone |
| `guid` | a GUID |
| `timespan` | `hh:mm:ss` or `d.hh:mm:ss` |
| `dynamic` | any value |

The schema pages spell some types their own way; the check reads `boolean` as `bool`, `integer`
as `int`, `enum` as `string` and `object` as `dynamic`. The value rules are those of the case
reader in ldo-cli (`microsoft/detections/testing.py`, MIT), read on 20 December 2026.

## Your own tables

Pass `--tables FILE` with `{"tables": {"Name": {"Column": "type"}}}`, the same shape ldo-cli takes,
to check custom tables (`*_CL`), watchlist columns or anything the references lack.
