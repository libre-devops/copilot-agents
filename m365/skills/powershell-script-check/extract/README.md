# Building the PowerShell rules

`build_powershell_rules.py` writes `references/powershell-rules.json`. It needs network access; the
skill's scripts never do, and this folder is never packaged.

```sh
python extract/build_powershell_rules.py    # from the skill folder
```

| Read from | What it gives | Licence |
|---|---|---|
| `reference/docs-conceptual/developer/cmdlet/approved-verbs-for-windows-powershell-commands.md` in MicrosoftDocs/PowerShell-Docs | approved verbs, groups, alias prefixes, synonyms to avoid, reserved verbs | CC BY 4.0 |
| `src/System.Management.Automation/engine/InitialSessionState.cs` in PowerShell/PowerShell | built-in aliases, and which are left out on Linux and macOS (`#if !UNIX`) or in PowerShell 7 (`#if !CORECLR`) | MIT |
| `Engine/Helper.cs` and `Rules/AvoidUsingPlainTextForPassword.cs` in PowerShell/PSScriptAnalyzer | the state-changing verbs and password names the rules use | MIT |
| `docs/Rules/<rule>.md` in PowerShell/PSScriptAnalyzer | the first sentence of each rule the check follows | MIT |
| `content/docs/documents/powershell-standards.mdx` in libre-devops/libredevops-dot-org | the sentences behind the house rules | MIT |

Every house sentence is checked to be in the standard. The build stops when fewer than 90 verbs or
120 aliases are read, or a list has moved. Review the diff before committing.

PSScriptAnalyzer's rule page lists Password, Pass, Passwords, Passphrase, Passphrases and
PasswordParam; its code matches Password, Passphrase, Cred and Credential anywhere in the name. The
check follows the code.

Last run: 20 December 2026. 100 verbs, 5 reserved, 146 aliases, 29 quoted sentences.
