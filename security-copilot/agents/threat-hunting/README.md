# Threat Hunting

An interactive Security Copilot agent that hunts with an analyst. It turns a hypothesis into hunts
from a tested pack, reads the hits, looks up where hostnames resolve through Microsoft Threat
Intelligence, and proposes the next pivot. Every hunt is bounded (a lookback and a `take`) and has its own test cases,
so it does not write new KQL on the fly.

It reads only. Blocks, containment and new detection rules are proposals for a person.

## When to use it

- A hypothesis to test: "did a password spray work this week?", "is anything beaconing?".
- A pivot from an alert: which other alerts hold this address, hash or account.
- Before writing a rule: a hunt that keeps finding real things goes to `kql-hunt-author`.

## The hunt pack

| Skill | Looks for | Reads |
|---|---|---|
| HuntEncodedPowershell | PowerShell with an encoded or obfuscated command line (T1059.001, T1027) | `endpoint_events`, list `approved_admin_tools` |
| HuntRareOutboundProcesses | Processes connecting out from very few devices (TA0011) | `endpoint_events`, list `approved_admin_tools` |
| HuntPasswordSpray | Failures across many accounts from one address, with a success (T1110.003) | `signins`, list `known_scanners` |
| HuntClicksOnNewSenderLinks | Links clicked through in mail from new sender domains (T1566.002) | `email` |
| GetIndicatorSightings | Alerts whose evidence holds an indicator | `alert_entities` |

A dataset the profile turns off removes the hunts that read it, and the agent says which hypotheses
it cannot test. Approved tools are left out or flagged, and known scanners are flagged, never
hidden: both lists are empty by default. List values are compared in lower case.

### Hunts from xdr-detections

`scripts/import_xdr_hunts.py` compiles the hunts in a local
[xdr-detections](https://github.com/libre-devops/xdr-detections) checkout into extra skills, with
their own test cases, pinned to a commit. Nothing is imported unless you run it:

```bash
uv run security-copilot/agents/threat-hunting/scripts/import_xdr_hunts.py \
  --source ../xdr-detections --commit <sha> [--area endpoint --area email]
```

Each hunt's fixed lookbacks become inputs (`Window1`, `Window2`) with the original values as
defaults, an unbounded query gets `| take 50`, and the hunt's triage notes become part of the skill
description. Imported hunts read physical Defender tables (`Target: Defender`), not datasets, so the
profile's backend choice does not apply to them. Run the agent's cases after an import: a hunt
written against an older table schema can fail to compile.

## Setup settings

None. The pack reads Defender advanced hunting by default, which needs no workspace. A profile that
maps these datasets to Sentinel adds the workspace settings at setup.

## Identity and permissions

Chat runs as the signed-in analyst. Set up in **Active agents**, it runs as an existing user account
chosen at setup, using that account's credentials and inheriting its access and permissions while
it is active; creating an Entra agent identity is offered only for Microsoft-built agents
([agents overview](https://learn.microsoft.com/en-us/copilot/security/agents-overview),
[manage agents](https://learn.microsoft.com/en-us/copilot/security/agents-manage)).

| Plane | Role |
|---|---|
| Security Copilot | Contributor, to use the agent. An Owner publishes it to the workspace. |
| Defender XDR | Unified RBAC read access to security data (advanced hunting). |
| Microsoft Sentinel | Microsoft Sentinel Reader on the workspace, for GetIndicatorSightings. |
| Microsoft Threat Intelligence | Included for every Security Copilot user. |

With the default profile, GetIndicatorSightings reads `SecurityAlert` from the Sentinel workspace:
both shipped profiles map `alerts` and `alert_entities` to Sentinel so the triage gate can match
alert ids. So this agent needs the four workspace settings at setup as well as Sentinel Reader.

Each hunt names its tables, and so its licences: Defender for Endpoint for device events,
Defender for Office 365 for mail and clicks, Microsoft Entra ID P2 for `EntraIdSignInEvents`.

## Cost

Interactive and pay per use: each question spends SCUs, more when it runs several hunts and
enriches many indicators. No schedule. Keep questions to one hypothesis and enrich only the hits
that look unusual.

If you also run Microsoft Perception, its Threat Intelligence and Detection Authoring agents work
from threat articles; this agent runs your own tested hunts. Perception is billed per outcome,
separately from Security Copilot SCUs, and no Microsoft page says the E5 SCU allowance covers it.

## Paired Microsoft 365 agent

`kql-hunt-author` turns a useful hunt into a hunt file with test cases, and perhaps later a rule.

## Limits

- Advanced hunting keeps 30 days; a longer window reads nothing more.
- The one Threat Intelligence skill is `GetDnsResolutionsByIndicators` (skillset
  `ThreatIntelligence.DTI`), the pair Microsoft's agent manifest reference uses. Reputation and
  WHOIS skill names come only from community exports, so they are not wired in.
- The optional Sentinel MCP tools (data lake history) are not wired in 1.0.0.
- Nothing here was run in a tenant before release. The evals in `evals/` are for a test workspace.
