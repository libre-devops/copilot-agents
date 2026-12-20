# Sources

The code in this skill is MIT, like the rest of this repository. The data in `references/` comes
from the sources below, each under its own licence. The `extract/` scripts in this skill's
repository folder rebuild every data file and record what they read.

| File | Source | Licence | Read | sha256 | Changes |
|---|---|---|---|---|---|
| `microsoft-name-rules.json` | [Naming rules and restrictions for Azure resources](https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/resource-name-rules), from MicrosoftDocs/azure-docs | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), (c) Microsoft | 2026-12-20 | `0c4b02b77da2aa2859900ea02f5c6eb30456dd2f46eb3c0bc671977cc9c7e5d0` | Table rows extracted (type, entity, scope, length, valid characters as written); the characters translated into checks by the extract; page updated 12/07/2026 |
| `reserved-words.json` | [Resolve reserved resource name errors](https://learn.microsoft.com/en-us/azure/azure-resource-manager/troubleshooting/error-reserved-resource-name), from MicrosoftDocs/azure-docs | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), (c) Microsoft | 2026-12-20 | `9ebbcd998f6c2d3ae1ec5db3ba507c2aa25f3dca1ce69a781238549c83b81b49` | The reserved words and the sentence saying where they apply |
| `house-convention.json` | [Libre DevOps Azure naming convention](https://libredevops.org/docs/documents/azure-naming-convention), the JSON the site publishes from libre-devops/libredevops-dot-org | MIT, (c) 2022 libre-devops, in `LICENSE-libredevops-dot-org.txt` | 2026-12-20 | `94c5643f9ec46742ceed723e8f680bab7c38bc960b0d6232866bea8ba1dd9440` | The tokens, azurerm name attributes and resource entries, kept as published |
| `good-names.txt` | written for this skill | MIT, this repository |  | `` |  |
| `bad-names.txt` | written for this skill | MIT, this repository |  | `` |  |
| `names-terraform.txt` | written for this skill | MIT, this repository |  | `` |  |
| `how-it-works.md` | written for this skill | MIT, this repository |  | `` |  |
