# Sources

The scripts are MIT, with this repository. The data is below; each row gives its own licence.

| File | Source | Licence | Read | sha256 | Changes |
|---|---|---|---|---|---|
| `permissions.json` | microsoftgraph/microsoft-graph-devx-content at commit `bcb5be07d6edd0a30357c0bac2cb0fe7134d8a15`, `permissions/new/permissions.json` (levels, consent, descriptions) | MIT, Copyright (c) 2020 Microsoft Graph, in `LICENSE-graph-data.txt` | 2026-12-20 | `d24378dcc575efec6da35ecccf200731f53a6784cbf26682bbdf19e4d880d197` | Kept per scheme: level, admin consent, admin description |
| `permissions.json`, id cross-check | microsoftgraph/microsoft-graph-devx-content at commit `bcb5be07d6edd0a30357c0bac2cb0fe7134d8a15`, `permissions/new/provisioningInfo.json` | MIT, Copyright (c) 2020 Microsoft Graph, in `LICENSE-graph-data.txt` | 2026-12-20 | `27cadabe863c73c2bd4eb82e1a88162029224868bccb8277dc3dfe0c04d38ae7` | Used only to list the names whose ids the two sources disagree on |
| `permissions.json`, ids | microsoftgraph/microsoft-graph-docs-contrib at commit `bb9ba2fd2eb76d168b667f522aeda0d3c22fadc1`, `concepts/permissions-reference.md` ([page](https://learn.microsoft.com/en-us/graph/permissions-reference)) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | 2026-12-20 | `aa2eca68fc8101dd8eb87bbd9fab7b3b353d9c0ba3457bd1dfafdf06100b7b80` | Application and delegated ids extracted and reformatted |
| `risk.json`, blocked for agents | microsoftgraph/microsoft-graph-docs-contrib at commit `bb9ba2fd2eb76d168b667f522aeda0d3c22fadc1`, `api-reference/beta/resources/agentid-platform-overview.md` | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | 2026-12-20 | `c726b6a065e3dc0fed7782cfc33681dc63522d2a882052a08e302142955fe164` | Permission names extracted |
| `risk.json`, use with caution | microsoftgraph/microsoft-graph-docs-contrib at commit `bb9ba2fd2eb76d168b667f522aeda0d3c22fadc1`, `concepts/permissions-overview.md` | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | 2026-12-20 | `ff4a4f90cf2ac1bd3fc3898a229991a9f3a4d612db35d3863bf7bfeb0380a3a1` | Permission names extracted |
| `risk.json`, tenant-wide and access control phrases | MicrosoftDocs/entra-docs at commit `b38714994adddaa78114e6550c2adaa5c6c340df`, `docs/identity/enterprise-apps/grant-admin-consent.md` | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) (1) | 2026-12-20 | `4a74da975f273fec6e69484e32e04d08869e3fea95b365413cad86657c8ef480` | Its examples of highly privileged operations (role management, all mailboxes or sites, impersonation), matched as short phrases against the admin descriptions in `permissions.json`; the build stops if the sentence leaves the page or a phrase matches nothing |
| `consent.json` | The same entra-docs file ([page](https://learn.microsoft.com/en-us/entra/identity/enterprise-apps/grant-admin-consent)) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) (1) | 2026-12-20 | `4a74da975f273fec6e69484e32e04d08869e3fea95b365413cad86657c8ef480` | Role names and the sentence each comes from |
| `limits.json` | microsoftgraph/microsoft-graph-docs-contrib at commit `bb9ba2fd2eb76d168b667f522aeda0d3c22fadc1`, `concepts/includes/msgraph-permissions-limits.md` ([page](https://learn.microsoft.com/en-us/graph/permissions-overview#limits-on-requested-permissions-per-app)) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | 2026-12-20 | `413bcd8b23489b59467083b1ccdbd7031160163c7fb93f481dc6b3286ae9636c` | Table extracted and reformatted |

(1) The entra-docs README puts the documentation under CC BY 4.0 and the code under MIT; its
`LICENSE` file holds the MIT text.

To refresh, run `extract/build_permissions.py` in this skill's repository folder.
