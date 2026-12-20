# Shift Handover

A triggered Security Copilot agent that writes the SOC shift handover: the open queue aged against
your SLAs, the incidents that need a person (past or near SLA, High and unassigned, reopened), what
closed and how it was classified, alert volume, and tickets that are missing or out of step. Every
figure cites the query it came from, and the report ends with a JSON block a Microsoft 365 agent
can read.

It reads only. It never assigns, closes or changes an incident or a ticket.

## When to use it

- At each shift change, so the incoming shift starts from the same facts.
- For a duty manager who asks "what happened overnight?" (with `incident-explainer`).
- Run it once on demand (**Run it one time without a trigger**) before a handover meeting.

## Datasets it reads

| Dataset | Skills | If the profile turns it off |
|---|---|---|
| `incidents` | GetIncidentQueue, GetIncidentsNeedingAttention, GetClosedIncidents, GetIncidentTicketStates | The queue, SLA and closures are not assessed. A Defender-only tenant has no default `incidents` adapter and gets the alert view only. |
| `alerts` | GetAlertVolume | Alert volume is not assessed. |
| `ticket_ledger` (optional, off by default) | GetIncidentTicketStates | The Tickets section says not assessed. |

An open incident the ticket ledger has no row for is reported as not assessed, never as "no
ticket": the ticketing system may never have seen it. An empty queue is reported with its window,
never as "all clear".

## Setup settings

| Setting | Meaning | Default |
|---|---|---|
| `TenantId`, `SubscriptionId`, `ResourceGroupName`, `WorkspaceName` | The Sentinel workspace (asked at setup) | |
| `ShiftHours` | Shift length; the window for closures and alerts | 12 |
| `SlaHoursHigh`, `SlaHoursMedium`, `SlaHoursLow` | Hours an open incident of that severity may wait | 4, 24, 72 |

## Identity and permissions

The agent runs as the user account chosen at setup (custom agents cannot use an agent identity):
a dedicated account, not PIM-activated, no Temporary Access Pass, under Conditional Access, with a
long sign-in lifetime, since the agent stops when the sign-in expires.

| Plane | Role |
|---|---|
| Security Copilot | Contributor, to run the agent. An Owner publishes it to the workspace. |
| Microsoft Sentinel | Microsoft Sentinel Reader on the workspace (incidents, ticket ledger). |
| Defender XDR | Unified RBAC read access to security data, for the default `alerts` adapter. |

## Cost

One run a shift: five queries and one report. The schedule ships off (`cadence_seconds` 0); set
it per profile, for example 43200 seconds for twelve-hour shifts.

No measured SCU figure exists for this agent. Plan with 2 to 6 SCUs a run, the planning figure for
a multi-step run (an assumption, not a measurement): two runs a day is 120 to 360 SCUs a month,
against the 400 a month that 1,000 Microsoft 365 E5 seats include
([inclusion](https://learn.microsoft.com/en-us/copilot/security/security-copilot-inclusion)).
Measure with three to five runs and the usage dashboard (Owner role), and take the average. The
long-form writing belongs in the paired Microsoft 365 agent, which spends no SCUs.

## Paired Microsoft 365 agent

`incident-explainer` turns the handover into an answer for a duty manager. Paste the report; the
JSON block carries the counts and incident numbers.

## Limits

- Attack disruption events and Microsoft agents' activity are not in 1.0.0.
- Reopened incidents are found by a close time on an open incident; an incident reopened before
  the incidents adapter's latest row may not show.
- Nothing here was run in a tenant before release. The evals in `evals/` are for a test workspace.
