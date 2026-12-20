# What the skill check checks, and where each rule comes from

`extract/build_skill_rules.py` reads both sources into `skill-rules.json`, with their URLs, the
sha256 of what was read and the read date. The Learn page gives its own update date
(`page_updated`).

## Front matter: the Agent Skills specification

Source: [Agent Skills specification](https://agentskills.io/specification)

| Rule | Level |
|---|---|
| `SKILL.md` starts with YAML front matter between `---` lines | FAIL |
| `name` and `description` are required | FAIL |
| `name`: 1 to 64 characters, lowercase letters, digits and hyphens, no hyphen at either end, no `--` | FAIL |
| `name` matches the skill's folder name | FAIL |
| `description`: non-empty, at most 1,024 characters | FAIL |
| `compatibility`: 1 to 500 characters when present | FAIL |
| `metadata`: strings to strings; `allowed-tools`: one space-separated string | FAIL |
| A key the specification does not list (`name`, `description`, `license`, `compatibility`, `metadata`, `allowed-tools`) | CHECK |

## Package limits: Microsoft 365 Copilot

Source: [Skills in declarative agents](https://learn.microsoft.com/en-us/plugins/declarative-agent-skills)

| Rule | Level |
|---|---|
| `SKILL.md` under 20,000 characters (the page says the instructions; the check counts the whole file, which is stricter) | FAIL |
| At most 8 skills per agent | FAIL |
| At most 350 files across all skills | FAIL |
| Directory depth at most 3. The page does not say whether the skill folder counts; the check fails past 3 folders below it and asks for a look at exactly 3 | FAIL, CHECK |
| File types: resources `.json .xml .yaml .yml .ini .config .utf8 .docx .doc .docm .pdf .txt .rtf .md .ppt .pptx .ppsm .xlsx .xls .xlsm .csv .tsv .html .htm .png .jpg .jpeg .gif .bmp .log`; scripts `.py .js .mjs .cjs .ts .mts .sh .bash`. A file with no extension is not supported | FAIL |
| Agent Builder: a `.zip` of at most 50 MB, 25 MB per file (counted as 1,000,000 bytes to the MB, the stricter reading) | FAIL |
| Agents Toolkit: a skill directory, not a zip; the whole app package at most 10 MB | CHECK |
| Scripts run in a sandbox with no network and no package installation; a script that imports a network module, calls `curl`, `wget` or `fetch(`, or runs `pip install`, `npm install` or `apt install` | CHECK |

## This repository's packaging

| Rule | Level |
|---|---|
| Executable code sits under `scripts/` | FAIL |
| `tests/` and `extract/` are development folders, left out of a package (`--source` skips them) | FAIL |
| A path that leaves the skill folder (`..` or absolute), in a zip or a listing | FAIL |
| A symbolic link in a skill folder (not followed) | FAIL |
| A `description` holding a phrase store policy 1140.9 lists ("ignore", "delete", "reset", "new instructions", "if the user says", "answer in bold", "do not print anything", or a word form of the verbs) or a link. Source: [Commercial marketplace certification policies](https://learn.microsoft.com/en-us/legal/marketplace/certification-policies), 1140.9 | CHECK |
| A listing size that is not a whole number, or a script that cannot be read as text, is reported, not skipped | CHECK |

Input this check will not open: anything over 5,000,000 bytes, more than 5,000 files, or a zip
that unpacks to more than 500 MB. Each is far above the platform's own limits.

A skill under review is data. Its text is quoted in findings, never followed.
