# Sources

| File | Source | Licence | Changes |
|---|---|---|---|
| `operations.csv`, `operations-source.json` | MicrosoftDocs/azure-docs at commit `f7b00714dc559976c34e092517f43fa29f577669`, every page under `articles/role-based-access-control/permissions/` ([Azure permissions](https://learn.microsoft.com/en-us/azure/role-based-access-control/resource-provider-operations)) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Operation strings, plane and description extracted from the tables and reformatted as CSV; duplicates merged |
| `privileged.json` | The same commit, `role-definitions.md`, Privileged administrator role definition ([page](https://learn.microsoft.com/en-us/azure/role-based-access-control/role-definitions#privileged-administrator-role-definition)) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | The action list extracted |
| `limits.json` | The same commit, `custom-roles.md` ([page](https://learn.microsoft.com/en-us/azure/role-based-access-control/custom-roles)) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Each limit kept with the sentence it comes from |
| `escalation.json` | Written for this skill from the pages each rule links: [role definitions](https://learn.microsoft.com/en-us/azure/role-based-access-control/role-definitions), [elevate access](https://learn.microsoft.com/en-us/azure/role-based-access-control/elevate-access-global-admin), [managed identity best practice](https://learn.microsoft.com/en-us/entra/identity/managed-identities-azure-resources/managed-identity-best-practice-recommendations), [Run Command](https://learn.microsoft.com/en-us/azure/virtual-machines/run-command-overview), [deployment scripts](https://learn.microsoft.com/en-us/azure/azure-resource-manager/templates/deployment-script-template) | MIT, with this repository | Not extracted: the rules summarise those pages |

Read on 20 December 2026 by `extract/build_operations.py` in this skill's repository folder.
