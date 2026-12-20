# Audit Evidence

A **Microsoft 365 Copilot declarative agent** that plans and checks audit evidence from Microsoft
365, Entra, Defender, Purview and Azure.

**For** GRC teams, internal auditors, and the IT owners who hold the evidence.

**Status:** not yet run in a Microsoft 365 tenant. Its skill scripts are tested locally with
Python and have not yet run in Copilot's skill sandbox.

## What it does

- For a NIST SP 800-53 Rev 5 baseline, a NIST CSF 2.0 function or a control list, lists the
  evidence each control needs and the portal path, Graph, PowerShell, Azure CLI or KQL route that
  collects it, with the page that documents it.
- Checks an evidence index (CSV) for unknown or withdrawn controls, missing owners and locations,
  stale or duplicated items, and controls with no evidence.
- Compares the index with the evidence library (missing files, files changed since they were
  indexed) and with the auditor's requests from mail (requests with no evidence, due dates).
- Never says a control is met: that is the auditor's judgement.

## Licence tier

**Licence** (Premium edition): for users with a Microsoft 365 Copilot licence. `Email` and
`Meetings` need that licence, and a user without it cannot use the agent at all.

## Work data

| Capability | Profile scope | Used for |
|---|---|---|
| `OneDriveAndSharePoint` | `sharepoint.evidence_library` | The evidence library, listed and compared with the index |
| `Email` | none | The auditor's requests, cited by sender and date |
| `Meetings` | none | Requests and dates agreed with the auditor |

In store mode the scopes are left out, so each capability reads everything the user can reach. In
org mode the profile's `m365.scopes` fill them. See [docs/editions.md](../../../../docs/editions.md).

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
