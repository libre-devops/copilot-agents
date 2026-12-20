# How the PowerShell check works

The check reads PowerShell as text with the Python standard library. It blanks comments and
strings (including here-strings and `$( )` inside double quotes), finds each `function` or `filter`
and its body by brace matching, reads the attributes and `param()` block at the top of the body,
and reads the comment-based help inside the body or just before the `function` keyword. A command
is a word in command position: at the start of a line, or after `|`, `;`, `{`, `(`, `=` or `&`,
and not followed by `=` (a hashtable key).

## Checks

| Check | What it finds | Source |
|---|---|---|
| naming | not Verb-Noun, a reserved verb, a verb not on the approved list (with the approved verb when the word is a listed synonym), verb casing, a noun that is not PascalCase or looks plural, a noun without the prefix (a `FAIL` for an exported function of a module, a `CHECK` elsewhere) | approved verbs page, PSScriptAnalyzer `UseApprovedVerbs` and `UseSingularNouns`, house standard |
| binding and help | no `[CmdletBinding()]`, parameters after the function name, no `.SYNOPSIS`, `.DESCRIPTION` or `.EXAMPLE`, a parameter with no `.PARAMETER`, no `.OUTPUTS` | house standard |
| parameters | untyped parameters, a parameter whose name holds Password, Passphrase, Cred or Credential typed as a string or object | PSScriptAnalyzer `AvoidUsingPlainTextForPassword`, house standard |
| should process | a New, Set, Remove, Start, Stop, Restart, Reset or Update function with no `SupportsShouldProcess`, `SupportsShouldProcess` with no `$PSCmdlet.ShouldProcess()` call, a call to a state-changing cmdlet from a function that does not support it | PSScriptAnalyzer `UseShouldProcessForStateChangingFunctions`, house standard |
| preamble | a script without `Set-StrictMode -Version Latest` and `$ErrorActionPreference` at the top, a module function without them | house standard |
| secrets | a literal assigned to, defaulted for or passed as a secret-named variable or parameter, account keys, SAS signatures and private keys in strings, `ConvertTo-SecureString -AsPlainText` | PSScriptAnalyzer `AvoidUsingConvertToSecureStringWithPlainText`, house standard |
| aliases | every built-in alias in command position, saying when it only exists on Windows (Linux and macOS run the native command) or only in Windows PowerShell 5.1 | PowerShell's alias table, PSScriptAnalyzer `AvoidUsingCmdletAliases`, house standard |
| output and errors | `Write-Host` outside a Show function, `Invoke-Expression` (a `FAIL` when the string holds a variable), `Format-*` inside a function, empty `catch`, `-ErrorAction SilentlyContinue`, `$?`, `$global:` assignments, backtick continuations, `Install-Module` or `Install-PSResource` without an exact version | PSScriptAnalyzer rules, house standard |

The state-changing cmdlets that change nothing outside the session (`Set-StrictMode`,
`Set-Variable`, `Set-Location`, `New-Object`, `Start-Sleep` and similar) are listed in the script
and never reported.

## What it cannot see

- Parse errors. Code the check reads may still fail to parse.
- Whether a cmdlet, parameter or module exists, and which PowerShell version has it.
- Aliases defined by modules or profiles, and implicit `Get-` aliases.
- PSScriptAnalyzer's other rules, formatting and Pester results.
