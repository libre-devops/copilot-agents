# Sources

The code in this skill is MIT, like the rest of this repository. The data in `references/` comes
from the sources below, each under its own licence. The `extract/` scripts in this skill's
repository folder rebuild every data file and record what they read.

| File | Source | Licence | Read | sha256 | Changes |
|---|---|---|---|---|---|
| `powershell-rules.json` | [Approved verbs for PowerShell commands](https://learn.microsoft.com/en-us/powershell/scripting/developer/cmdlet/approved-verbs-for-windows-powershell-commands), from MicrosoftDocs/PowerShell-Docs | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), (c) Microsoft | 2026-12-20 | `2428138112d10d9884061668ef466a68b8027b7ee811696a0f77ca45858efca5` | The verbs with their groups, alias prefixes and synonyms to avoid, and the reserved verbs |
| `powershell-rules.json` | PowerShell/PowerShell, `src/System.Management.Automation/engine/InitialSessionState.cs` | MIT, (c) Microsoft Corporation, in `LICENSE-PowerShell.txt` | 2026-12-20 | `dcc1ec36a36578abf7e0dd735c265a1b3262948b7000ee31cc677422592790ef` | The built-in aliases and the platforms each exists on |
| `powershell-rules.json` | PowerShell/PSScriptAnalyzer, `Engine/Helper.cs` | MIT, (c) Microsoft Corporation, in `LICENSE-PSScriptAnalyzer.txt` | 2026-12-20 | `ef9ffb3defaa107c2a1a0aa6efdc4a54ec639f08b9f32f4dbbc31aedc634a219` | The state-changing verbs |
| `powershell-rules.json` | PowerShell/PSScriptAnalyzer, `Rules/AvoidUsingPlainTextForPassword.cs` | MIT, (c) Microsoft Corporation, in `LICENSE-PSScriptAnalyzer.txt` | 2026-12-20 | `0b6d19073800523745439a4b3da985c1a329e584616f10daba73deaccfea25e6` | The parameter names the rule treats as passwords |
| `powershell-rules.json` | [Libre DevOps PowerShell Standard](https://libredevops.org/docs/documents/powershell-standards), from libre-devops/libredevops-dot-org | MIT, (c) 2022 libre-devops, in `LICENSE-libredevops-dot-org.txt` | 2026-12-20 | `8a7a2e53921e72b31e05bbc354bdd22101110a07c076685443341fb91a8a7d1f` | The standard's own sentences extracted |
| `powershell-rules.json` | PowerShell/PSScriptAnalyzer, `docs/Rules/UseApprovedVerbs.md` | MIT, (c) Microsoft Corporation, in `LICENSE-PSScriptAnalyzer.txt` | 2026-12-20 | `e6bfec7a1bcd9f78f1479021113da899fe85169f0ef10a110293fb5089a19fbd` | The rule's first sentence |
| `powershell-rules.json` | PowerShell/PSScriptAnalyzer, `docs/Rules/UseSingularNouns.md` | MIT, (c) Microsoft Corporation, in `LICENSE-PSScriptAnalyzer.txt` | 2026-12-20 | `38c623c4964125d28c19493a30eefcbd38ea7f26883772e34c5316f56f233647` | The rule's first sentence |
| `powershell-rules.json` | PowerShell/PSScriptAnalyzer, `docs/Rules/UseShouldProcessForStateChangingFunctions.md` | MIT, (c) Microsoft Corporation, in `LICENSE-PSScriptAnalyzer.txt` | 2026-12-20 | `a2ffa931ae73a211a42a4fb89e0fcc6c32336eaa45cb3b0b410f5671e7a3d434` | The rule's first sentence |
| `powershell-rules.json` | PowerShell/PSScriptAnalyzer, `docs/Rules/AvoidUsingCmdletAliases.md` | MIT, (c) Microsoft Corporation, in `LICENSE-PSScriptAnalyzer.txt` | 2026-12-20 | `66fd1d83bbed46c0e9137b64e724ae97a30c1d869e4060a5478a65cc3373e96f` | The rule's first sentence |
| `powershell-rules.json` | PowerShell/PSScriptAnalyzer, `docs/Rules/AvoidUsingPlainTextForPassword.md` | MIT, (c) Microsoft Corporation, in `LICENSE-PSScriptAnalyzer.txt` | 2026-12-20 | `413bc437c9cfd2d1890cef45a35a6fa7a10bb47a88f70a92fc0e7e80cbdab358` | The rule's first sentence |
| `powershell-rules.json` | PowerShell/PSScriptAnalyzer, `docs/Rules/AvoidUsingConvertToSecureStringWithPlainText.md` | MIT, (c) Microsoft Corporation, in `LICENSE-PSScriptAnalyzer.txt` | 2026-12-20 | `1f75cc81f5d1d31e187b20e83b1e03fce2e0ac78ef0bf1e38ee2ef64505c0f4a` | The rule's first sentence |
| `powershell-rules.json` | PowerShell/PSScriptAnalyzer, `docs/Rules/AvoidUsingWriteHost.md` | MIT, (c) Microsoft Corporation, in `LICENSE-PSScriptAnalyzer.txt` | 2026-12-20 | `ac33a39ef8df0f9c290e302bab676fa8906f34bf8d15da35855fdd4ca09a1b12` | The rule's first sentence |
| `powershell-rules.json` | PowerShell/PSScriptAnalyzer, `docs/Rules/AvoidUsingInvokeExpression.md` | MIT, (c) Microsoft Corporation, in `LICENSE-PSScriptAnalyzer.txt` | 2026-12-20 | `71693e5344d67afc5ce21f9cc83aba9152569ae3ef7bf530fbdcb87279c97a7c` | The rule's first sentence |
| `powershell-rules.json` | PowerShell/PSScriptAnalyzer, `docs/Rules/AvoidUsingEmptyCatchBlock.md` | MIT, (c) Microsoft Corporation, in `LICENSE-PSScriptAnalyzer.txt` | 2026-12-20 | `5bc4e5d72f4bfb2e615c47319799cad32e5efe77185220cfbc2fb2ca717f6a7f` | The rule's first sentence |
| `powershell-rules.json` | PowerShell/PSScriptAnalyzer, `docs/Rules/AvoidGlobalVars.md` | MIT, (c) Microsoft Corporation, in `LICENSE-PSScriptAnalyzer.txt` | 2026-12-20 | `85f2c16a783ce063558e3c0bbba8a4d5d88783f4b0c639decccd1038f2f000e6` | The rule's first sentence |
| `good-script.txt` | written for this skill | MIT, this repository |  | `` |  |
| `bad-script.txt` | written for this skill | MIT, this repository |  | `` |  |
| `how-it-works.md` | written for this skill | MIT, this repository |  | `` |  |
