# Building the table references

`build_tables.py` reads Microsoft Learn as Markdown and writes `references/tables-defender.json`,
`references/tables-sentinel.json` and `references/renames.json`. It needs network access; the
skill's scripts never do, and this folder is never packaged.

```sh
python extract/build_tables.py    # from the skill folder, about two minutes
```

| Output | Read from |
|---|---|
| `tables-defender.json` | the [advanced hunting schema reference](https://learn.microsoft.com/en-us/defender-xdr/advanced-hunting-schema-tables) index, then each table's page |
| `tables-sentinel.json` | the [Azure Monitor Logs table reference](https://learn.microsoft.com/en-us/azure/azure-monitor/reference/tables/securityincident) page of each table in `SENTINEL_TABLES` and of each Defender table |
| `renames.json` | the [naming changes](https://learn.microsoft.com/en-us/defender-xdr/advanced-hunting-schema-changes) page; each entry is written only when its old and new names are on the page |

Only column names and types are kept: facts about the product, not Microsoft's text. A table whose
page has no column table, or no page at all, is left out and listed, never guessed. Review the
diff before committing: Microsoft changes these pages often.

Last run: 20 December 2026. 66 Defender tables; 89 workspace tables, with 22 advanced hunting
tables that have no Azure Monitor page (listed in `not_found`).
