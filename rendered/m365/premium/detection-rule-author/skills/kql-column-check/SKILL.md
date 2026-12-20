---
name: kql-column-check
description: >-
  Checks that the tables and columns a KQL query uses exist in Microsoft Defender XDR advanced
  hunting or in a Microsoft Sentinel workspace, before anyone runs it, so a misspelt or renamed
  column cannot return an empty result that looks clean. Also checks a test case file's rows:
  every table, column and value type. Use when writing or reviewing a hunt, an analytics rule, a
  custom detection or its test cases, when a query returns nothing unexpectedly, or when moving a
  query between Defender and Sentinel. Knows renamed tables such as AADSignInEventsBeta and
  AIAgentsInfo. Skill version 1.0.
license: MIT; data are names, types and facts from Microsoft Learn, see references/sources.md
compatibility: Python 3.10 or later, standard library only. The sandbox Python version is not published.
---

# KQL column check

Checks a query, a rule or hunt file, or a test case file against the table schemas Microsoft
publishes, read into `references/` on the date each file records. It reads the query with
patterns, not a KQL parser: it catches unknown tables, misspelt, renamed and wrong-product columns,
and old `ActionType` values, and says `CHECK` when a name may come from somewhere it cannot see. It
does not run the query and cannot say whether the logic is right.

## Files

| File | What it is |
|---|---|
| `references/sources.md` | Where each reference and asset came from, its licence, date and sha256 |
| `scripts/check_columns.py` | The check. Prints `FAIL`, `CHECK` and `INFO` lines, then `Passes:` with the checks that found nothing |
| `scripts/yamlish.py` | Reads YAML with the standard library; used for rule, hunt and case files |
| `references/tables-defender.json` | Defender XDR advanced hunting tables: column names and types |
| `references/tables-sentinel.json` | Sentinel workspace tables from the Azure Monitor reference, including the workspace copies of Defender tables |
| `references/renames.json` | Renamed and removed tables, columns and values, each with its link |
| `references/how-it-works.md` | How names are read, the two copies of a Defender table, value types, and the limits |
| `references/good-hunt.txt`, `references/good-sentinel.txt`, `references/good-cases.yaml` | Examples that pass |
| `references/bad-hunt.txt`, `references/bad-cases.yaml` | Examples with the mistakes the check catches |

## Steps

1. **Name the target.** Defender XDR advanced hunting (`--target defender`) or a Sentinel
   workspace (`--target sentinel`). If the request does not say, ask: the schemas differ, and a
   Defender table in a workspace has `TimeGenerated` where advanced hunting has `Timestamp`.
2. **Write the query or the cases.** Take every table and column from the reference files, not
   from memory.
3. **Run the check.** Save the query as a `.kql` or `.txt` file (or the rule, hunt or case file as it is)
   and run `python scripts/check_columns.py <file> --target <target>`. For custom tables or
   watchlists, pass `--tables <file>` with `{"tables": {"Name": {"Column": "type"}}}`.
4. **Fix every FAIL.** Use the suggested spelling or the new name the output gives. Read each
   `CHECK`: confirm the name from its source, or say plainly that it is unconfirmed.
5. **Report.** Give the query with the target named first. Quote the reference date from the
   `INFO` line. List anything left as `CHECK` as `UNVERIFIED`, and name the gate a human runs: the
   query over a bounded time range in the product, or the test cases in the Kusto emulator.

## Reading the output

- `FAIL`: the name is wrong for this target: not in the table, misspelt, renamed, or the other
  product's column. The query would fail or return nothing.
- `CHECK`: the script cannot place the name (a function, a watchlist, a custom table, reshaped
  rows) or the two Microsoft references disagree. A person confirms it, for example with
  `TABLE | getschema`.
- `INFO`: the tables read and the date of the reference.
- `Passes:` the checks that found nothing. A pass means the names exist, not that the query is
  right.

## If the script cannot run

Answer from the files in `references/` instead, and mark the result "not checked by script".

## Do not

- Do not say a query ran, returned rows or was tested. Nothing here runs KQL.
- Do not invent a column to fill a gap. If the reference lacks it, say so and mark it `UNVERIFIED`.
- Do not use `TimeGenerated` for Defender advanced hunting or assume `Timestamp` in a workspace
  without the check.
- Do not treat a `CHECK` as a pass.
