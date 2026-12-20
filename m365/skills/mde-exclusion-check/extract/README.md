# Building the exclusion rules

`build_exclusion_rules.py` writes `references/exclusion-rules.json`. It needs network access; the
skill's scripts never do, and this folder is never packaged.

```sh
python extract/build_exclusion_rules.py    # from the skill folder
```

It reads six Microsoft Learn pages as Markdown (`Accept: text/markdown`) from
`learn.microsoft.com/en-us/defender-endpoint/`:

| Page | What it gives |
|---|---|
| `defender-endpoint-exclusions-common-mistakes` | never-exclude folders, extensions and processes for Windows, Linux and macOS |
| `microsoft-defender-antivirus-exclusions-overview` | system variables and where they resolve, the wildcard limit, contextual keywords and values |
| `microsoft-defender-antivirus-exclusions-windows-server` | built-in and automatic server role exclusions |
| `attack-surface-reduction-rules-overview` | the ASR rules and whether each honours antivirus file and folder exclusions |
| `linux-exclusions`, `mac-exclusions` | the sentences behind the Linux and macOS rules |

Licence: these pages were published from MicrosoftDocs/defender-docs under CC BY 4.0. That
repository returned 404 on 20 December 2026, so the licence of the live pages could not be
re-confirmed; the JSON records this. Every quoted sentence is checked to be on its page, and the
build stops when a list comes back short. Review the diff before committing.

Last run: 20 December 2026. 38 extensions, 39 Windows processes, 19 ASR rules, 12 server lists.
