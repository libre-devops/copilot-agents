# Building the role check references

`build_operations.py` reads the Azure RBAC documentation over the network and writes
`operations.csv`, `operations-source.json`, `privileged.json` and `limits.json` in `references/`.
`escalation.json` is written by hand; the tests prove every operation it names is in
`operations.csv`. The skill's scripts never use the network, and this folder is never packaged.

```sh
python extract/build_operations.py                 # from the skill folder
python extract/build_operations.py --ref <commit>  # another azure-docs commit
```

| Output | Read from |
|---|---|
| `operations.csv` | Every page under `articles/role-based-access-control/permissions/` in MicrosoftDocs/azure-docs, CC BY 4.0 |
| `privileged.json` | The Privileged administrator role definition table in `role-definitions.md` |
| `limits.json` | `custom-roles.md`; each limit is written only when its sentence is on the page |

The build stops when a page changes shape, rather than writing a partial file. Run
`rbac-builtin-compare/extract/build_roles.py` after this one: it counts built-in role grants
against this list. Review the diff before committing.

Last run: 20 December 2026. `operations.csv` is 2,424,899 bytes: 14,100 control plane and 3,987 data
plane operations.
