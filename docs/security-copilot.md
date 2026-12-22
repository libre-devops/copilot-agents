# Security Copilot agents

How the Security Copilot agents and promptbooks get into a tenant, who they run as, and what they cost. Facts were
checked on 20 December 2026; most Security Copilot developer pages still carry Microsoft's
prerelease banner, so check the linked page before relying on a detail.

## What you upload

`uv run just sca-package <profile>` renders, checks and packages this half on its own, and leaves the
Microsoft 365 packages alone (`uv run just package <profile>` does both). It writes:

| File | For |
|---|---|
| `dist/<profile>/security-copilot/<agent>-<version>.yaml` | Direct upload: one agent manifest (`Descriptor`, `SkillGroups`, `AgentDefinitions`) |
| `dist/<profile>/security-copilot/<agent>-<version>-store.zip` | A Microsoft Security Store package, for partners who list there |
| `dist/<profile>/security-copilot/promptbooks/<promptbook>-<version>.md` | A paste guide, see [Promptbooks](#promptbooks) |

`rendered/security-copilot/<agent>/BUILD-GUIDE.md` gives the upload steps, the setup settings, the
permissions its identity needs, its schedule and cost, and any dataset the profile turns off.

## Upload routes

| Route | Who | Notes |
|---|---|---|
| **Build** page, **Upload a YAML manifest** | Contributor or Owner | Opens the agent builder on the YAML. The usual route |
| **Sources**, **Manage plugins**, **Custom**, **Upload plugin** | Owners, or Contributors if an Owner allows it | A plugin; it becomes an agent because the file has `AgentDefinitions` |
| Sentinel MCP agent creation tools in VS Code (`deploy_agent`) | A tenant onboarded to the Sentinel data lake | Uploads at `User` or `Workspace` scope |
| Microsoft Security Store | Azure subscription Contributor or Owner, plus a Security Copilot role | For a published store listing |

Building and publishing spend no SCUs; testing does. A Contributor publishes at user scope and
tests on the **Test** tab. An Owner publishes at workspace scope. There is no tenant-wide agent
scope. Publishing again with the same `Descriptor.Name` replaces the agent; a new name makes a new
one.

There is no supported API to create or publish an agent. Graph beta lists plugins but cannot
create one, so every route above is a portal or IDE step.

Sources: [build from a YAML file](https://learn.microsoft.com/en-us/copilot/security/developer/build-agent-yaml-file),
[build an agent manifest](https://learn.microsoft.com/en-us/copilot/security/developer/build-agent-manifest),
[test an agent](https://learn.microsoft.com/en-us/copilot/security/developer/test-agent-dev),
[manage plugins](https://learn.microsoft.com/en-us/copilot/security/manage-plugins).

## Updating what you published

1. `git pull`, or change an agent, a promptbook or your profile.
2. `uv run just sca-package <profile>`. If a source is broken it stops, says where, and leaves the
   last render and packages as they were.
3. Upload each agent that changed, by the same route as before. `Descriptor.Name` stays the same
   while `security_copilot.descriptor_prefix` does, so the upload replaces the agent. Change the
   prefix and every agent arrives as a new one beside the old.
4. Edit each promptbook that changed (below).

The render names the skills your profile leaves out, and any agent it skips. Nothing here can tell
you what the portal holds, so keep the `SHA256SUMS` of the packages you last uploaded and compare.

## Promptbooks

A promptbook is a fixed series of prompts with inputs that a person starts. Ours are in
[`security-copilot/promptbooks/`](../security-copilot/promptbooks/README.md).

Security Copilot documents no import, export or create API for a promptbook, so a render writes a
guide with each value in a block to copy: `rendered/security-copilot/promptbooks/<promptbook>.md`,
or `build/<profile>/security-copilot/promptbooks/` for your own profile.

- **First time:** run the prompts once in a session, select them, choose **Create promptbook**, then
  paste the values from the guide. Any Security Copilot role can do this.
- **After that:** **Promptbook library**, **Edit**, and paste what changed.
- **Sharing:** **Just me** while you test it, then your organisation.

A promptbook reads as the person who runs it, not as an agent's account. Once one exists, the
Security Copilot connector for Logic Apps can run it (**Run a Security Copilot promptbook**).

Sources: [build promptbooks](https://learn.microsoft.com/en-us/copilot/security/build-promptbooks),
[use promptbooks](https://learn.microsoft.com/en-us/copilot/security/using-promptbooks),
[authentication](https://learn.microsoft.com/en-us/copilot/security/authentication),
[Security Copilot connector](https://learn.microsoft.com/en-us/connectors/securitycopilot/).

## Identity

A custom agent runs as **an existing user account** chosen at setup. Creating an Entra agent
identity is offered only for Microsoft-built agents.

- The account and its permissions must exist before setup. The agent uses its credentials and
  inherits its access and permissions while it is active
  ([agents overview](https://learn.microsoft.com/en-us/copilot/security/agents-overview)).
- Use a dedicated account with only the roles below, protected by Conditional Access.
- An identity without every permission the manifest needs fails with
  `ForbiddenIdentityConfiguration` or a related identity error.

The agents here only read. Typical roles for the identity:

| Plane | Role |
|---|---|
| Security Copilot | Contributor (run); an Owner publishes to the workspace |
| Defender | Unified RBAC read: Security data basics, advanced hunting read |
| Sentinel | Microsoft Sentinel Reader on the workspace |
| Entra | Security Reader or Reports Reader for sign-in and directory data |

Each agent's build guide lists exactly what it reads. Sources:
[agents overview](https://learn.microsoft.com/en-us/copilot/security/agents-overview),
[manage agents](https://learn.microsoft.com/en-us/copilot/security/agents-manage),
[authentication](https://learn.microsoft.com/en-us/copilot/security/authentication).

## SCU cost

| Item | Value |
|---|---|
| Microsoft 365 E5 and E7 | 400 SCUs a month per 1,000 paid licences, up to 10,000, reset monthly, no rollover |
| Provisioned capacity | $4 per SCU per hour, whole hours, billed from creation |
| Overage | $6 per SCU, with a cap you set |
| Per-agent cap | None. The controls are schedules, items per run, pausing and a separate workspace |
| Usage | Owners see 90 days by agent, prompt and promptbook in the usage dashboard |

What a run costs depends on the model's planning and the data returned, so this repository cannot
measure it offline. The planning figure carried over from the earlier Security Copilot work is 2 to
6 SCUs per multi-step run: two runs a day is about 120 to 360 SCUs a month, most of a 1,000-seat E5
allowance. So:

- Every schedule ships off. Set `security_copilot.cadence_seconds.<agent>` in your profile only after
  you have measured a run.
- Each fetch returns at most `security_copilot.max_items` items (default 5).
- The Microsoft 365 partner agents do the long-form writing, which spends no SCUs.

Sources: [Security Copilot inclusion in Microsoft 365 E5](https://learn.microsoft.com/en-us/copilot/security/security-copilot-inclusion),
[pricing](https://www.microsoft.com/en-us/security/pricing/microsoft-security-copilot),
[manage usage](https://learn.microsoft.com/en-us/copilot/security/manage-usage),
[cost considerations for agents](https://learn.microsoft.com/en-us/copilot/security/developer/cost-considerations).

## ISOC, cases and Microsoft Perception

In the Defender portal (the integrated SOC, ISOC) an analyst works an **incident case**, one to one
with an incident. Owner, status, severity, classification, determination and tags sync to the
incident, so the agents stay keyed on the incident and read it from `SecurityIncident` or Defender.

- **Agents never re-triage what Perception handled.** Microsoft Perception's Triage Agent writes its
  verdict into the same incident: it classifies the alert, resolves false positives, assigns the
  alert to itself and tags the incident. `detection-triage` checks in two places:
  - `FetchAlertsToTriage` leaves out alerts that are resolved or dismissed, younger than
    `triage.min_alert_age_minutes` (default 15), or whose `Title` is in the list
    `perception_triage_titles` (the alert titles the Triage Agent covers). The alerts tables have no
    column saying the Triage Agent supports an alert, so the title list is the test.
  - `CheckHandledElsewhere` is the incident gate, and `TriageAlert` calls it first for each alert.
    It returns the incident when it is classified, closed, tagged with `perception.agent_tag`, or
    owned by a name in the list `perception_agent_owners`. A row means another analyst or agent
    has it, and the agent reports that instead of triaging.

  The Triage Agent does not take custom detections or Sentinel analytics rules, which is what
  `detection-triage` covers. `shift-handover` and `detection-tuning` use the same tag and list to
  count what agents handled.
- **Cases are optional.** Custom statuses, SLA state and generic (manual or multi-incident) cases do
  not sync to the incident. The `cases` dataset rebuilds case state from the `SecurityCaseEvent`
  table. It is off by default (`datasets.cases: null`) and needs a Sentinel workspace. No agent
  uses the case API, which is Graph beta only.
- **No agent relies on the incident Description.** After a workspace is onboarded to Defender,
  `SecurityIncident` has no Description field.
- **Perception is billed per outcome**, separately from Security Copilot SCUs, through pay-as-you-go
  or an AI Flex plan. Do not count the E5 SCU allowance as paying for it.
- `shift-handover` counts what agents handled. `incident-explainer` and `detection-rule-author` take
  a pasted Perception report and say which conclusions came from an agent and which from a person.

Sources: [case management](https://learn.microsoft.com/en-us/defender-xdr/siem-defender-case-management),
[manage incident cases](https://learn.microsoft.com/en-us/defender-xdr/manage-incident-cases),
[SecurityCaseEvent](https://learn.microsoft.com/en-us/azure/azure-monitor/reference/tables/securitycaseevent),
[move Sentinel to the Defender portal](https://learn.microsoft.com/en-us/azure/sentinel/move-to-defender),
[Triage Agent](https://learn.microsoft.com/en-us/security/agentic-security/triage-agent),
[manage Perception costs](https://learn.microsoft.com/en-us/security/agentic-security/agentic-security-manage-costs).
