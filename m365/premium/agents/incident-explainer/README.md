# Incident Explainer

A **Microsoft 365 Copilot declarative agent** that explains a security incident or case to the
people who decide: a manager brief, messages for staff, executives and customers, and the
notification deadlines that may apply.

**For** incident managers, communications, legal and duty managers.

**Status:** not yet run in a Microsoft 365 tenant. Its skill scripts are tested locally with
Python and have not yet run in Copilot's skill sandbox.

## What it does

- Works from pasted text (a triage note, a handover, a ticket, a Security Copilot triage note, or a
  **Microsoft Perception** report) and from the incident's own channel, meetings, mail and records.
  A script builds one UTC timeline from every source and flags times that disagree.
- Writes updates from what is new since the last brief. A guess in a chat stays its author's,
  never a finding.
- Writes a manager brief: what happened, what is known and not yet known, what is being done, what
  is needed from the reader, and **who reached each conclusion**, person or agent, by name.
- Uses "incident or case" throughout: in the Defender queue an incident case is one to one with
  its incident, and a generic case can link several. It never relies on the incident description,
  which is empty in Sentinel after Defender onboarding.
- Drafts staff, executive and customer messages; the customer statement is marked for legal review.
- Counts notification deadlines for GDPR (EU and UK), NIS2, DORA, HIPAA and SEC Form 8-K, quoting
  each regulation's own words, and says "confirm with your legal team" with every one.
- A script checks every draft: no number, time, address, host or id the sources do not hold.

## Licence tier

**Licence** (Premium edition): for users with a Microsoft 365 Copilot licence. `TeamsMessages`,
`Meetings`, `Email` and `People` need that licence, and a user without it cannot use the agent at
all.

## Work data

| Capability | Profile scope | Used for |
|---|---|---|
| `TeamsMessages` | `teams.incident_channels` (at most 5) | The incident channel, for the timeline and updates |
| `Meetings` | none | Bridge call recaps and transcripts |
| `Email` | none | Mail about the incident or case |
| `OneDriveAndSharePoint` | `sharepoint.incident_records` | Incident records, post-incident reviews and handovers |
| `People` | none | Naming who owns an action or a decision |

In store mode the scopes are left out, so each capability reads everything the user can reach. In
org mode the profile's `m365.scopes` fill them. See [docs/editions.md](../../../../docs/editions.md).

Web search is limited to the published texts of the regulations the notification clock counts:
EUR-Lex, legislation.gov.uk, the eCFR and the SEC.

## Skills

| Skill | Job |
|---|---|
| `incident-brief` | The brief template and the check against its sources |
| `stakeholder-messages` | Staff, executive and customer templates, word limits, the legal review marker |
| `notification-clock` | Deadlines from the time of awareness, with each regulation's text cited |

## Install

- **App package:** `uv run just package` builds `dist/default/m365/premium/incident-explainer-<version>.zip` with the skills inside, for an
  admin to upload in the Microsoft 365 admin centre or for you to sideload.
- **Agent Builder:** paste the values from `rendered/m365/premium/incident-explainer/BUILD-GUIDE.md` on the Configure
  tab, then add each skill as a zip with `SKILL.md` at the root and no `tests/` or `extract/`:

  ```sh
  cd m365/skills/<skill> && zip -r ../<skill>.zip SKILL.md scripts references assets
  ```

## Pairs with

The Security Copilot `detection-triage` and `shift-handover` agents: their triage note or handover
becomes a brief and messages here. Perception's Attack Investigation Agent also explains
incidents, inside Perception; this agent takes its report as one source among others and keeps its
verdict as the agent's. Perception is billed per outcome, separately from Security Copilot capacity
([Perception costs](https://learn.microsoft.com/en-us/security/agentic-security/agentic-security-manage-costs)).

## Limits

- It never investigates, sends or files anything. Every output is a draft.
- It decides no legal question: whether a regime applies, and whether a report is due, is for the
  legal team.
- It cannot read the Defender incident or case: paste the triage note or agent report.
- Files in a channel are read through `OneDriveAndSharePoint`, not `TeamsMessages`: add the
  team's SharePoint site to `incident_records` if the brief needs them.
- `Meetings` has no profile scope: it reads the meetings the user can reach.
