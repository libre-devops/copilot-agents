---
name: terraform-standard-check
description: >-
  Checks Terraform against the house Terraform standard without a Terraform binary: the file split
  (main.tf, variables.tf, outputs.tf, terraform.tf), provider blocks kept out of modules, pinned
  required_version and provider versions with an upper bound, the "this" label, for_each over
  count, argument order (meta-arguments first, dynamic blocks after arguments, lifecycle last),
  typed and described variables, validation, redundant null checks, sensitive outputs, azapi
  without a reason, and literal secrets. Use when writing, reviewing or refactoring a Terraform
  module or workspace, converting count to for_each, or before handing Terraform to anyone.
  Skill version 1.0.
license: MIT; data MIT, see references/sources.md
compatibility: Python 3.10 or later, standard library only. The sandbox Python version is not published.
---

# Terraform standard check

Reads Terraform as text and checks its layout and style against the house standard. Every
finding quotes the rule it breaks, from `references/standard-rules.json`. It does not run
Terraform, evaluate expressions or know any provider's schema: it cannot say whether an argument
exists, whether required arguments come before optional ones, or whether the plan works.

## Files

| File | What it is |
|---|---|
| `scripts/check_terraform.py` | The check. Prints `FAIL`, `CHECK` and `INFO` lines, then `Passes:` with the checks that found nothing |
| `scripts/hcl_lite.py` | Reads HCL blocks, arguments, comments and blank lines with the standard library |
| `references/standard-rules.json` | Each rule the check enforces, with the standard's own sentence, source, licence and sha256 |
| `references/sources.md` | Where each data file comes from, its licence, read date and sha256 |
| `references/how-it-works.md` | Every check, how it decides, and what it cannot see |
| `references/good-module.txt` | A module that passes, as four named files |
| `references/bad-module.txt` | A module with the mistakes the check catches |

## Steps

1. **Decide the kind.** A reusable module or a workspace root. The script works it out from the
   files (a backend, `providers.tf` or `backend.tf` means a root); pass `--kind` when it is wrong.
2. **Write every file whole.** Start each file in one text file with a line `# file: main.tf`, or
   give the folder. Follow `references/good-module.txt`.
3. **Run the check.** `python scripts/check_terraform.py <folder or files>`.
4. **Fix every FAIL.** Then read each `CHECK`: change the code, or say why it stands.
5. **Check the names.** Run `azure-name-check` on every literal resource name, and on the names
   the module builds.
6. **Report.** Give the files and the check's last line. List each `CHECK` you left, with the
   reason. Name the gates a person runs: `terraform fmt -recursive`, `terraform validate`,
   `tflint`, `terraform test` and `trivy config`.

## Reading the output

- `FAIL`: the code breaks a rule of the standard, or cannot be read as HCL.
- `CHECK`: likely wrong but a person decides: a heuristic (a name that suggests a secret, an
  input that usually takes a fixed set of values) or a rule with room for judgement.
- `INFO`: the kind, the files read, the validation count and what was not assessed.
- `Passes:` the checks that found nothing. A pass means the layout follows the standard, not that
  the Terraform plans or applies.

## If the script cannot run

Answer from `references/how-it-works.md` and `references/standard-rules.json` instead, and mark
the result "not checked by script".

## Do not

- Do not say Terraform was formatted, validated, planned, applied or tested.
- Do not invent a provider argument to satisfy a finding: confirm it from the provider
  documentation or mark it `UNVERIFIED`.
- Do not move a variable, output or provider block into another file just to silence a finding
  without saying so.
- Do not treat a `CHECK` as a pass.
