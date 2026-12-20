# Detection Triage

A triggered Security Copilot agent that triages alerts from your own detection rules: Defender
custom detection rules and Sentinel analytics rules. For each alert it reads the evidence, the
accounts, devices and mail involved, the rule's own notes and your SOC procedure, and writes a
verdict with its evidence, confidence and the facts that would change it.

It reads only. It never closes, classifies, assigns or contains anything; every action in its
report is a proposal for an analyst to approve.

The chat version, for an analyst who wants to ask about one alert, is
[detection-triage-chat](../detection-triage-chat/README.md). It shares these skills.

## When to use it

- Your own rules raise alerts that Microsoft's Triage Agent does not take (it covers a fixed list
  of Microsoft alert types, not custom detection or analytics rules:
  [Triage Agent](https://learn.microsoft.com/en-us/security/agentic-security/triage-agent)).
- You want each verdict grounded in the rule's documented false positives and your SOPs.
- You want a first pass on Medium and High alerts before an analyst picks them up.

Sample verdicts blind: have the shift lead review a few alerts without reading the verdict first,
and compare. In a randomised trial, analysts who saw an AI verdict missed more of its errors
([arXiv 2511.13860](https://arxiv.org/html/2511.13860v1)).

## How it picks alerts

`FetchAlertsToTriage` decides scope: alerts where `IsOwnDetection` is true, raised in the last
`LookbackHours` (default 4), at or above `MinimumSeverity` (default Medium), highest severity first,
at most `max_items` per run (profile, default 5). Change scope there and nowhere else. It never
re-triages another's work. It leaves out:

- alerts already Resolved or Dismissed (Sentinel alerts only: Defender's alert table has no status);
- alerts whose title is in the `perception_triage_titles` list (the Perception Triage Agent's);
- alerts younger than `MinAlertAgeMinutes` (default from `triage.min_alert_age_minutes` in the
  profile, 15), so Perception and the sync to Sentinel act first.

Incident signals are checked per alert by `CheckHandledElsewhere`, the first thing the triage skill
calls. It always gives a Decision, and the agent triages only on "go ahead":

- "handled elsewhere": an incident holding the alert is classified, closed, carries
  `perception.agent_tag` (profile, default `Agent`), or is owned by a name in the
  `perception_agent_owners` list. The run ends with a short "Handled elsewhere" report.
- "not assessed": no incident holds the alert id. The run ends NOT ASSESSED, never triaged.
- "go ahead": an incident holds the alert and none of the above apply.

Alert ids match only when alerts and incidents come from the same source. The default profile reads
alerts from Defender and incidents from Sentinel, so the gate finds no incident and every run ends
NOT ASSESSED. To triage, map `alerts` and `alert_entities` to the backend `incidents` uses
(`sentinel`) in the profile's `datasets`. The gate is a separate skill because one KQL skill runs
on one target. That check spends a little; the fetch skill's checks spend nothing.

## Datasets it reads

| Dataset | Skill | If the profile turns it off |
|---|---|---|
| `alerts`, list `perception_triage_titles` | FetchAlertsToTriage | The agent cannot run: this is the trigger. |
| `alert_entities` | GetAlertEvidence | Evidence is not assessed; most verdicts become INCONCLUSIVE. |
| `incidents`, list `perception_agent_owners` | CheckHandledElsewhere, GetIncidentForAlert | The gate cannot run, so no alert is triaged: every run ends NOT ASSESSED. |
| `identities`, lists `privileged_accounts`, `vip_users` | GetAccountContext | Account context is not assessed. |
| `signins` | GetSigninSummary | Sign-in history is not assessed. |
| `directory_changes` | GetDirectoryChangesForAccount | Role and consent changes are not assessed. |
| `endpoint_events` | GetDeviceActivity | Device activity is not assessed. |
| `email` | GetMailForAccount | Mail context is not assessed. |
| `ticket_ledger` (optional, off by default) | GetTicketState | The report says the ticket is not assessed. |
| `detection_catalogue` (optional, off by default) | GetRuleNotes | Known false positives come only from the SOP. |
| list `known_scanners` | GetAlertEvidence | Empty by default: no address is treated as a scanner. |

A dataset set to `null` in the profile removes its skill at render time, and the instructions list
it as not assessed, so no run is spent finding out. At run time a tool error or a missing column is
reported as not assessed, never as "no findings".

A skill reads one target. With the default backend order (`defender`, then `sentinel`), alerts,
entities, sign-ins, identities, device events and mail come from Defender advanced hunting;
incidents, directory changes and the ticket ledger come from Sentinel. A watchlist list is
Sentinel only: if you map `privileged_accounts` or `vip_users` to a watchlist, map `identities` to
its Sentinel adapter too.

## Setup settings

| Setting | Where | Meaning |
|---|---|---|
| `TenantId`, `SubscriptionId`, `ResourceGroupName`, `WorkspaceName` | asked at setup | The Sentinel workspace, for the skills that read Sentinel. |
| `LookbackHours` | agent setting | Hours each run looks back. Match it to the schedule. |
| `MinimumSeverity` | agent setting | High, Medium or Low. |

## Identity and permissions

Custom agents run as an existing user account chosen at setup; agent identities are only for
Microsoft-built agents ([agents overview](https://learn.microsoft.com/en-us/copilot/security/agents-overview)). Use a dedicated account that is not PIM-activated and does not sign in
with a Temporary Access Pass, protect it with Conditional Access, and give it a long sign-in
lifetime: the agent stops when the sign-in expires. Plugins read data on behalf of that account,
so it needs every role below.

| Plane | Role |
|---|---|
| Security Copilot | Contributor, to run the agent. An Owner publishes it to the workspace. |
| Defender XDR | Unified RBAC read access to security data, for the Defender adapters. |
| Microsoft Sentinel | Microsoft Sentinel Reader on the workspace. |

## Cost

Building and uploading cost nothing; every run spends SCUs. There is no per-agent SCU cap, so the
limits live here:

- The schedule ships off (`cadence_seconds` 0). Turn it on per profile, for example one run per
  shift.
- Each run triages at most `max_items` alerts (default 5), Medium and above.
- Estimate: runs a month x alerts a run x SCUs an alert (each alert is one run of the triage
  skill). No measured figure exists for this agent. The planning figure for a multi-step run is
  2 to 6 SCUs (an assumption, not a measurement); Microsoft's only published per-run figure is
  under one SCU for its Conditional Access agent
  ([source](https://learn.microsoft.com/en-us/entra/security-copilot/conditional-access-agent-optimization)),
  and this agent calls more tools. Two runs a day at five alerts is 300 alerts a month: 600 to
  1,800 SCUs at the planning figure, against the 400 a month that 1,000 Microsoft 365 E5 seats
  include ([inclusion](https://learn.microsoft.com/en-us/copilot/security/security-copilot-inclusion)).
  Start with High only and a low `max_items`.
- Measure: run it three to five times, read the usage dashboard (Owner role) and take the average.

### Next to Microsoft Perception

Perception is billed per outcome (for example per alert triaged), separately from Security Copilot
SCUs ([Perception costs](https://learn.microsoft.com/en-us/security/agentic-security/agentic-security-manage-costs)).
No Microsoft page says the Microsoft 365 E5 SCU allowance covers it, so plan it as its own line.
Triaging an alert Perception already triaged pays twice, which is why the skips above exist.

## Paired Microsoft 365 agent

`incident-explainer` turns this agent's triage note into a manager brief and stakeholder messages.
Paste the report into it; the JSON block at the end carries the verdict and ids.

## Limits

- Defender alert ids and Sentinel alert ids differ. With alerts from Defender and incidents from
  Sentinel, GetIncidentForAlert finds the incident only when the incident record lists the
  Defender alert id; otherwise it reports the incident as not found.
- Sentinel analytics rule alerts read through Defender are not marked as your own detections by
  the default adapter (their DetectionSource value is not confirmed). Map `alerts` with your own
  query to include them.
- Advanced hunting keeps 30 days; lookbacks longer than that read nothing more.
- Nothing here was run in a tenant before release. The evals in `evals/` are for you to run in a
  test workspace.
