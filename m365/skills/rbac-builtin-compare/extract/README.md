# Building the built-in role references

`build_roles.py` reads the Azure built-in roles pages over the network and writes
`references/builtin-roles.json`. It counts what each role grants against the operations list in
the `rbac-role-check` skill, so run that skill's extract first. The skill's script never uses the
network, and this folder is never packaged.

```sh
python extract/build_roles.py    # from the skill folder
```

| Output | Read from |
|---|---|
| `builtin-roles.json` | Every page under `articles/role-based-access-control/built-in-roles/` in MicrosoftDocs/azure-docs, CC BY 4.0, pinned to a commit; the JSON definition of each role |

Review the diff before committing.

Last run: 20 December 2026. `builtin-roles.json` is 492,861 bytes: 507 built-in roles, 23 of them
privileged.
