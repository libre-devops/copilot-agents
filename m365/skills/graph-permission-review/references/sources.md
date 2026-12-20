# Sources

| File | Source | Licence | Changes |
|---|---|---|---|
| `permissions.json` | microsoftgraph/microsoft-graph-devx-content at commit `bcb5be07d6edd0a30357c0bac2cb0fe7134d8a15`: `permissions/new/permissions.json` (levels, consent, descriptions) and `provisioningInfo.json` (ids, cross-checked) | MIT, Copyright (c) 2020 Microsoft Graph, in `LICENSE-graph-data.txt` | Kept per scheme: level, admin consent, admin description; ids added |
| `permissions.json`, ids | microsoftgraph/microsoft-graph-docs-contrib at commit `bb9ba2fd2eb76d168b667f522aeda0d3c22fadc1`, `concepts/permissions-reference.md` ([page](https://learn.microsoft.com/en-us/graph/permissions-reference)) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Application and delegated ids extracted and reformatted |
| `risk.json` | The same graph docs commit: `api-reference/beta/resources/agentid-platform-overview.md` (permissions blocked for agents) and `concepts/permissions-overview.md` (use with caution); MicrosoftDocs/entra-docs at commit `b38714994adddaa78114e6550c2adaa5c6c340df`, `grant-admin-consent.md` | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Names and phrases extracted |
| `consent.json` | MicrosoftDocs/entra-docs at commit `b38714994adddaa78114e6550c2adaa5c6c340df`, `docs/identity/enterprise-apps/grant-admin-consent.md` ([page](https://learn.microsoft.com/en-us/entra/identity/enterprise-apps/grant-admin-consent)) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Role names and the sentence each comes from |
| `limits.json` | The same graph docs commit, `concepts/includes/msgraph-permissions-limits.md` ([page](https://learn.microsoft.com/en-us/graph/permissions-overview#limits-on-requested-permissions-per-app)) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Table extracted and reformatted |

Read on 20 December 2026 by `extract/build_permissions.py` in this skill's repository folder.
