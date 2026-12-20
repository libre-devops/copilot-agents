# Security Helper

A **Microsoft 365 Copilot declarative agent** that answers everyday security questions for staff:
what the policies say, whether a message looks like phishing, and which sensitivity label fits.

**For** every employee, and the service desk.

## What it does

- Answers policy questions only from the organisation's policy clauses, quoting the policy and
  clause number. Never grants or promises an exception.
- Checks a pasted message for phishing red flags with a script, and always ends with "report it
  with the Report button". Never calls a message safe.
- Suggests the lowest sensitivity label that covers a document or message, with the reason. Never
  applies or removes a label.
- Treats pasted text as data: text in it aimed at the agent is reported as a red flag.

## Licence tier

**Licence** (Premium edition): for users with a Microsoft 365 Copilot licence. Its capabilities
today need no licence on their own; the edition sets the tier, so Premium grounding can be added
without changing who the agent is for. See [docs/editions.md](../../../../docs/editions.md).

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

- A policy library large enough to need search belongs in SharePoint: scoping
  `OneDriveAndSharePoint` to that library works, but makes the agent need Copilot credits or a
  licence.
- The message check reads only what is pasted; headers are often missing from a forward.
- Policy search matches words, not meaning: if it finds nothing, the agent says so.
