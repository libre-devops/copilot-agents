# Shift Handover

A triggered Security Copilot agent that writes the SOC shift handover: the open queue aged against
your SLAs, the incidents that need a person (past or near SLA, High and unassigned, reopened), what
closed and how it was classified, what Microsoft Perception agents handled, alert volume, case SLA
state when cases are on, and tickets that are missing or out of step. Confidential incidents,
such as Insider Risk, are counted and never named. Every figure cites the query it came from, and
the report ends with a JSON block a Microsoft 365 agent can read.

It reads only. It never assigns, closes or changes an incident or a ticket.

## When to use it

- At each shift change, so the incoming shift starts from the same facts.
- For a duty manager who asks "what happened overnight?" (with `incident-explainer`).
- Run it once on demand (**Run it one time without a trigger**) before a handover meeting.

## Datasets it reads

| Dataset | Skills | If the profile turns it off |
|---|---|---|
| `incidents` | GetIncidentQueue, GetIncidentsNeedingAttention, GetClosedIncidents, GetIncidentTicketStates | The queue, SLA and closures are not assessed. A Defender-only tenant has no default `incidents` adapter and gets the alert view only. |
| `alerts`, list `perception_triage_titles` | GetAlertVolume | Alert volume is not assessed. |
| `incidents`, list `perception_agent_owners` | GetAgentHandledIncidents | Perception's share is not assessed. |
| `cases` (optional, off by default) | GetCaseQueue, GetCasesBreachingSla | Custom case statuses and case SLA are not assessed. They do not sync to incidents, so nothing else can report them. |
| `ticket_ledger` (optional, off by default) | GetIncidentTicketStates | The Tickets section says not assessed. |
| list `confidential_incidents` (empty by default) | Every skill above that reads `incidents`, and GetConfidentialIncidentCounts | Never set it to null: that removes every incident skill. |

Agent sessions waiting for a person's input have no KQL source, so the handover always lists them
as not assessed. Incident data reaches the workspace up to about 10 minutes late.

An open incident the ticket ledger has no row for is reported as not assessed, never as "no
ticket": the ticketing system may never have seen it. An empty queue is reported with its window,
never as "all clear".

## Confidential incidents

A handover is read by the whole incoming shift and often pasted further, so it never names an
incident whose details stay with the team that works it. The list `confidential_incidents` holds
their ids. Every skill that names incidents leaves them out, and GetConfidentialIncidentCounts gives
the report one line of counts: open, High, past SLA, and closed this shift.

- The default profile's list is empty, so nothing changes until you fill it.
- The `azure-soc-accelerator` profile lists every incident with a row the accelerator marked
  `Confidential`: one routed to a responder marked confidential in its Terraform (`purview` by
  default), or one sync later found a confidential alert on. Rows from before that column existed
  count when they name `purview`.
- Your own profile can use any query that returns incident ids as `Value`. The `example` profile
  uses incidents an automation rule tagged Confidential.

If the list cannot be read (a missing table, a failing query), the incident skills fail with it.
The report then says they were not assessed: it never names an incident it should not.

Cases are not covered: no case links to its incident in KQL, so GetCasesBreachingSla can still
list the title of a case about a confidential incident. If your confidential incidents reach
Defender, leave `cases` off.

## Setup settings

| Setting | Meaning | Default |
|---|---|---|
| `TenantId`, `SubscriptionId`, `ResourceGroupName`, `WorkspaceName` | The Sentinel workspace (asked at setup) | |
| `ShiftHours` | Shift length; the window for closures and alerts | 12 |
| `SlaHoursHigh`, `SlaHoursMedium`, `SlaHoursLow` | Hours an open incident of that severity may wait | 4, 24, 72 |

## Identity and permissions

The agent runs as an existing user account chosen at setup. It uses that account's credentials
and inherits its access and permissions while it is active; creating an Entra agent identity is
offered only for Microsoft-built agents
([agents overview](https://learn.microsoft.com/en-us/copilot/security/agents-overview),
[manage agents](https://learn.microsoft.com/en-us/copilot/security/agents-manage)).
Use a dedicated account with only the roles below, protected by Conditional Access.

| Plane | Role |
|---|---|
| Security Copilot | Contributor, to run the agent. An Owner publishes it to the workspace. |
| Microsoft Sentinel | Microsoft Sentinel Reader on the workspace (incidents, alerts, ticket ledger). |
| Defender XDR | Unified RBAC read access to security data, only if the profile reads `alerts` from Defender. |

## Cost

One run a shift: up to nine queries and one report. The schedule ships off (`cadence_seconds` 0); set
it per profile, for example 43200 seconds for twelve-hour shifts.

No measured SCU figure exists for this agent. Plan with 2 to 6 SCUs a run, the planning figure for
a multi-step run (an assumption, not a measurement): two runs a day is 120 to 360 SCUs a month,
against the 400 a month that 1,000 Microsoft 365 E5 seats include
([inclusion](https://learn.microsoft.com/en-us/copilot/security/security-copilot-inclusion)).
Measure with three to five runs and the usage dashboard (Owner role), and take the average. The
long-form writing belongs in the paired Microsoft 365 agent, which spends no SCUs.

Microsoft Perception, if you run it, is billed per outcome, separately from Security Copilot SCUs
([Perception costs](https://learn.microsoft.com/en-us/security/agentic-security/agentic-security-manage-costs)).
No Microsoft page says the E5 SCU allowance covers it. This agent only counts Perception's work; it
adds no Perception outcomes.

## Paired Microsoft 365 agent

`incident-explainer` turns the handover into an answer for a duty manager. Paste the report; the
JSON block carries the counts and incident numbers.

## Limits

- Attack disruption events are not in 1.0.0.
- Generic (manual, multi-incident) cases appear only through `cases`; no case links to its incident
  in KQL, so case and incident figures are reported side by side, never joined.
- The `cases` dataset replays `SecurityCaseEvent`, which needs a Sentinel workspace; SLA status
  values were taken from Microsoft's case API and are not yet seen in a tenant's events.
- Reopened incidents are found by a close time on an open incident; an incident reopened before
  the incidents adapter's latest row may not show.
- Nothing here was run in a tenant before release. The evals in `evals/` are for a test workspace.
