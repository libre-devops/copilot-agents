# How the check works

## The data

`operations.csv` holds every operation on the Azure resource provider operations pages, one row per
string and plane. Strings in an `Action` table are control plane (`Actions`, `NotActions`); strings
in a `DataAction` table are data plane (`DataActions`, `NotDataActions`). Permission strings are
case-insensitive, so the check matches without case and tells you the published spelling.

## The checks

| Finding | Level | Rule |
|---|---|---|
| Not in the operations list | FAIL | With up to three close matches from the same provider |
| Wrong plane | FAIL | A data operation in `Actions`, or a control operation in `DataActions` |
| Two wildcards | FAIL | You can have only one wildcard in an action string |
| Unknown provider | FAIL | The first segment is not a provider in the list |
| Wildcard | CHECK | It grants every matching operation today and any added later. Microsoft recommends explicit `Actions` and `DataActions` |
| Escalation | CHECK | See below |
| Root scope or wildcard scope | FAIL | `/` and `*` are not allowed in `AssignableScopes` |
| More than one management group | FAIL | One is allowed |
| `DataActions` with a management group | CHECK | Allowed to define, but it cannot be assigned at the management group itself; assign it at the subscriptions beneath |
| A single resource in `AssignableScopes` | CHECK | Possible but not recommended: each tenant has 5,000 custom roles |
| Name or description | FAIL or CHECK | Name at most 512 characters (256 recommended); description at most 2,048 (512 recommended) |

A wildcard matches across slashes: `Microsoft.Compute/*` grants every Compute operation, and
`*/read` every read. The effective set is `Actions` minus `NotActions`, and `DataActions` minus
`NotDataActions`. `NotActions` is not a deny rule.

## Escalation paths

| Rule | Why it matters |
|---|---|
| Privileged administrator | `*`, `*/write`, `*/delete`, and writes or deletes of role assignments, role definitions and deny assignments make a role privileged |
| Changes access or guard rails | Anything that writes under `Microsoft.Authorization`: assignments, definitions, locks, policy |
| Elevate access | Grants User Access Administrator at root scope |
| Assigns a managed identity | The identity can then be attached elsewhere and used with everything it holds |
| Runs code on a resource | Run Command, VM and scale set extensions, AKS run command, Arc machine extensions and deployment scripts run as the resource's identities, and Run Command runs as System or root |
| Returns a key, secret or credential | Control plane keys reach the data without `DataActions`: with storage account keys a principal reads blobs. Matched by name, so read each description |

The rules and sources are in `escalation.json`.

## What it cannot see

- Existing roles, assignments, deny assignments and Azure Policy in the tenant.
- Whether a provider is registered in the subscription.
- Operations Microsoft has not yet published on the operations pages.
