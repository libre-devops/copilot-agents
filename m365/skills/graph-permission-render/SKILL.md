---
name: graph-permission-render
description: >-
  Writes a reviewed set of Microsoft Graph permissions as code with the published ids: the
  requiredResourceAccess block of an app manifest, Terraform for the azuread provider
  (azuread_application with required_resource_access), or a call to a service principal module
  that takes Graph permissions by name. Checks every name and scheme first. Use when the
  permissions are agreed and someone needs the manifest block or the Terraform. Skill version 1.0.
license: MIT; data MIT and CC BY 4.0, see references/sources.md
compatibility: Python 3.10 or later, standard library only. The sandbox Python version is not published.
---

# Graph permission render

Turns agreed permissions into code. Ids come from the Graph permissions reference, read into
`references/` on the date it records, so nothing is typed by hand. Run `graph-permission-review`
first: this skill checks names and schemes, not whether the set is right.

## Files

| File | What it is |
|---|---|
| `scripts/render.py` | The renderer. Prints the code, then `FAIL`, `CHECK` and `INFO` lines, then `Passes:` |
| `references/ids.json` | The application (`Role`) and delegated (`Scope`) id of every Graph permission, and the Microsoft Graph app id |
| `references/sources.md` | Where the ids came from, their licence and what was changed |
| `references/LICENSE-graph-data.txt` | The MIT licence of Microsoft's provisioning data the ids were checked against |
| `references/good-permissions.txt` | A set that renders |
| `references/bad-permissions.txt` | A set with the mistakes the renderer catches |

## Steps

1. **Take the agreed set** from the review, one permission per line as `Name:Application` or
   `Name:Delegated`, in a file or as arguments.
2. **Pick the format** the user asked for:
   - `manifest`: the `requiredResourceAccess` block for the app registration's manifest.
   - `azuread`: `terraform.tf`, `variables.tf` and `main.tf` for `azuread_application`. The ids
     resolve in the tenant through the Microsoft Graph service principal.
   - `module`: a call to the organisation's service principal module. The module source and
     version come from your instructions; pass them as `--module-source` and `--module-version`.
   - `table`: names, schemes and ids for a change request.
3. **Run it.** `python scripts/render.py --file perms.txt --format module --module-source <source> --module-version <version>`.
   The module call leaves admin consent off; add `--grant-consent` only when asked, and give the
   `CHECK` it prints.
4. **Fix every FAIL** and render again.
5. **Report.** Give the code and the script's last line, and say who must grant admin consent
   (from the review).

## Reading the output

- `FAIL`: a name not in the reference, a scheme the permission does not have, or a missing module
  source. Nothing is rendered until every FAIL is fixed.
- `CHECK`: the ids disagree between Microsoft's sources, or consent is granted by Terraform.
- `INFO`: what the principal running Terraform needs.
- `Passes:` the checks that found nothing.

## If the script cannot run

Answer from the files in `references/` instead, and mark the result "not checked by script".

## Do not

- Do not type an id from memory. Every id comes from `references/ids.json` or from the tenant.
- Do not turn on admin consent in code unless the user asks, and then name the permissions the
  deploying principal needs for it.
- Do not say the code was applied or consented. Nothing here talks to a tenant.
