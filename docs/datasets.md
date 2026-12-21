# Datasets

The Security Copilot agents never name a table. Their KQL reads **logical datasets**
(`{{dataset:incidents}}`) and **reference lists** (`{{list:privileged_accounts}}`), and a profile
decides where each comes from. That is what lets the same agents run on Defender, on Sentinel, or
on an organisation's own custom tables.

## A dataset

`datasets/<name>.yaml` declares the canonical columns the KQL is written and tested against, and one
adapter per backend that produces them:

```yaml
name: incidents
description: One row per incident, latest state.
columns:
  - {name: IncidentId, type: string}
  - {name: Severity, type: string}
  - {name: CreatedTime, type: datetime}
optional_columns: [Classification]   # an adapter may leave these empty
adapters:
  sentinel:
    target: Sentinel
    query: |
      SecurityIncident
      | summarize arg_max(TimeGenerated, *) by IncidentName
      | project IncidentId = IncidentName, Severity, CreatedTime, Classification
  defender: null                     # no adapter on this backend
```

Column names follow ASIM where an ASIM schema exists. The schema is
[schema/dataset.schema.json](../schema/dataset.schema.json).

A **reference list** is a dataset with one string column, `Value`: privileged accounts, break-glass
accounts, VIP users, approved admin tools, known scanners, the Perception Triage Agent's alert
titles (`perception_triage_titles`), the Perception agent identities
(`perception_agent_owners`) and the incidents a shift handover counts but never names
(`confidential_incidents`). A name list is a list rather than a profile value because KQL tests a
name with `in` against a table; a profile value is substituted as one string. A skill uses a list
as `Title in ({{list:perception_triage_titles}})` or binds it with `let` first.

An adapter query is substituted in brackets, so it cannot start with `let`. Write it as one tabular
expression.

## How a profile picks an adapter

| Profile entry | Result |
|---|---|
| not listed | The first backend in the profile's `backend` order that has an adapter |
| `null` | Off. Every skill that reads it is removed, and the agent says "Not assessed: <dataset> is not configured in this deployment." |
| `{adapter: sentinel}` | That adapter, by name. A dataset may define named integrations too, such as `azure_soc_accelerator` |
| `{query: ..., target: Sentinel}` | Your own KQL, producing the canonical columns |

Lists add `{watchlist: Alias}` (a Sentinel watchlist) and `{values: [...]}` (a literal table),
alongside `null`, `{adapter: ...}` and `{query: ..., target: ...}`. A list whose dataset file
defines a named integration picks it by name, as the `azure-soc-accelerator` profile does with
`confidential_incidents: {adapter: azure_soc_accelerator}`.

```yaml
backend: [sentinel, defender]
datasets:
  alerts: {adapter: defender}
  ticket_ledger:
    target: Sentinel
    query: |
      ExampleTickets_CL
      | project-rename CorrelationId = SentinelIncidentName, TicketNumber = TicketRef
  cases: null
lists:
  privileged_accounts: {watchlist: PrivilegedAccounts}
  org_domains: {values: [example.com]}
```

A KQL skill's datasets must all resolve to one `target`: the renderer fails a skill that would mix
Defender and Sentinel.

## When data is missing

- **Off in the profile**: decided at render time, so no run is spent finding out.
- **Missing at run time** (a table, a column, a tool error): the instructions require "not
  assessed", never "no findings". An empty answer and an unanswerable question are different
  things in a SOC.

## Optional datasets

| Dataset | Default | Notes |
|---|---|---|
| `ticket_ledger` | off | One row per incident from a SOAR's ticket journal. The `azure-soc-accelerator` profile picks the `azure_soc_accelerator` adapter, which reads `SocIncidents_CL` |
| `detection_catalogue` | off | Rule metadata, for example compiled from an `xdr-detections` release |
| `cases` | off | Defender case state replayed from `SecurityCaseEvent`. Sentinel only; needs a workspace. See [security-copilot.md](security-copilot.md#isoc-cases-and-microsoft-perception) |

## Testing

Adapters are tested on their own: `datasets/tests/<name>.<backend>.yaml` holds physical rows in and
the canonical rows expected out. Skills are tested without any backend: in test mode
(`render --test-mode`) each `{{dataset:X}}` becomes a table named `X` with the canonical columns and
each `{{list:X}}` a table with one column, `Value`. So a skill's test rows are written in canonical
columns and never depend on Defender or Sentinel. `just sca-test` runs both kinds in the Kusto
emulator. See [testing.md](testing.md).
