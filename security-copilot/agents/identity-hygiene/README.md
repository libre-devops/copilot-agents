# Identity Hygiene

A triggered Security Copilot agent that builds a weekly worklist for the identity team: dormant
accounts, stale guests, privileged accounts and their sign-ins without MFA, break-glass use,
workload identities signing in from new countries, and role, consent and credential changes. Each
item ends with a proposed decision.

It reads only. It never disables, removes or changes an account, a role or an app. The report names
people, so send it to the identity team only.

## When to use it

- Weekly, before an access review or a joiners and leavers meeting.
- As evidence for access control and review controls, through `audit-evidence`.
- After a role or consent change you did not expect, to see what else changed that week.

## Datasets it reads

| Dataset | Skills | If the profile turns it off |
|---|---|---|
| `identities`, `signins` | GetDormantAccounts, GetStaleGuests | Dormant accounts and stale guests are not assessed. |
| `identities`, list `privileged_accounts` | GetPrivilegedAccounts | Privileged accounts are not assessed. |
| `signins`, list `privileged_accounts` | GetPrivilegedSigninsWithoutMfa | Privileged sign-ins without MFA are not assessed. |
| `signins`, list `break_glass_accounts` (off by default) | GetBreakGlassUse | Break-glass use is not assessed. Add your break-glass accounts to the list to turn it on. |
| `workload_signins` | GetWorkloadNewCountries | Workload identities are not assessed. |
| `directory_changes` | GetRoleAndConsentChanges | Role, consent and credential changes are not assessed. Sentinel only (`AuditLogs`). |

The default `privileged_accounts` list is every account with a directory role or a privileged PIM
role in `IdentityInfo`. Map it to a watchlist to use your own list; a watchlist is Sentinel only, so
map `identities` and `signins` to their Sentinel adapters too.

Dormancy can only look as far back as sign-ins are kept: 30 days in Defender advanced hunting, your
workspace retention with the Sentinel adapters. The worklist says "no successful sign-in in the last
N days", never "never signed in". A sign-in whose method was not recorded is reported as not
assessed for MFA.

## Setup settings

| Setting | Meaning | Default |
|---|---|---|
| `TenantId`, `SubscriptionId`, `ResourceGroupName`, `WorkspaceName` | The Sentinel workspace (asked at setup), for directory changes | |
| `DormantDays` | Days without a successful sign-in before an account counts as dormant | 30 |
| `LookbackDays` | Days of sign-ins and directory changes each review reads | 7 |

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
| Defender XDR | Unified RBAC read access to security data (`IdentityInfo`, sign-in tables). |
| Microsoft Sentinel | Microsoft Sentinel Reader on the workspace (`AuditLogs`). |

Licences: `EntraIdSignInEvents` needs Microsoft Entra ID P2
([table](https://learn.microsoft.com/en-us/defender-xdr/advanced-hunting-entraidsigninevents-table)).
`IdentityInfo` is filled by Defender for Identity, or by Sentinel and Entra ID; without them it is
empty ([table](https://learn.microsoft.com/en-us/defender-xdr/advanced-hunting-identityinfo-table)).

## Cost

One run a week, seven queries and one report. The schedule ships off (`cadence_seconds` 0); set
604800 seconds for weekly. No measured SCU figure exists; at the 2 to 6 SCU planning figure for a
multi-step run (an assumption) that is about 8 to 26 SCUs a month. Measure with three to five runs
and the usage dashboard.

If you also run Microsoft Perception, its Identity Risk Reduction Agent (preview) works on identity
posture too. Perception is billed per outcome, separately from Security Copilot SCUs, and no
Microsoft page says the E5 SCU allowance covers it.

## Paired Microsoft 365 agent

`audit-evidence` takes the weekly worklist as evidence for access control and access review
controls. Paste the report; the JSON block carries the counts and the accounts that need action.

## Limits

- Dormancy beyond the sign-in retention cannot be seen.
- Rarely used high-privilege OAuth apps need `OAuthAppInfo` (Defender for Cloud Apps app
  governance) and are not in 1.0.0.
- `directory_changes` has no Defender adapter: a tenant without Sentinel gets that section as not
  assessed.
- Nothing here was run in a tenant before release. The evals in `evals/` are for a test workspace.
