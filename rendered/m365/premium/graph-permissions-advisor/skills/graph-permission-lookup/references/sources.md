# Sources

The scripts are MIT, with this repository. The data is below; each row gives its own licence.

| File | Source | Licence | Read | sha256 | Changes |
|---|---|---|---|---|---|
| `graph-paths.json` | microsoftgraph/microsoft-graph-devx-content at commit `bcb5be07d6edd0a30357c0bac2cb0fe7134d8a15`, `permissions/new/permissions.json` | MIT, Copyright (c) 2020 Microsoft Graph, in `LICENSE-graph-data.txt` | 2026-12-20 | `d24378dcc575efec6da35ecccf200731f53a6784cbf26682bbdf19e4d880d197` | Paths, methods, schemes, levels and consent kept; descriptions and other fields left out; rows for one path and method merged |
| `narrower.json`, Selected scopes | microsoftgraph/microsoft-graph-docs-contrib at commit `bb9ba2fd2eb76d168b667f522aeda0d3c22fadc1`, `concepts/permissions-selected-overview.md` ([page](https://learn.microsoft.com/en-us/graph/permissions-selected-overview)) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | 2026-12-20 | `7e0684b9b98aaa2827431b4e4bf3d942296a6cd6066664cea7a9f5e2ebf40438` | The scope names, extracted |
| `narrower.json`, the `/me` note | microsoftgraph/microsoft-graph-docs-contrib at commit `bb9ba2fd2eb76d168b667f522aeda0d3c22fadc1`, `api-reference/v1.0/includes/me-apis-sign-in-note.md` | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | 2026-12-20 | `897c1affb911d95c516be327368a6bbb53a8e8f730a7428ed14e0f6e1234f1e8` | One sentence kept, with its source and digest in the file |
| `narrower.json`, Exchange roles | [RBAC for Applications in Exchange Online](https://learn.microsoft.com/en-us/exchange/permissions-exo/application-rbac), page updated 27 October 2026 | Unconfirmed: the page has no public source repository | 2026-12-20 | None: read by a person, never fetched | Facts only: the role names and the Graph permission names each carries, typed into `extract/build_narrower.py`. No text from the page is kept |
| `narrower.json`, constraints and administrative units | [Graph permissions overview](https://learn.microsoft.com/en-us/graph/permissions-overview) and [Assign Microsoft Entra roles](https://learn.microsoft.com/en-us/entra/identity/role-based-access-control/manage-roles-portal) | Facts only | 2026-12-20 | None: constants in `extract/build_narrower.py` | Names listed, nothing else kept |

To refresh, run the scripts in `extract/` in this skill's repository folder; the Exchange roles
are checked against the page by hand.
