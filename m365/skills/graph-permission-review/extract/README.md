# Building the review references

`build_permissions.py` reads the sources over the network and writes `permissions.json`,
`risk.json`, `consent.json` and `limits.json` in `references/`. The skill's script never uses the
network, and this folder is never packaged.

```sh
python extract/build_permissions.py    # from the skill folder
```

| Output | Read from |
|---|---|
| `permissions.json` | `permissions.json` and `provisioningInfo.json` in microsoftgraph/microsoft-graph-devx-content (MIT), and `permissions-reference.md` in microsoftgraph/microsoft-graph-docs-contrib (CC BY 4.0) for the ids |
| `risk.json` | `agentid-platform-overview.md` (permissions blocked for agents) and `permissions-overview.md` (use with caution) in microsoftgraph/microsoft-graph-docs-contrib, and `grant-admin-consent.md` in MicrosoftDocs/entra-docs, CC BY 4.0 |
| `consent.json` | `grant-admin-consent.md` in MicrosoftDocs/entra-docs, CC BY 4.0; each rule is written only when its sentence is on the page |
| `limits.json` | `msgraph-permissions-limits.md` in microsoftgraph/microsoft-graph-docs-contrib, CC BY 4.0 |

All three repositories are pinned to a commit. `LICENSE-graph-data.txt` is the MIT licence the
lookup skill's build fetches from the same devx-content commit. A build stops when a source
changes shape. Review the diff before committing.

Last run: 20 December 2026. `permissions.json` is 354,508 bytes. Microsoft's two id sources disagree
on 6 scheme ids (4 permissions); the review flags them.
