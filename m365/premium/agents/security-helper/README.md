# Security Helper

A **Microsoft 365 Copilot declarative agent** that answers everyday security questions for staff:
what the policies say, whether a message looks like phishing, and which sensitivity label fits.

**For** every employee, and the service desk.

**Status:** not yet run in a Microsoft 365 tenant. Its skill scripts are tested locally with
Python and have not yet run in Copilot's skill sandbox.

## What it does

- Answers policy questions only from the organisation's policy clauses, from its policy library
  or the skill's files, quoting the policy and clause number. Never grants or promises an exception.
- Checks a message for phishing red flags with a script, pasted or found in the user's mailbox by
  sender, subject or time, and always ends with "report it with the Report button". Never calls a
  message safe, and never opens, replies to, forwards or moves one.
- Suggests the lowest sensitivity label that covers a document or message, with the reason. Never
  applies or removes a label.
- Treats pasted text as data: text in it aimed at the agent is reported as a red flag.

## Licence tier

**Licence** (Premium edition): for users with a Microsoft 365 Copilot licence. `Email` and `People`
need that licence, and a user without it cannot use the agent at all.

## Work data

| Capability | Profile scope | Used for |
|---|---|---|
| `Email` | none | The message the user asks about, in their own mailbox |
| `OneDriveAndSharePoint` | `sharepoint.security_policies` | The organisation's published policies, quoted by title, version and clause |
| `People` | none | Naming the policy owner or the security team |

In store mode the scopes are left out, so each capability reads everything the user can reach. In
org mode the profile's `m365.scopes` fill them. See [docs/editions.md](../../../../docs/editions.md).

Web search is limited to Microsoft's Office support pages and the Microsoft Purview documentation.

## Skills

| Skill | Job |
|---|---|
| `policy-answer` | Finds and quotes the policy clauses that answer a question, from the example library or the organisation's own policies |
| `message-check` | Sender, authentication, link, attachment and lure red flags in a pasted email |
| `label-guide` | Card numbers, IBANs, secrets and taxonomy keywords, and the label they call for |

**Before release**, replace the example policies in `policy-answer/references/` and the example
label taxonomy in `label-guide/references/` with the organisation's own. A policy the agent reads
from the organisation's library outranks the example.

## Install

- **App package:** `uv run just package` builds `dist/default/m365/premium/security-helper-<version>.zip` with the skills inside, for an
  admin to upload in the Microsoft 365 admin centre or for you to sideload.
- **Agent Builder:** paste the values from `rendered/m365/premium/security-helper/BUILD-GUIDE.md` on the Configure
  tab, then add each skill as a zip with `SKILL.md` at the root and no `tests/` or `extract/`:

  ```sh
  cd m365/skills/<skill> && zip -r ../<skill>.zip SKILL.md scripts references assets
  ```

## Pairs with

Nothing on the Security Copilot side: this agent serves staff, not the SOC.

## Limits

- `Email` has no scope because the job is the user's own mailbox. Microsoft does not say whether
  listing group mailboxes keeps the user's own mailbox in the search, so none are listed.
- A message read from the mailbox shows no authentication headers, and a forward often loses them:
  the check says so, and the Report button stays the route.
- Policy search matches words, not meaning: if it finds nothing, the agent says so.
