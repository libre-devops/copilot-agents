---
name: rbac-builtin-compare
description: >-
  Compares a proposed Azure custom role, or a list of operations, with every Azure built-in role:
  which built-in roles already grant all of it, how much more each grants in total, whether each
  is a privileged administrator role, and a small set of non-privileged built-in roles that cover
  it together. Use before writing a custom role, to use a built-in role when one fits, or to
  justify the custom role when none does. Skill version 1.0.
license: MIT; data CC BY 4.0, see references/sources.md
compatibility: Python 3.10 or later, standard library only. The sandbox Python version is not published.
---

# RBAC built-in compare

Compares the requested operations with the built-in role definitions Microsoft publishes, read
into `references/` on the date the file records. A built-in role is maintained by Microsoft; a
custom role is maintained by you and counts towards the tenant's custom role limit. Use a built-in
role when one fits.

## Files

| File | What it is |
|---|---|
| `scripts/compare.py` | The comparison. Prints a ranked table, then `FAIL`, `CHECK` and `INFO` lines, then `Passes:` |
| `references/builtin-roles.json` | Every built-in role: name, id, description, category, its four permission lists, what it grants today and whether it is privileged |
| `references/how-it-works.md` | How coverage and ranking work, and what the comparison cannot see |
| `references/sources.md` | Where the file came from, its licence and what was changed |
| `references/request-web-restart.json` | A request a built-in role covers |
| `references/request-compute-all.json` | A request only privileged roles cover |

## Steps

1. **Check the role first** with `rbac-role-check`, so every string is real.
2. **Run the comparison.** `python scripts/compare.py role.json`, or list operations with
   `--action` and `--data-action`.
3. **Read the top rows.** A role that covers everything, is not privileged, and grants little more
   than the request is the answer: say what it adds and let the user decide.
4. **Consider two built-in roles** when the script names a set that covers everything together.
5. **Justify the custom role** when nothing fits: name the closest built-in role and what it lacks
   or adds.
6. **Report.** Give the table, the recommendation and the script's last line.

## Reading the output

- `FAIL`: the custom role reuses a built-in role's name.
- `CHECK`: the request is exactly a built-in role: assign that instead.
- `INFO`: the best built-in role and what it adds, a covering set, or why a custom role is
  justified; and the data version.
- `Passes:` a built-in role covers the request.

## If the script cannot run

Answer from the files in `references/` instead, and mark the result "not checked by script".

## Do not

- Do not recommend a privileged administrator role (Owner, Contributor, User Access Administrator,
  Role Based Access Control Administrator and others) to avoid a custom role.
- Do not say a built-in role fits without naming what else it grants.
- Do not say a role was assigned. Nothing here talks to Azure.
