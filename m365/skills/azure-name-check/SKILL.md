---
name: azure-name-check
description: >-
  Checks Azure resource names against Microsoft's published naming rules (length, allowed
  characters, start and end rules, scope, reserved words) and against the house naming convention
  (CAF prefix, product infix, region code, environment stage, ordinal). Takes an azurerm type, an
  ARM type or an asset name, a list of names, or the names in Terraform files. Use when naming a
  resource, writing or reviewing Terraform, Bicep or ARM, building a naming module, answering
  "what should this be called", or when a deployment fails on an invalid or reserved name.
  Skill version 1.0.
license: MIT; data CC BY 4.0 and MIT, see references/sources.md
compatibility: Python 3.10 or later, standard library only. The sandbox Python version is not published.
---

# Azure name check

Checks each name against Microsoft's naming rules page and the house naming convention, both read
into `references/` on the date each file records. It cannot tell whether a globally unique name is
free, and it checks a name built from expressions only once you give it the resolved value.

## Files

| File | What it is |
|---|---|
| `scripts/check_names.py` | The check. Prints `FAIL`, `CHECK` and `INFO` lines, then `Passes:` with the checks that found nothing |
| `scripts/hcl_lite.py` | Reads HCL with the standard library, for `--terraform` |
| `references/microsoft-name-rules.json` | Every row of Microsoft's naming rules: scope, length, the valid characters as written, and the rules translated from them |
| `references/reserved-words.json` | The reserved words Microsoft lists, by how they are refused |
| `references/house-convention.json` | The house convention: prefix, construct, pattern, example and azurerm types per resource |
| `references/sources.md` | Where each data file comes from, its licence, read date and sha256 |
| `references/how-it-works.md` | How types are matched, every rule, and what the check cannot see |
| `references/good-names.txt`, `references/bad-names.txt` | Names that pass, and names with the mistakes the check catches |
| `references/names-terraform.txt` | Terraform with literal and built names |

## Steps

1. **Find the type and the parts.** The azurerm or ARM type, the product code (infix), the
   region code, the environment stage and the ordinal. Ask for any part the request does not give.
2. **Build the name** from the construct in `references/house-convention.json`, not from memory.
3. **Run the check.** `python scripts/check_names.py --type <type> <name> --infix <code>
   --outfix <region code>`, or `--file` with `TYPE NAME` lines, or `--terraform <files>`. For a
   virtual machine add `--os windows` or `--os linux`.
4. **Fix every FAIL.** Read each `CHECK`: some Microsoft sentences are not checked by script and
   must be confirmed by hand.
5. **Report.** Give each name with its construct, the reference dates from the `INFO` line and
   the last line. Say that a global name still has to be confirmed free in Azure.

## Reading the output

- `FAIL`: Azure would refuse the name, or it breaks the convention.
- `CHECK`: a rule the script cannot apply (a sentence it does not translate, a name built from
  expressions, a limit that depends on the operating system), or a reserved word in a resource
  that may have no public endpoint.
- `INFO`: the reference dates, global scope, and Microsoft's notes.
- `Passes:` the checks that found nothing.

## If the script cannot run

Answer from `references/microsoft-name-rules.json` and `references/house-convention.json`
instead, and mark the result "not checked by script".

## Do not

- Do not say a name is available or unique. Only Azure can confirm that.
- Do not invent an abbreviation or a rule for a type the references lack: mark it `UNVERIFIED`.
- Do not shorten a name by dropping a part of the construct without saying which part and why.
- Do not treat a `CHECK` as a pass.
