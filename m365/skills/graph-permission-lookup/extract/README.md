# Building the lookup references

The scripts here read the sources over the network and write the files in `references/`. The
skill's script never uses the network, and this folder is never packaged.

```sh
python extract/build_index.py      # from the skill folder: graph-paths.json and LICENSE-graph-data.txt
python extract/build_narrower.py   # narrower.json
```

| Output | Read from |
|---|---|
| `graph-paths.json`, `LICENSE-graph-data.txt` | `permissions/new/permissions.json` and `LICENSE` in microsoftgraph/microsoft-graph-devx-content, MIT, pinned to a commit (`--ref` for another) |
| `narrower.json` | `permissions-selected-overview.md` and the `/me` sign-in note in microsoftgraph/microsoft-graph-docs-contrib, CC BY 4.0, pinned to a commit; the Exchange roles from `EXCHANGE_ROLES` in the script, facts read by a person from the RBAC for Applications in Exchange Online page, which has no public source repository and is never fetched |

Each fetched source is recorded with its commit, sha256 and the date it was read; the Exchange
roles with the page, its updated date and the date it was read. A build stops when a
source changes shape, rather than writing a partial file. Review the diff before committing.

Last run: 20 December 2026. `graph-paths.json` is 1,869,296 bytes: 986 permissions, 7,821 paths.
