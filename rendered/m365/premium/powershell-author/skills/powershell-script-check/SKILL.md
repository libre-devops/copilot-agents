---
name: powershell-script-check
description: >-
  Checks PowerShell scripts and modules without PowerShell: Verb-Noun names against Microsoft's
  approved and reserved verbs (with the approved verb for a known synonym), singular PascalCase
  nouns and a noun prefix, CmdletBinding, comment-based help for every parameter, typed parameters,
  password parameters typed as strings, SupportsShouldProcess on state-changing verbs and the
  ShouldProcess gate, strict mode and the error preference, literal secrets and
  ConvertTo-SecureString -AsPlainText, aliases (including those that only exist on Windows),
  Write-Host, Invoke-Expression, empty catch blocks, formatting inside functions and unpinned module
  installs. Use when writing, reviewing or fixing PowerShell. Skill version 1.0.
license: MIT; data CC BY 4.0 and MIT, see references/sources.md
compatibility: Python 3.10 or later, standard library only. The sandbox Python version is not published.
---

# PowerShell script check

Checks PowerShell against Microsoft's approved verbs page, PowerShell's built-in alias table,
PSScriptAnalyzer's rules and the house PowerShell standard, read into
`references/powershell-rules.json` on the date it records. It reads the code as text: it cannot
tell whether a cmdlet or parameter exists, and it does not replace `Invoke-ScriptAnalyzer`.

## Files

| File | What it is |
|---|---|
| `scripts/check_powershell.py` | The check. Prints `FAIL`, `CHECK` and `INFO` lines, then `Passes:` with the checks that found nothing |
| `references/powershell-rules.json` | Approved and reserved verbs with their synonyms, state-changing verbs, password parameter names, built-in aliases, and the sentence behind each rule |
| `references/sources.md` | Where each data file comes from, its licence, read date and sha256 |
| `references/how-it-works.md` | Every check, its source, and what the check cannot see |
| `references/good-script.txt` | A script that passes: help, typed parameters, a ShouldProcess gate, no secret |
| `references/bad-script.txt` | A script with the mistakes the check catches |

## Steps

1. **Decide the kind.** A script sets strict mode at the top; a module (`.psm1`) sets it in each
   function. Ask for the noun prefix when the request is for an exported function.
2. **Write it whole**, then save it as `.ps1` or `.psm1`, or as Markdown with `powershell` blocks.
3. **Run the check.** `python scripts/check_powershell.py <file> --prefix <prefix>`. Add
   `--kind module` for a module saved under another name.
4. **Fix every FAIL**, then each `CHECK`, and run the check again.
5. **Report.** Give the corrected code whole, the `INFO` line with the read date and the last
   line. Name the gates still to come: `Invoke-ScriptAnalyzer` with the repository settings and
   `Invoke-Pester`.

## Reading the output

- `FAIL`: breaks a rule PSScriptAnalyzer or the house standard enforces, or exposes a secret.
- `CHECK`: a pattern that is usually wrong (a plural-looking noun, `Write-Host`, a state change
  without ShouldProcess in a function whose verb does not say so). Fix it or give the reason.
- `INFO`: the read date, what each file was read as, and what is not assessed.
- `Passes:` the checks that found nothing.

## If the script cannot run

Answer from the files in `references/` instead, and mark the result "not checked by script".

## Do not

- Do not invent a verb: use one from `references/powershell-rules.json`.
- Do not keep a password, key or token in the code, a parameter default or `-AsPlainText`.
- Do not treat a `CHECK` as a pass.
