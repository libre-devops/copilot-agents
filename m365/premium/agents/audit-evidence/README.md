# Audit Evidence

A **Microsoft 365 Copilot declarative agent** that plans and checks audit evidence from Microsoft
365, Entra, Defender, Purview and Azure.

**For** GRC teams, internal auditors, and the IT owners who hold the evidence.

## What it does

- For a NIST SP 800-53 Rev 5 baseline, a NIST CSF 2.0 function or a control list, lists the
  evidence each control needs and the portal path, Graph, PowerShell, Azure CLI or KQL route that
  collects it, with the page that documents it.
- Checks a pasted evidence index (CSV) for unknown or withdrawn controls, missing owners and
  locations, stale or duplicated items, and controls with no evidence.
- Never says a control is met: that is the auditor's judgement.

## Licence tier

**Licence** (Premium edition): for users with a Microsoft 365 Copilot licence. Its capabilities
today need no licence on their own; the edition sets the tier, so Premium grounding can be added
without changing who the agent is for. See [docs/editions.md](../../../../docs/editions.md).

## Skills

| Skill | Job |
|---|---|
| `evidence-plan` | NIST control lists and baselines, and the evidence and route for each control |
| `evidence-index-check` | Gaps, stale items and defects in an evidence index, compared with the evidence library and the auditor's requests |

The control lists come from NIST's published OSCAL files (public domain). ISO/IEC 27001, SOC 2
and CIS text is licensed and not included: the agent works from the control ids you give it.

## Install

- **App package:** `uv run just package` builds `dist/default/m365/premium/audit-evidence-<version>.zip` with the skills inside, for an
  admin to upload in the Microsoft 365 admin centre or for you to sideload.
- **Agent Builder:** paste the values from `rendered/m365/premium/audit-evidence/BUILD-GUIDE.md` on the Configure
  tab, then add each skill as a zip with `SKILL.md` at the root and no `tests/` or `extract/`:

  ```sh
  cd m365/skills/<skill> && zip -r ../<skill>.zip SKILL.md scripts references assets
  ```

## Pairs with

The Security Copilot `identity-hygiene` agent: its weekly report is evidence for the access control
and account review controls.

## Limits

- It collects nothing and runs no command: evidence owners run each route with their own access.
- The evidence map is our own reading of each control. Check it against your auditor's
  expectations.
