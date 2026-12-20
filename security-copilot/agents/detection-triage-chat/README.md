# Detection Triage Chat

The chat half of [Detection Triage](../detection-triage/README.md). An analyst opens **Chat with
agent** and asks about the alert queue, one alert, an account, a device or a procedure; the agent
runs the same read-only skills as the triggered agent and answers with citations.

It is its own manifest because a manifest holds one agent definition, and a definition that mixed a
schedule with chat sent chat questions to the scheduled skill in an earlier live test. The KQL and
the SOP lookup live in `../detection-triage/`; the cases in `tests/` are copies of that agent's and
must stay identical.

## When to use it

- An analyst wants a second opinion on one alert, or the reasoning behind the triggered agent's
  verdict.
- A shift lead wants to know which own-detection alerts to pick up first.
- Anyone needs the SOC procedure for an alert, quoted with its id.

## Datasets, settings, identity and permissions

The same as [Detection Triage](../detection-triage/README.md#datasets-it-reads): the same datasets
and lists, the same Sentinel setup settings, and the same run-as account and roles. Chat runs as
the signed-in analyst until someone sets the agent up in **Active agents**, so each analyst also
needs read access to the data.

## Cost

Interactive and pay per use: each question spends SCUs, more when it calls several tools. There is
no schedule (`DefaultPollPeriodSeconds` is 0). Ask about one alert at a time; the queue tool returns
at most `max_items` alerts (profile, default 5).

Perception is billed per outcome, separately from Security Copilot SCUs, and no Microsoft page says
the E5 SCU allowance covers it. Asking this agent about an alert Perception already triaged spends
SCUs on top: `CheckHandledElsewhere` says so first.

## Paired Microsoft 365 agent

`incident-explainer`: paste the triage answer into it for a manager brief.

## Limits

- The limits of [Detection Triage](../detection-triage/README.md#limits) apply.
- Agent memory is not part of chat context; each conversation starts fresh.
- Nothing here was run in a tenant before release. The evals in `evals/` are for a test workspace.
