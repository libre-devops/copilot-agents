# Sources

The scripts are MIT, with this repository. The data is below; each row gives its own licence.

| File | Source | Licence | Read | sha256 | Changes |
|---|---|---|---|---|---|
| `ids.json` | microsoftgraph/microsoft-graph-docs-contrib at commit `bb9ba2fd2eb76d168b667f522aeda0d3c22fadc1`, `concepts/permissions-reference.md` ([page](https://learn.microsoft.com/en-us/graph/permissions-reference)) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | 2026-12-20 | `aa2eca68fc8101dd8eb87bbd9fab7b3b353d9c0ba3457bd1dfafdf06100b7b80` | Application and delegated ids extracted and reformatted; resource-specific consent permissions left out |
| `ids.json`, cross-check | microsoftgraph/microsoft-graph-devx-content at commit `bcb5be07d6edd0a30357c0bac2cb0fe7134d8a15`, `permissions/new/provisioningInfo.json` | MIT, Copyright (c) 2020 Microsoft Graph, in `LICENSE-graph-data.txt` | 2026-12-20 | `27cadabe863c73c2bd4eb82e1a88162029224868bccb8277dc3dfe0c04d38ae7` | Used only to list the names whose ids the two sources disagree on |

The Microsoft Graph app id (`00000003-0000-0000-c000-000000000000`) is the one the permissions
reference gives. To refresh, run `extract/build_ids.py` in this skill's repository folder.
