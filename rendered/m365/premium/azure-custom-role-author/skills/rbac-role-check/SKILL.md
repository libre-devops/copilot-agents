---
name: rbac-role-check
description: >-
  Checks an Azure custom role definition against the published resource provider operations:
  every Actions, NotActions, DataActions and NotDataActions string must exist in its plane, with
  close matches for a misspelling. Expands each wildcard to what it grants today, flags escalation
  paths (role assignment writes, elevate access, managed identity assign, keys and secrets, run
  command and deployment scripts) and checks AssignableScopes and the custom role limits. Also
  finds operation strings by words. Use when writing, reviewing or narrowing a custom role.
  Skill version 1.0.
license: MIT; data CC BY 4.0, see references/sources.md
compatibility: Python 3.10 or later, standard library only. The sandbox Python version is not published.
---

# RBAC role check

Checks one role definition against the Azure resource provider operations list and the custom role
rules, read into `references/` on the date each file records. It works on the definition as text:
it cannot see the tenant's existing roles, assignments or deny assignments.

## Files

| File | What it is |
|---|---|
| `scripts/check_role.py` | The check. Prints a table, then `FAIL`, `CHECK` and `INFO` lines, then `Passes:` |
| `scripts/find_operations.py` | Finds operation strings by words, provider and plane |
| `scripts/rbac_ops.py` | Reads the operations list and matches wildcards; used by both scripts |
| `references/operations.csv` | Every published operation: string, plane (control or data), description, category |
| `references/operations-source.json` | The commit, pages and sha256 the list was built from |
| `references/privileged.json` | The actions that make a role a privileged administrator role |
| `references/escalation.json` | The escalation rules, each with its reason and source |
| `references/limits.json` | The custom role limits, each with its sentence |
| `references/how-it-works.md` | Every check, its source, and what the check cannot see |
| `references/sources.md` | Where each file came from, its licence and what was changed |
| `references/good-role.json` | A narrow role that passes |
| `references/bad-role.json`, `references/data-role-at-management-group.json` | Roles with the mistakes the check catches |

## Steps

1. **Ask what the role is for**: the tasks, the resource types and the scope. A role is written
   from tasks, not from a list of providers.
2. **Find the operations.** `python scripts/find_operations.py restart --provider Microsoft.Web`.
   Data operations (reading blobs, secrets, messages) go in `DataActions`, found with
   `--plane data`.
3. **Write the definition** in the `az role definition create` shape (`Name`, `IsCustom`,
   `Description`, `Actions`, `NotActions`, `DataActions`, `NotDataActions`, `AssignableScopes`).
   Prefer explicit strings to wildcards.
4. **Run the check.** `python scripts/check_role.py role.json`. Add `--expand` to list everything a
   wildcard grants.
5. **Fix every FAIL.** Then answer each `CHECK`: replace a wildcard with the operations the tasks
   need, and keep an escalation path only with a stated reason.
6. **Compare** with the built-in roles using `rbac-builtin-compare`, then **render** with
   `rbac-role-render`.
7. **Report.** Give the definition, the escalation paths left in it and why, and the script's
   last line.

## Reading the output

- `FAIL`: Azure would reject the role, or a string grants nothing: a misspelt operation, a data
  operation in `Actions`, two wildcards, the root scope, two management groups, a limit.
- `CHECK`: valid, but grants more than it seems: a wildcard, an escalation path, a placeholder
  scope, a single resource scope, `DataActions` with a management group.
- `INFO`: the shape read, the effective count and the data version.
- `Passes:` the checks that found nothing.

## If the script cannot run

Answer from the files in `references/` instead, and mark the result "not checked by script".

## Do not

- Do not write an operation string from memory. Find it, or say it was not found.
- Do not treat `NotActions` as a deny. Another assignment can grant the same operation.
- Do not say a role was created, assigned or tested. Nothing here talks to Azure.
