# Graph Permissions Advisor

A **Microsoft 365 Copilot declarative agent** that works out the least privileged **Microsoft
Graph** permissions for an app, script or agent, and reviews what an app already asks for.

**For** developers, identity administrators and the people who approve admin consent.

**Not yet run.** Nothing here was run in a tenant, and the skill scripts have not run in Copilot's
sandbox. Their tests pass locally on the published data only.

## What it does

- Finds the least privileged permission for every call, for delegated (work or school, and
  personal account) and application access, from Microsoft's own permission data.
- Says which permissions need admin consent and which Microsoft Entra roles can grant it.
- Offers narrower options where they exist: `Sites.Selected` and the other Selected scopes,
  resource specific consent in Teams, RBAC for Applications in Exchange Online, and Entra roles at
  administrative unit scope.
- Reviews a manifest or a list: wrong names and ids, what is missing, what is excessive, and the
  high-risk permissions with the reason for each.
- Writes the `requiredResourceAccess` block, `azuread` Terraform, or a call to the
  organisation's service principal module, with the published ids.
- Reads the organisation's own consent policy from its engineering standards library in
  SharePoint (the profile's `engineering_standards` scope in org mode). That policy outranks the
  skills' general guidance, and the answer cites it.

## Licence tier

**Licence** (Premium edition): for users with a Microsoft 365 Copilot licence. See
[docs/editions.md](../../../../docs/editions.md).

## Skills

| Skill | Job |
|---|---|
| `graph-permission-lookup` | Least privileged permission per call and scheme, admin consent, narrower options |
| `graph-permission-review` | Names and ids, missing and excessive, high risk, who can grant consent, limits |
| `graph-permission-render` | The manifest block, `azuread` Terraform or the module call, with published ids |

The data comes from Microsoft's Graph permission data (MIT) and the Graph and Microsoft Entra
documentation (CC BY 4.0), pinned to commits. Each skill's `extract/` folder rebuilds it.

## Install

- **App package:** `uv run just package` builds `dist/default/m365/premium/graph-permissions-advisor-<version>.zip` with the skills inside, for an
  admin to upload in the Microsoft 365 admin centre or for you to sideload.
- **Agent Builder:** paste the values from `rendered/m365/premium/graph-permissions-advisor/BUILD-GUIDE.md` on the Configure
  tab, then add each skill as a zip with `SKILL.md` at the root and no `tests/` or `extract/`:

  ```sh
  cd m365/skills/<skill> && zip -r ../<skill>.zip SKILL.md scripts references
  ```

## Limits

- It advises; it never grants permissions, consents or calls Graph. A person with the right role
  does that.
- It knows Microsoft Graph only: SharePoint REST, Exchange Web Services and other APIs are not
  assessed.
- It cannot see what your tenant has already granted, its consent settings or its permission
  classifications.
- A call Microsoft's data does not list is reported as not found, never as needing nothing.
