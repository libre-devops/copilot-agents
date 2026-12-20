# Detection Triage: build guide

Generated from `security-copilot/agents/detection-triage/agent.yaml` (version 1.0.0) for profile `default`. Do not edit: change the source and render again.

## Upload

1. Open Security Copilot at https://securitycopilot.microsoft.com.
2. Go to **Sources**, **Manage plugins**, **Custom**, **Upload plugin**, and upload `AgentManifest.yaml` (or `dist/default/security-copilot/detection-triage-1.0.0.yaml`). The **Build** page's **Upload a YAML manifest** card takes the same file.
   A Contributor can upload only when an Owner allows Owners and Contributors to add custom plugins.
3. Set the agent up under **Active agents**: enter the settings below and choose the account it runs as.

Sources: <https://learn.microsoft.com/en-us/copilot/security/developer/build-agent-manifest>, <https://learn.microsoft.com/en-us/copilot/security/developer/build-agent-yaml-file>.

## Setup settings

| Setting | Label | What to enter |
|---|---|---|
| `TenantId` | Tenant ID | Microsoft Entra tenant ID of the Microsoft Sentinel workspace. |
| `SubscriptionId` | Subscription ID | Azure subscription ID that holds the Microsoft Sentinel workspace. |
| `ResourceGroupName` | Resource group | Resource group that holds the Microsoft Sentinel workspace. |
| `WorkspaceName` | Workspace name | Name of the Log Analytics workspace Microsoft Sentinel runs on. |

## Identity and permissions

A custom agent runs as an existing user account chosen at setup: it uses that account's credentials and inherits its access and permissions while it is active. Creating an Entra agent identity is offered only for Microsoft-built agents. Use a dedicated account with only the roles below, protected by Conditional Access.
Source: <https://learn.microsoft.com/en-us/copilot/security/agents-overview>.

The account needs:

- Defender skills: Defender XDR unified RBAC read access to advanced hunting data, for example Security data basics (read).
- Sentinel skills: Microsoft Sentinel Reader (Azure RBAC) on the workspace in the setup settings.

## Schedule

| Trigger | Period (seconds) | Fetch | Process |
|---|---|---|---|
| `ScheduledTriage` | 0 | `LibreDevOpsDetectionTriage.FetchAlertsToTriage` | `LibreDevOpsDetectionTriage.TriageAlert` |

0 means the schedule is off: run the agent on demand. Set a cadence per agent in the profile (`security_copilot.cadence_seconds`).

## Cost

Building and uploading spend no SCUs. Every test run and every agent run does, and there is no per-agent cap: the controls are the schedule, pausing the agent and the capacity's overage limit.
Each fetch returns at most 5 items per run (`security_copilot.max_items`). Measure the cost per run in your tenant (the average of three to five runs, rounded up) before you turn a schedule on.
Sources: <https://learn.microsoft.com/en-us/copilot/security/developer/cost-considerations>, <https://learn.microsoft.com/en-us/copilot/security/manage-usage>.

## Not configured in this profile

- `detection_catalogue` (dataset): set to null in the profile.
- `ticket_ledger` (dataset): set to null in the profile.
- Skills removed at render time: `GetRuleNotes`, `GetTicketState`.
