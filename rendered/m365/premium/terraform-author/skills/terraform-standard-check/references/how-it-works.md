# What the Terraform standard check reads, and how it decides

## Input

- A folder: every `*.tf` file in it, and `tests/*.tftest.hcl`.
- One or more `.tf` files.
- A text or Markdown file holding several files. A line `# file: main.tf` starts a file. With code
  fences, a line naming a file before the fence (`main.tf`, `**main.tf**`, `` `main.tf`: ``) names
  the fenced block, and a bare `# main.tf` comment as the first line of a block names it.

One unnamed file is read for everything except the file split.

## Source

| File | Source | Licence |
|---|---|---|
| `standard-rules.json` | the house Terraform standard, read as MDX from its public repository (`source` in the file) | MIT |

`extract/build_standard.py` rebuilds it and stops if any quoted sentence is no longer in the
standard.

## The checks

| Check | FAIL | CHECK |
|---|---|---|
| file split | a variable outside `variables.tf`, an output outside `outputs.tf`, a resource or data source in `variables.tf`, `outputs.tf`, `terraform.tf`, `providers.tf` or `backend.tf`, a `terraform` block outside `terraform.tf` (a root may keep its backend in `backend.tf`), a backend in a module | a file of the four missing, `terraform.tf` holding more than `required_version` and `required_providers`, a `locals` block of more than 10 entries in `main.tf` |
| providers | no `terraform` block or `required_version`, a provider used but not in `required_providers`, an entry with no `source` or `version`, a module version constraint with no upper bound, a provider block in a module, a stored credential in a provider block | an exact pin (`= X.Y.Z`), a root constraint or `required_version` with no upper bound |
| labels | a label equal to the type (`azurerm_service_plan.service_plan`), the only resource of a type not labelled `this`, a label that is not snake_case | a label that repeats part of the type, `this` beside other resources of the same type |
| for_each over count | `count` that makes a collection (`length(var.x)`, a number above 1) | `count = 1` or `count = 0` |
| argument order | `for_each`, `count` or `provider` (and a module's `source` and `version`) after other arguments, an argument after a `dynamic` block, `lifecycle` not last | no blank line after the meta-arguments or before `lifecycle` |
| azapi justified | | an `azapi_*` resource with no comment above it or as its first line |
| variables | no `type` or `description`, a name that is not snake_case, a secret-like name with a literal default | a `bool` without `enable_`, `create_` or `is_`, a `string` or `number` named like a fixed set (`sku`, `tier`, `environment`, `location`, `kind`, `mode`, `version`, `type`) with no `validation`, a secret-like name not `sensitive` or `ephemeral` |
| locals and null checks | | `x.attr != null` where `attr` is declared `optional(type, default)`, a local that only wraps `var.x` |
| outputs | no `description`, a value reading a credential attribute (`password`, `secret`, `connection_string`, `access_key`, `private_key`, `primary_key`, `sas`, `token`, `credential`, `kube_config`) without `sensitive = true` | an output named like a credential without `sensitive = true` |
| secrets | a literal string in an argument named like a secret, `AccountKey=`, `SharedAccessSignature=` or `sig=` in a literal | |

Secret names are a heuristic: a name alone is a `CHECK`, a literal value is a `FAIL`.

## What it cannot see

- Whether an argument or block exists in the provider, or which arguments are required: run
  `terraform validate` and `tflint` with the provider's ruleset.
- Required before optional argument order, which needs the provider schema.
- The value of an expression: a name built from variables is checked by `azure-name-check` once
  you know the parts.
- Formatting: run `terraform fmt -recursive`.
- Security misconfiguration beyond secrets in code: run `trivy config`.
