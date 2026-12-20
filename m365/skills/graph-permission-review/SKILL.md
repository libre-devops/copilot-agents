---
name: graph-permission-review
description: >-
  Reviews the Microsoft Graph permissions an app requests, from an app manifest, an application
  object's requiredResourceAccess or a plain list. Checks every name and id against Microsoft's
  published data, lists what is missing and what is excessive for the calls the app makes, flags
  high-risk permissions with the reason, and names the Microsoft Entra roles that can grant admin
  consent. Use when someone asks whether an app's permissions are right, too broad or safe to
  consent to. Skill version 1.0.
license: MIT; data MIT and CC BY 4.0, see references/sources.md
compatibility: Python 3.10 or later, standard library only. The sandbox Python version is not published.
---

# Graph permission review

Reviews a requested set of Graph permissions against Microsoft's published permission data and the
Microsoft Entra consent rules, read into `references/` on the date each file records. With the
`graph-permission-lookup` result for the app's calls it also says what is missing and what is more
than the calls need.

## Files

| File | What it is |
|---|---|
| `scripts/review.py` | The review. Prints a table, then `FAIL`, `CHECK` and `INFO` lines, then `Passes:` |
| `references/permissions.json` | Every Graph permission: type, privilege level, admin consent and description per scheme, and its ids |
| `references/risk.json` | The permissions Microsoft blocks for agents as high risk, the ones it says to use with caution, and the tenant-wide and access control phrases |
| `references/consent.json` | Which Microsoft Entra roles can grant admin consent, each with its sentence |
| `references/limits.json` | How many Graph permissions an app may request, per sign-in audience |
| `references/how-it-works.md` | Every check, its source, and what the review cannot see |
| `references/sources.md` | Where each file came from, its licence and what was changed |
| `references/LICENSE-graph-data.txt` | The MIT licence of Microsoft's permission data |
| `references/good-request.txt`, `references/good-calls.json` | A request that covers its calls with nothing excessive |
| `references/bad-request.txt`, `references/bad-manifest.json` | Requests with the mistakes the review catches |

## Steps

1. **Get the request.** An app manifest or application object (`requiredResourceAccess`), or a
   list with one permission per line: `Mail.Send Application`, `User.Read Delegated`.
2. **Get the calls.** Run `graph-permission-lookup` on the calls the app makes with
   `--json calls.json`. Without it the review cannot say what is missing or excessive.
3. **Run the review.** `python scripts/review.py request.txt --calls calls.json`. Add
   `--call-scheme application` or `delegated` when every call runs under one, and `--audience`
   when the app is not single tenant (`AzureADMyOrg`).
4. **Fix every FAIL.** A wrong name or id, a scheme the permission does not have, a call nothing
   covers, or too many permissions.
5. **Explain each CHECK.** Excessive and high-risk permissions need a reason to stay or a narrower
   replacement from `graph-permission-lookup`.
6. **Report.** Give the table, who can grant consent, and the script's last line. Then render the
   corrected set with `graph-permission-render`.

## Reading the output

- `FAIL`: the request is wrong: Microsoft Entra would reject it, or a call would fail.
- `CHECK`: the request works but grants more than the calls need, or a permission is high risk.
  A person decides.
- `INFO`: who can grant consent, what was not assessed, and the data version.
- `Passes:` the checks that found nothing.

## If the script cannot run

Answer from the files in `references/` instead, and mark the result "not checked by script".

## Do not

- Do not call a set safe because nothing was flagged. The review knows the published data, not
  what the app does with it.
- Do not drop a high-risk flag because the app needs the permission. Say why it is needed and what
  would narrow it.
- Do not say consent was granted. Nothing here talks to a tenant.
