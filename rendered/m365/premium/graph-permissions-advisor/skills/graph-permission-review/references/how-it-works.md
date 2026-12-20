# How the review works

## Reading the request

- A manifest or application object: each `requiredResourceAccess` entry for Microsoft Graph
  (`00000003-0000-0000-c000-000000000000`). `Role` is an application permission, `Scope` a
  delegated one. Ids are matched to names in `permissions.json`. Other resources are listed as
  not assessed.
- A list: one permission per line, `Name Application`, `Name Delegated`, `Name:Application` or
  just `Name` with `--scheme`.

## The checks

| Finding | Level | Rule | Source |
|---|---|---|---|
| Name not published | FAIL | Not in Microsoft's permission data; close names suggested | Graph permission data |
| Scheme not published | FAIL | For example `User.Read` has no application form | Graph permission data |
| Id wrong or wrong type | FAIL | The id is not that permission, or `Role` and `Scope` are swapped | Graph permissions reference |
| Missing | FAIL | A call has no requested permission that allows it | The lookup result |
| Excessive | CHECK | No call needs it, or every call it covers has a lower permission | The lookup result |
| High risk | CHECK | Blocked for agents as high risk; on the use with caution list; privilege level 4 or 5; an application permission whose description reaches every mailbox, every site collection, or acts as any user; or a write permission, application or delegated, whose description says it changes access (role-based access control, role assignments, assignment or eligibility schedules, elevation, permission grants, the authorization policy) | Agent ID platform overview, Graph permissions overview, grant admin consent page (role management is its first example of a highly privileged operation), Graph permission data |
| Ids disagree | CHECK | Microsoft's two published sources give different ids for the permission | Graph permissions reference and provisioning data |
| Too many | FAIL | Over the limit for the sign-in audience | Graph permissions overview, limits |

## Who can grant consent

- **Privileged Role Administrator** can grant consent for any permission on any API, including
  Microsoft Graph application permissions.
- **Cloud Application Administrator**, **Application Administrator** and **AI Administrator** can
  grant consent for any API except Microsoft Graph application permissions.
- A custom directory role with the permission to grant permissions to applications, within what
  that role allows.

A delegated permission that does not need admin consent can be consented by the user, unless the
tenant's consent settings say otherwise.

## What it cannot see

- What the tenant has already granted, its consent settings or its permission classifications.
- Whether the app's code really makes only the listed calls.
- Permissions on APIs other than Microsoft Graph.
