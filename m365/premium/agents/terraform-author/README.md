# LDO Terraform Author

Writes and reviews Terraform to the
[Libre DevOps Terraform Standard](https://libredevops.org/docs/documents/terraform-standards/) and
the [Azure Naming Convention](https://libredevops.org/docs/documents/azure-naming-convention/).

> **Not yet run live.** Nothing here has been run in a Microsoft 365 tenant, and the skill
> scripts have not run in Copilot's sandbox. They pass their tests locally (`just test`); treat
> the agent as untested until you have tried it in your own tenant.

## What it enforces

- The file split as the contract: `main.tf` holds resources only, `variables.tf` holds inputs only.
- `this` as the resource label, qualified by role only when a type repeats.
- `for_each` over a map for named collections, `count` only for "create or not".
- Argument order: meta-arguments, blank line, required, optional, `dynamic`, `lifecycle` last.
- Typed variables with `description`, `validation` for hard constraints, `check` for soft ones.
- Pinned `required_version` and provider versions, `azurerm` preferred and `azapi` justified.
- Names built inside the module from structured inputs, so callers cannot override them ad hoc.

## Licence tier

**Licence** (Premium edition): for users with a Microsoft 365 Copilot licence. Its capabilities are
also metered for unlicensed users with pay-as-you-go billing, though Microsoft's pages disagree for
SharePoint; this edition is built for licensed users.

## Work data

| Capability | Profile scope | Used for |
|---|---|---|
| `OneDriveAndSharePoint` | `sharepoint.engineering_standards` | The organisation's own Terraform and naming standards |
| `GraphConnectors` | `connectors.code_repositories` | Existing modules and workspaces, found and checked |

In store mode the scopes are left out, so each capability reads everything the user can reach. In
org mode the profile's `m365.scopes` fill them. The organisation's own standards outrank the house
ones, and the answer cites them. See [docs/editions.md](../../../../docs/editions.md).

## Skills

| Skill | Job |
|---|---|
| `terraform-standard-check` | File split, provider blocks, `this` labels, `for_each` over `count`, argument order, variables, outputs, secrets |
| `azure-name-check` | Names against Microsoft's length, character and scope rules, reserved words, and the house pattern |

The data comes from the Libre DevOps Terraform Standard and naming convention (MIT) and Microsoft's
resource name rules (CC BY 4.0). Each skill's `extract/` folder rebuilds it.

## Knowledge

Four uploaded files (the Terraform standard, the naming convention, and the AzApi provider and
resource pages), plus `WebSearch` scoped to the Libre DevOps standards, the HashiCorp language
reference, the Libre DevOps registry namespace, and Microsoft Learn's Azure documentation.

## What it will not do

It does not run `terraform`. Its skills check the text it writes; it then tells you which gates
to run (`fmt`, `validate`, `tflint`, `terraform test`, `trivy`), and states plainly that it has not
run them. If it cannot confirm an argument from a cited source it marks it `UNVERIFIED` rather than
guessing.

## Install

Two routes, both described in the [repository README](../../../../README.md#install): paste
`rendered/m365/premium/terraform-author/BUILD-GUIDE.md` into Agent Builder, or have an admin upload
`dist/default/m365/premium/terraform-author-1.0.0.zip`, built with `just package`.
