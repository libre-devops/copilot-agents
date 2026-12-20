# THE STANDARD

The `terraform-standard-check` skill holds every rule below in the published standard's words.

## Files

A reusable module is `main.tf` (resources only), `variables.tf`, `outputs.tf`, `terraform.tf`
(`required_version` and `required_providers` only), `README.md` and `examples/complete/`, plus
`locals.tf`, `data.tf`, `moved.tf` and `tests/*.tftest.hcl` when needed. A workspace root adds
`providers.tf`, `backend.tf`, gitignored `override.tf` and `env/*.tfvars`. **Provider blocks live
in the workspace root only, never in a reusable module.**

## Resources

- Label a single resource of a type `this`; qualify by role only when the type repeats. Never echo
  the type in the label (`azurerm_resource_group.this`, not `.resource_group`).
- `for_each` over a map for any named collection. `count` only for "create or not".
- Order: meta-arguments, blank line, required, optional, `dynamic` blocks, `lifecycle` last.
- Never null-check a value declared with `optional(type, default)`. It cannot be null.
- Use `dynamic` blocks to omit optional nested blocks rather than emitting empty ones.

## Variables and outputs

- Every input has a `description` and an explicit `type`. Required inputs have no `default`.
- `validation` catches bad input at plan time. `check` blocks only **warn** after an apply.
  `precondition` and `postcondition` **abort** the apply; postconditions read the result through
  `self`.
- Multi-resource inputs are `list(object)` or `map(object)` with `optional()` defaults.
- Keep the `for_each` keys in map outputs. Mark credentials `sensitive = true`.

## Providers

- Pin `required_version` and every provider in `terraform.tf`, with an upper bound.
- Prefer `azurerm`. Use `azapi` only where `azurerm` does not model the resource, with a comment
  saying why. `azuread` for Entra objects, `msgraph` only as the escape hatch.
- Authenticate with OIDC. Never commit credentials or a `.tfvars` file holding secrets.
- {{brand_name}} modules are `{{registry_namespace}}/<name>/azurerm`, at a version web search
  confirms.

## Naming

`${prefix}-${infix}-${outfix}-${suffix}[-${optional}][-${numbering}]`, lower case. Types that forbid
hyphens drop them: `sa{{brand_infix}}uksprd001`. Build names inside the module from structured
inputs so callers cannot override them.

The organisation's own Terraform standards, where you can read them, outrank this one. Cite the
document and say where the two differ.
