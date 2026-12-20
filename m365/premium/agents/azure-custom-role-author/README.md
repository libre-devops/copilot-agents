# Azure Custom Role Author

A **Microsoft 365 Copilot declarative agent** that writes and reviews least privilege **Azure
custom role** definitions, and uses a built-in role whenever one fits.

**For** platform engineers, cloud security teams and anyone who approves Azure access.

**Not yet run.** Nothing here was run in a tenant, and the skill scripts have not run in Copilot's
sandbox. Their tests pass locally on the published data only.

## What it does

- Checks every `Actions`, `NotActions`, `DataActions` and `NotDataActions` string against the
  published resource provider operations, with close matches for a misspelling.
- Expands each wildcard to what it grants today, and keeps control plane and data plane apart.
- Flags escalation paths: writes under `Microsoft.Authorization`, elevate access, managed identity
  assign, actions that return keys or secrets, run command, extensions and deployment scripts.
- Checks `AssignableScopes` and the custom role limits, each with its source.
- Compares the role with every built-in role and recommends one that fits.
- Writes the role for `az role definition create`, as `azurerm_role_definition`, or as a call to
  the organisation's custom roles module.
- Reads the organisation's own RBAC policy from its engineering standards library in
  SharePoint (the profile's `engineering_standards` scope in org mode). That policy outranks the
  skills' general guidance, and the answer cites it.

## Licence tier

**Licence** (Premium edition): for users with a Microsoft 365 Copilot licence. See
[docs/editions.md](../../../../docs/editions.md).

## Skills

| Skill | Job |
|---|---|
| `rbac-role-check` | Operation strings, planes, wildcards, escalation paths, scopes and limits; an operation search |
| `rbac-builtin-compare` | Built-in roles that cover the request, what else they grant, and covering sets |
| `rbac-role-render` | Azure CLI JSON, `azurerm` Terraform or the module call |

The data comes from the Azure RBAC documentation (CC BY 4.0), pinned to a commit. Each skill's
`extract/` folder rebuilds it.

## Install

- **App package:** `uv run just package` builds `dist/default/m365/premium/azure-custom-role-author-<version>.zip` with the skills inside, for an
  admin to upload in the Microsoft 365 admin centre or for you to sideload.
- **Agent Builder:** paste the values from `rendered/m365/premium/azure-custom-role-author/BUILD-GUIDE.md` on the Configure
  tab, then add each skill as a zip with `SKILL.md` at the root and no `tests/` or `extract/`:

  ```sh
  cd m365/skills/<skill> && zip -r ../<skill>.zip SKILL.md scripts references
  ```

## Limits

- It writes definitions; it never creates or assigns a role. A person does that.
- It cannot see your tenant's roles, assignments, deny assignments or Azure Policy.
- Operations Microsoft has not yet published are reported as not found.
- `NotActions` is not a deny: another assignment can still grant what a role leaves out.
