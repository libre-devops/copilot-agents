# What the name check reads, and how it decides

## Sources

| File | Source | Licence |
|---|---|---|
| `microsoft-name-rules.json` | [Naming rules and restrictions for Azure resources](https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/resource-name-rules), read from the public MicrosoftDocs/azure-docs repository | CC BY 4.0: the valid characters text is quoted as written, with the rules this skill translated from it |
| `reserved-words.json` | [Resolve errors for reserved resource names](https://learn.microsoft.com/en-us/azure/azure-resource-manager/troubleshooting/error-reserved-resource-name), same repository | CC BY 4.0 |
| `house-convention.json` | the house naming convention, published as JSON (`source` in the file) | MIT |

Each file records its read date and the sha256 of what was read. `extract/build_names.py` rebuilds
all three.

## Types

`--type` takes an azurerm type (`azurerm_storage_account`), an ARM type
(`Microsoft.Storage/storageAccounts`, child types as `Microsoft.Storage/storageAccounts/blobServices/containers`)
or the convention's asset name (`Storage Account`), in any case. An azurerm type reaches
Microsoft's row through the convention's ARM type. A type in neither file is a `FAIL` with the
nearest known name.

With `--terraform`, each `resource` block's `name` (or the attribute the convention names for that
type) is checked. A literal is checked in full. A template such as `"kv-${var.infix}-..."` is
checked for its literal prefix only, and is otherwise a `CHECK`.

## Microsoft's rules

| Rule | Level |
|---|---|
| Length outside the row's range | `FAIL` (a `CHECK` when only one operating system's limit fails and `--os` is not given) |
| A character outside the allowed set, or a forbidden character | `FAIL` |
| Start, end, consecutive hyphens, fixed values, names that cannot be used | `FAIL` |
| A sentence the extract could not translate | `CHECK`, with the sentence |
| Global scope | `INFO`: the name must be free across Azure |
| `#` anywhere | `FAIL` (the page's general note) |
| `MICROSOFT` or `WINDOWS` anywhere, `LOGIN` at the start, the whole name a reserved word | `FAIL` for a global name, `CHECK` otherwise (the rule applies to resources with an accessible endpoint) |
| A reserved word as one hyphen-separated part of the name | `CHECK` |

Character sets in the file are strings in which `a-z`, `A-Z` and `0-9` are ranges and every other
character stands for itself. Resource group names also allow Unicode letters and digits (the
categories the page lists).

**Virtual machines and scale sets:** the page states that its limits are for the host name and
that the resource name can have up to 64 characters. The resource name over 64 is a `FAIL`; the
table limits (15 for Windows) are a `CHECK` that the computer name must be set separately.

## The convention

Each entry has a regular expression built from its construct: the prefix, a 2 to 4 letter infix,
a 2 or 3 letter region code, an environment stage (`poc`, `mvp`, `dev`, `tst`, `stg`, `uat`,
`ppd`, `prd`), an optional qualifier and a 3 digit ordinal. A name that does not match is a `FAIL`
with the construct, the convention's example and a hint (prefix, case, stage). `--infix` and
`--outfix` require those exact codes. Types the convention does not cover are `INFO`.

## What it cannot see

- Whether a globally unique name is free.
- The value of a name built from expressions.
- Rules on the page written as prose this skill does not translate (listed as `CHECK`).
- Region codes: the convention fixes only their shape (2 or 3 letters), so pass `--outfix` to pin one.
