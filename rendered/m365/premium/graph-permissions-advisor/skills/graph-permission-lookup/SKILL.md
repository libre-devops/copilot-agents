---
name: graph-permission-lookup
description: >-
  Finds the least privileged Microsoft Graph permission for each API call, for delegated (work or
  school, and personal account) and application access, with whether it needs admin consent, the
  higher privileged permissions that also work, and narrower options: Sites.Selected and the
  other Selected scopes, resource-specific consent, Exchange RBAC for Applications and
  administrative units. Reads calls, code or Graph URLs. Use when someone asks which permission a
  Graph call, script or app needs. Skill version 1.0.
license: MIT; data MIT and CC BY 4.0, see references/sources.md
compatibility: Python 3.10 or later, standard library only. The sandbox Python version is not published.
---

# Graph permission lookup

Looks up each call in Microsoft's own Graph permission data, the file Graph Explorer and the
permissions reference are built from, read into `references/` on the date it records. It answers
from that file only: it never guesses a permission for a path the file does not list.

## Files

| File | What it is |
|---|---|
| `scripts/lookup.py` | The lookup. Prints a table, then `FAIL`, `CHECK` and `INFO` lines, then `Passes:` |
| `references/graph-paths.json` | Every published path and method, the permissions that allow it, the least privileged per scheme, privilege level and admin consent |
| `references/narrower.json` | Exchange RBAC for Applications roles, the Selected scopes, the naming constraints and the administrative unit resources |
| `references/how-it-works.md` | How a call is matched, how ties are broken, and what each narrower option means |
| `references/sources.md` | Where each file came from, its licence and what was changed |
| `references/LICENSE-graph-data.txt` | The MIT licence of Microsoft's permission data |
| `references/good-calls.txt`, `references/bad-calls.txt` | Calls that resolve, and calls with the mistakes the lookup catches |

## Steps

1. **Collect the calls.** Write each as `METHOD /path`, for example `GET /users/{id}/manager`.
   Code or a script can go to `--file`: the lookup finds `METHOD /path` pairs and Graph URLs in it.
   Ask which identity calls Graph (a signed-in user, the app itself, or both) if it is not clear.
2. **Find a path you are unsure of.** `python scripts/lookup.py --find-path users manager` lists
   the published paths with those words.
3. **Run the lookup.** `python scripts/lookup.py "GET /users/{id}/manager" "POST /users/{id}/sendMail" --json calls.json`.
   Keep `calls.json` for the review skill.
4. **Pick per scheme.** Take the least privileged permission for the scheme the app uses. Read
   every `CHECK`: a tie, a permission that also needs another, or a query the path depends on.
5. **Offer the narrower option** each `INFO` names, and explain what it limits and what it costs
   to set up (see `references/how-it-works.md`).
6. **Report.** Give the table, the narrower options and the script's last line. Then run
   `graph-permission-review` on what the app asks for.

## Reading the output

- `FAIL`: the path or method is not in the published data. It is not proof that no permission is
  needed: check the spelling with `--find-path` or read the API's own page.
- `CHECK`: the data allows more than one answer, or the answer depends on something the lookup
  cannot see. A person decides.
- `INFO`: narrower options, same level alternatives that write, and the data version.
- `Passes:` the checks that found nothing.

## If the script cannot run

Answer from the files in `references/` instead, and mark the result "not checked by script".

## Do not

- Do not name a permission for a path the data does not list. Say the path was not found.
- Do not pick a higher privileged permission because it is familiar. The least privileged one is
  the answer unless the user says why it cannot be.
- Do not say a permission was granted, consented or tested. Nothing here talks to a tenant.
