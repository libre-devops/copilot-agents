# Detection Tuning

A triggered Security Copilot agent for detection engineers. Once a week it reviews your own
detection rules: which are noisy (their incidents closed as false or benign positive), which fire
most, which run but never raise an incident, which fail to run, and which are due for review. It
ends with tuning proposals, each with its evidence and what it could miss.

It reads only. It never edits, disables or excludes anything; a rule owner makes the change in the
rule's source.

## When to use it

- Weekly, before a detection engineering review.
- After a busy week, to see which rules drove the queue.
- Before renewing exclusions, to see which end soon.

## Datasets it reads

| Dataset | Skills | If the profile turns it off |
|---|---|---|
| `incidents` | RankNoisyRules, GetSilentRules | Noise and silence are not assessed. |
| `alerts` | GetAlertVolumeByRule | Busiest rules are not assessed. |
| `rule_health` | GetSilentRules, GetFailingRules | Silence and failures are not assessed. Needs the Sentinel health feature turned on. |
| `detection_catalogue` (optional, off by default) | GetRuleNotes, GetRulesDueForReview | Known false positives and review dates are not assessed. |

Noise is ranked by rule id from the incident's related analytics rules; the busiest list is by rule
name from the alerts. Incidents from Defender custom detection rules carry no analytics rule id, so
they show in the busiest list but not in the noise ranking.

## Setup settings

| Setting | Meaning | Default |
|---|---|---|
| `TenantId`, `SubscriptionId`, `ResourceGroupName`, `WorkspaceName` | The Sentinel workspace (asked at setup) | |
| `LookbackDays` | Days of incidents and rule runs to read | 30 |

`MinimumIncidents` (default 3) on RankNoisyRules keeps one-off closures out of the ranking.

## Identity and permissions

The agent runs as the user account chosen at setup (custom agents cannot use an agent identity): a
dedicated account, not PIM-activated, no Temporary Access Pass, under Conditional Access, with a
long sign-in lifetime.

| Plane | Role |
|---|---|
| Security Copilot | Contributor, to run the agent. An Owner publishes it to the workspace. |
| Microsoft Sentinel | Microsoft Sentinel Reader on the workspace (incidents, health). |
| Defender XDR | Unified RBAC read access to security data, for the default `alerts` adapter. |

## Cost

One run a week, six queries and one report. The schedule ships off (`cadence_seconds` 0); set
604800 seconds for weekly. No measured SCU figure exists; at the 2 to 6 SCU planning figure for a
multi-step run (an assumption) that is about 8 to 26 SCUs a month. Measure with three to five runs
and the usage dashboard.

## Paired Microsoft 365 agent

`detection-rule-author` takes a tuning proposal and drafts the rule change with its test cases for
the owner to review.

## Limits

- Rule health needs the Sentinel health and audit feature turned on; without it silence and
  failures read nothing and are reported as not assessed.
- Defender custom detection rules have no health table in this design.
- No chat in 1.0.0: a manifest holds one agent definition, so chat about one rule would be a
  second manifest, as `detection-triage-chat` is for triage.
- Nothing here was run in a tenant before release. The evals in `evals/` are for a test workspace.
