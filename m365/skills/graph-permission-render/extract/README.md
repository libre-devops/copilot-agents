# Building the render references

`build_ids.py` reads the sources over the network and writes `references/ids.json`. The skill's
script never uses the network, and this folder is never packaged.

```sh
python extract/build_ids.py    # from the skill folder
```

| Output | Read from |
|---|---|
| `ids.json` | `permissions-reference.md` in microsoftgraph/microsoft-graph-docs-contrib, CC BY 4.0, for every application and delegated id; `provisioningInfo.json` in microsoftgraph/microsoft-graph-devx-content, MIT, to list the names whose ids disagree |

Both repositories are pinned to a commit. Review the diff before committing.

Last run: 20 December 2026. `ids.json` is 114,477 bytes: 1,038 permissions, 4 with ids that disagree.
