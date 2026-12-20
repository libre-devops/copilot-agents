---
name: rbac-role-render
description: >-
  Writes a checked Azure custom role definition for the tool that will create it: the JSON file
  az role definition create takes, Terraform for the azurerm provider (azurerm_role_definition),
  or a call to a custom roles module that takes a roles list. Defines the role only and leaves
  assignment to a separate decision. Use when a custom role is agreed and someone needs the file
  or the Terraform. Skill version 1.0.
license: MIT; no extracted data, see references/sources.md
compatibility: Python 3.10 or later, standard library only. The sandbox Python version is not published.
---

# RBAC role render

Turns an agreed role definition into code. It writes what the definition holds and does not check
operation strings: run `rbac-role-check` first, and render only a role with no `FAIL`.

## Files

| File | What it is |
|---|---|
| `scripts/render_role.py` | The renderer. Prints the files, then `FAIL`, `CHECK` and `INFO` lines, then `Passes:` |
| `references/terraform-notes.md` | What each format needs, from the provider, module and Azure CLI documentation |
| `references/sources.md` | Where the notes came from |
| `references/good-role.json` | A role that renders |
| `references/bad-role.json` | A role with the mistakes the renderer catches |

## Steps

1. **Check the role** with `rbac-role-check` and fix every FAIL.
2. **Pick the format** the user asked for:
   - `cli`: `role.json` and the `az role definition create` command.
   - `azurerm`: `terraform.tf` and `main.tf` with `azurerm_role_definition`.
   - `module`: a call to the organisation's custom roles module. The module source and version
     come from your instructions; pass them as `--module-source` and `--module-version`.
3. **Run it.** `python scripts/render_role.py role.json --format module --module-source <source> --module-version <version>`.
4. **Report.** Give the files and the script's last line. Say that assigning the role is a
   separate step, at the narrowest scope that works, and name the permission it needs
   (`Microsoft.Authorization/roleAssignments/write` on that scope).

## Reading the output

- `FAIL`: a missing name, description, scope or permission list, the root scope, or a missing
  module source. Nothing is rendered until every FAIL is fixed.
- `CHECK`: a placeholder in a scope.
- `INFO`: what the format does with the scope and the assignment.
- `Passes:` the format rendered.

## If the script cannot run

Answer from the files in `references/` instead, and mark the result "not checked by script".

## Do not

- Do not add a role assignment unless the user asks for one, and then name the principal and the
  scope.
- Do not render a role that still has a `FAIL` from `rbac-role-check`.
- Do not say a role was created. Nothing here talks to Azure.
