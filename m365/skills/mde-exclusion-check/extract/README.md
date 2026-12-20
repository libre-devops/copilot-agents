# Building the exclusion rules

`build_exclusion_rules.py` writes `references/exclusion-rules.json`. It needs network access; the
skill's scripts never do, and this folder is never packaged.

```sh
python extract/build_exclusion_rules.py                                    # from the skill folder
python extract/build_exclusion_rules.py --pages DIR --read-date YYYY-MM-DD  # saved <page>.md files
```

It reads six Microsoft Learn pages as Markdown (`Accept: text/markdown`) from
`learn.microsoft.com/en-us/defender-endpoint/`:

| Page | What it gives |
|---|---|
| `defender-endpoint-exclusions-common-mistakes` | never-exclude folders, extensions and processes for Windows, Linux and macOS |
| `microsoft-defender-antivirus-exclusions-overview` | system variables and where they resolve, the wildcard limit, contextual keywords and values |
| `microsoft-defender-antivirus-exclusions-windows-server` | built-in and automatic server role exclusions |
| `attack-surface-reduction-rules-overview` | the ASR rule names and whether each honours antivirus file and folder exclusions |
| `linux-exclusions`, `mac-exclusions` | the sections behind the Linux and macOS rules |

## Licence: facts only

The pages name MicrosoftDocs/defender-docs (CC BY 4.0) as their source. That repository returned
404 on 20 December 2026, and the
[Microsoft Learn terms of use](https://learn.microsoft.com/en-us/legal/termsofuse) default to
personal, non-commercial use. A licence to copy the pages' text cannot be confirmed, so the JSON
keeps only facts about the product: paths, extensions, process names, variables and what they
resolve to, the wildcard limit, contextual keywords, ASR rule names, server role lists, and page
titles and section headings. No sentence of the pages is stored.

Each rule the check applies is stated in our own words in `rules`, with the page and section that
hold it, and the check cites that page and section. The build stops when a section is missing, when
a short phrase that marks a rule is no longer in its section (the phrase is matched, never
stored), when a list entry has words it does not know, or when a list comes back short. Review the
diff before committing.

Last run: 20 December 2026, from the pages saved that day (their sha256 matches the JSON). 38
extensions, 39 Windows processes, 19 ASR rules, 12 server lists, 26 rules.
