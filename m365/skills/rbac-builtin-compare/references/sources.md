# Sources

| File | Source | Licence | Changes |
|---|---|---|---|
| `builtin-roles.json` | MicrosoftDocs/azure-docs at commit `f7b00714dc559976c34e092517f43fa29f577669`, every page under `articles/role-based-access-control/built-in-roles/` ([Azure built-in roles](https://learn.microsoft.com/en-us/azure/role-based-access-control/built-in-roles)) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Each role's JSON definition extracted; name, id, description (en and em dashes written as hyphens) and permission lists kept; grant counts and the privileged flag added |

Grant counts use the operations list in the `rbac-role-check` skill, from the same commit. Read on
20 December 2026 by `extract/build_roles.py` in this skill's repository folder.
