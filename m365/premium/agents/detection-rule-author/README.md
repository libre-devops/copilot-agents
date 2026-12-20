# Detection Rule Author

A **Microsoft 365 Copilot declarative agent** that writes and reviews **Microsoft Defender XDR
custom detections** and **Microsoft Sentinel analytics rules**, each with test cases: rows that
must alert and lookalikes that must not.

**For** detection engineers and SOC analysts who keep rules as code.

**Status:** not yet run in a Microsoft 365 tenant. Its skill scripts are tested locally with
Python and have not yet run in Copilot's skill sandbox.

## What it does

- Writes Defender rules in the xdr-detections YAML layout, with the `metadata` block and a test
  case file beside each rule.
- Writes Sentinel rules as Azure-Sentinel template YAML or as ARM.
- Checks the rule against the platform limits, every column against the published schemas, and the
  cases against the test format, before anyone saves anything.
- Turns a hunt, a tuning proposal or a pasted **Microsoft Perception** Detection Authoring report
  into a rule with tests. Perception drafts detections from threat intelligence in Defender and
  never saves a rule; this agent is the reviewable, tested, as-code route for a draft you want to
  keep.

## Licence tier

**Licence** (Premium edition): for users with a Microsoft 365 Copilot licence. Its capabilities are
also metered for unlicensed users with pay-as-you-go billing, though Microsoft's pages disagree for
SharePoint; this edition is built for licensed users.

## Work data

| Capability | Profile scope | Used for |
|---|---|---|
| `OneDriveAndSharePoint` | `sharepoint.detection_standards` | The organisation's detection standards |
| `GraphConnectors` | `connectors.code_repositories` | Existing rules, searched before writing a new one |

In store mode the scopes are left out, so each capability reads everything the user can reach. In
org mode the profile's `m365.scopes` fill them. See [docs/editions.md](../../../../docs/editions.md).

## Skills

| Skill | Job |
|---|---|
| `rule-check` | Keys, values, schedules, NRT conditions, entity mappings and ATT&CK for all three layouts; finds existing rules that detect the same thing |
| `test-cases` | The case file format: cases that alert, lookalikes that do not, value formats |
| `kql-column-check` | Every table and column against the Defender and Sentinel schemas, renames included |

## Install

- **App package:** `uv run just package` builds `dist/default/m365/premium/detection-rule-author-<version>.zip` with the skills inside, for an
  admin to upload in the Microsoft 365 admin centre or for you to sideload.
- **Agent Builder:** paste the values from `rendered/m365/premium/detection-rule-author/BUILD-GUIDE.md` on the Configure
  tab, then add each skill as a zip with `SKILL.md` at the root and no `tests/` or `extract/`:

  ```sh
  cd m365/skills/<skill> && zip -r ../<skill>.zip SKILL.md scripts references assets
  ```

## Pairs with

The Security Copilot `detection-tuning` agent: its tuning proposal becomes a rule change with test
cases here. Alerts from rules written here are triaged by the Security Copilot `detection-triage`
agent, not by Perception: Microsoft does not list custom detections or Sentinel analytics rules
among the alerts Perception's [Triage Agent](https://learn.microsoft.com/en-us/security/agentic-security/triage-agent)
covers. Perception is billed per outcome, separately from Security Copilot capacity
([Perception costs](https://learn.microsoft.com/en-us/security/agentic-security/agentic-security-manage-costs)).

## Limits

- It writes files; it never saves, deploys or runs a rule. The test cases run in the Kusto
  emulator (`ldo xdr detections test` in ldo-cli), and the query runs in your tenant.
- The column check reads published schemas, not your tenant: custom tables and watchlists need a
  table file.
- It cannot see your data, so expected volume and false positives are estimates until you run the
  query.
