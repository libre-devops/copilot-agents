---
name: mde-exclusion-check
description: >-
  Reviews Microsoft Defender Antivirus and Defender for Endpoint exclusions on Windows, macOS and
  Linux: requests and existing lists (CSV, JSON, Get-MpPreference output or plain lines). Checks
  Microsoft's never-exclude folders, extensions and processes, bare file names, image-name process
  exclusions, extension scope, wildcards and drive letters, environment variables as LocalSystem
  resolves them, contextual exclusion syntax, automatic Windows Server role exclusions, owner,
  review date and justification, and one list per workload, and states each exclusion's blast
  radius on ASR rules, network protection and indicators. Use for any exclusion request, audit or
  question about what an exclusion switches off. Skill version 1.0.
license: MIT; data is facts from pages of unconfirmed licence, in our own words, see references/sources.md
compatibility: Python 3.10 or later, standard library only. The sandbox Python version is not published.
---

# Defender exclusion check

Checks exclusions against Microsoft's Defender for Endpoint exclusion pages, read into
`references/exclusion-rules.json` on the date it records. It reads the values only: it cannot tell
whether the evidence is real or which server roles are installed.

## Files

| File | What it is |
|---|---|
| `scripts/check_exclusions.py` | The check. Prints `FAIL`, `CHECK` and `INFO` lines, then `Passes:` with the checks that found nothing |
| `references/exclusion-rules.json` | The never-exclude lists, system variables, wildcard and contextual rules, ASR rules and how each treats exclusions, server role exclusions, and each rule in our words with the page and section that hold it |
| `references/sources.md` | Where each data file comes from, its licence, read date and sha256 |
| `references/how-it-works.md` | Every check, how paths are matched, and what the check cannot see |
| `references/good-exclusions.csv` | Two narrow exclusions with owner, review date and evidence: they pass |
| `references/bad-exclusions.csv` | Exclusions with the mistakes the check catches |

## Steps

1. **Write the exclusions down.** One row each: type (path, folder, file, extension, process,
   contextual), value, platform, owner, review date, justification and workload. Keep what the
   request gives; leave the rest empty. Save as CSV. For an existing list, Get-MpPreference output
   works as it is.
2. **Run the check.** `python scripts/check_exclusions.py exclusions.csv`. Add `--platform` when
   the values do not show it (bare names such as `java`).
3. **Read the never-exclude lines first.** A `FAIL` there is a `REJECT`: name the entry, and cite
   the Learn page and section in the line's brackets.
4. **State the blast radius** from the `INFO` lines, every time: a process exclusion stops network
   protection and every ASR rule for that process; a path or extension exclusion stops file and
   certificate indicators and the ASR rules listed as honouring antivirus exclusions.
5. **Propose the narrowest form** that fixes the evidence: a contextual exclusion (Windows only),
   then a fully qualified file path, then a folder, then a wildcard. Run the check on the narrower
   form before giving it.
6. **Check the evidence and the record.** A named error, a reproducible failure or a measured
   impact with numbers. Without it the verdict is `INSUFFICIENT EVIDENCE`. Every exclusion needs
   an owner, a justification and a review date, even when approved.
7. **Give one verdict** per exclusion: `APPROVE`, `NARROW` (with the exact tighter value),
   `REJECT` (with the entry or rule) or `INSUFFICIENT EVIDENCE` (with what would settle it).

## Reading the output

- `FAIL`: on a never-exclude list, a form Microsoft says does not work (a bare file name on
  Windows, a wildcard image name or drive letter, more wildcards than allowed, broken contextual
  syntax), or a review date that has passed.
- `CHECK`: needs a decision: an image name, an extension, a path inside a never-exclude folder, a
  variable that resolves somewhere else for LocalSystem, a duplicate of an automatic server role
  exclusion (those cover real-time protection only, not scans), a missing owner, date or reason,
  one list for several workloads.
- `INFO`: blast radius, where variables resolve, the ASR rules that honour antivirus exclusions,
  the read date, and what is not assessed.
- `[Learn, page: section]`: the Microsoft Learn page and section behind the line. Their URLs are
  in `references/exclusion-rules.json`.
- `Passes:` the checks that found nothing.

## If the script cannot run

Answer from the files in `references/` instead, and mark the result "not checked by script".

## Do not

- Do not approve anything on a never-exclude list, whoever trusts it.
- Do not apply, remove or deploy an exclusion, or say one has been applied.
- Do not treat a `CHECK` as a pass.
