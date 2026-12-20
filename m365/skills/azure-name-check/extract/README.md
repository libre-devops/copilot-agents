# Building the naming references

`build_names.py` writes the three files in `references/`. It needs network access; the skill's
scripts never do, and this folder is never packaged.

```sh
python extract/build_names.py    # from the skill folder
```

| Output | Read from | Licence |
|---|---|---|
| `microsoft-name-rules.json` | `articles/azure-resource-manager/management/resource-name-rules.md` in MicrosoftDocs/azure-docs | CC BY 4.0 |
| `reserved-words.json` | `articles/azure-resource-manager/troubleshooting/error-reserved-resource-name.md` in the same repository | CC BY 4.0 |
| `house-convention.json` | the convention's published JSON | MIT |

The valid characters text is kept as written and translated into rules: allowed characters, start
and end, forbidden characters and sequences, fixed values. A sentence it cannot translate is kept
under `unchecked` and reported by the check, never guessed. Notes under a table go to the rows that
point to them; the virtual machine note sets the host name rule. The build stops when the page has
fewer than 300 rows or a reserved word list is empty. Review the diff before committing.

Last run: 20 December 2026. 403 rows, 10 with a sentence left unchecked.
