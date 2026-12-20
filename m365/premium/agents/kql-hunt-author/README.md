# KQL Hunt Author

A **Microsoft 365 Copilot declarative agent** that writes and reviews threat hunting KQL for
**Microsoft Defender XDR advanced hunting** and **Microsoft Sentinel**.

**For** threat hunters and detection engineers.

**Status:** not yet run in a Microsoft 365 tenant. Its skill scripts are tested locally with
Python and have not yet run in Copilot's skill sandbox.

## What it does

- Names the target product before writing: the language is shared, the schemas are not, and a
  query against a column that does not exist returns nothing and looks like a clean result.
- Checks every table and column against the published schemas, including renames such as
  `AADSignInEventsBeta` to `EntraIdSignInEvents` and `AIAgentsInfo` to `AgentsInfo`.
- Enforces the traps that return a plausible wrong answer (the `innerunique` join default, `==`
  versus `=~`, `has` versus `contains`) and the performance order the engine cares about.
- Keeps a hunt worth sharing as a hunt file (question, tables, query, triage, promote) with test
  rows, and never hands over an untuned hunt as a rule.

## Licence tier

**Licence** (Premium edition): for users with a Microsoft 365 Copilot licence. Its capabilities are
also metered for unlicensed users with pay-as-you-go billing, though Microsoft's pages disagree for
SharePoint; this edition is built for licensed users.

## Work data

| Capability | Profile scope | Used for |
|---|---|---|
| `OneDriveAndSharePoint` | `sharepoint.detection_standards` | The organisation's detection and hunting standards |
| `GraphConnectors` | `connectors.code_repositories` | Existing hunts and rules to start from |

In store mode the scopes are left out, so each capability reads everything the user can reach. In
org mode the profile's `m365.scopes` fill them. See [docs/editions.md](../../../../docs/editions.md).

## Skills

| Skill | Job |
|---|---|
| `kql-column-check` | Every table and column against the Defender and Sentinel schemas |
| `hunt-file` | The hunt file layout, the tables it lists, its time range |
| `test-cases` | Test rows for the hunt |

## Install

- **App package:** `uv run just package` builds `dist/default/m365/premium/kql-hunt-author-<version>.zip` with the skills inside, for an
  admin to upload in the Microsoft 365 admin centre or for you to sideload.
- **Agent Builder:** paste the values from `rendered/m365/premium/kql-hunt-author/BUILD-GUIDE.md` on the Configure
  tab, then add each skill as a zip with `SKILL.md` at the root and no `tests/` or `extract/`:

  ```sh
  cd m365/skills/<skill> && zip -r ../<skill>.zip SKILL.md scripts references assets
  ```

## Pairs with

The Security Copilot `threat-hunting` agent: a useful hunt from it becomes a hunt file here, and
perhaps a rule with the Detection Rule Author.

## Limits

- It never runs a query. Run it over a bounded time range in advanced hunting or the workspace.
- Advanced hunting reads 30 days of Defender data, or 90 days of supported data with an eligible
  ISOC licence; Sentinel tables follow the workspace's retention.
- The column check reads published schemas, not your tenant.
