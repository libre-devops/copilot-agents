# Changelog

All notable changes to this repository. Versions follow [Semantic Versioning](https://semver.org/).
A release tag `vX.Y.Z` must match a dated section here and the version in `pyproject.toml`; the
release workflow checks both.

## [Unreleased]

Promptbooks as code, and one render path for the Security Copilot half.

### Added

- Security Copilot promptbooks: `security-copilot/promptbooks/<id>.yaml`, rendered to a guide to paste
  into the portal, which has no import. Three to start: `incident-first-look`,
  `account-compromise-check` and `phishing-report-check`.
- A Security Copilot render lists each agent with the skills the profile leaves out, and any agent it
  skips.

### Changed

- `just sca-render`, `just sca-lint` and `just sca-package` run the same tools as `just render`,
  `just lint` and `just package`. `sca-package` now renders and lints first. `sca-render --test` is
  now `--test-mode`.
- The platform notes and roadmap say what the Security Copilot Graph beta can do (list workspaces and
  plugins, run prompts), that its application roles are hidden, and what Microsoft says about PIM on
  an agent's account.

### Fixed

- A source that cannot render no longer deletes the last good `rendered/security-copilot/` or
  `build/<profile>/security-copilot/`.
- Rendering one Security Copilot agent keeps the other agents in `inventory.json`, and `sca-render`
  writes it, so `just validate` passes afterwards.
- `sca-package` could put a stale manifest in a file named for the new version, left `SHA256SUMS`
  naming files that were gone, and succeeded with nothing rendered.
- `tools/package.py --platform` no longer deletes the other platform's packages.

### Not verified

- No promptbook was run in a tenant.

## [1.0.3] - 2026-12-22

The accelerator's confidential flag decides which incidents the shift handover keeps to counts.

### Changed

- The `confidential_incidents` list's `azure_soc_accelerator` adapter reads the accelerator's new
  `Confidential` column on `SocIncidents_CL`: an incident with any row marked Confidential is listed.
  That covers every responder marked confidential in the accelerator's Terraform, and an incident
  that sync later finds a confidential alert on. An incident routed to `purview` still counts, so
  rows from before the column, and tables without it, read as before. `shift-handover` 1.0.3.

### Verified offline

- New adapter cases: any row marked Confidential lists the incident whatever its responder; false,
  null, duplicate rows and rows with no incident id do not. A table without the column lists only
  `purview` incidents (run once in the Kusto emulator).
- Every KQL skill and dataset adapter case in the Kusto emulator, for the `default` and
  `azure-soc-accelerator` profiles.
- The gate as in 1.0.0.

### Not verified

- As in 1.0.1: nothing was run in a tenant, and Defender cases have no incident id. The
  accelerator's column (azure-soc-accelerator 8f1c539) was built and tested offline too; neither
  side has run it live.

## [1.0.2] - 2026-12-21

Agents leave out an incident someone deleted in Sentinel.

### Fixed

- The `incidents` dataset's Sentinel adapter drops an incident whose last row has the status
  Deleted, as a deleted incident's last `SecurityIncident` row has (seen in a live workspace).
  Before, it read as one more status: the triage gate could answer go ahead on an alert whose
  incident was deleted, and the shift handover could list it among agent-handled incidents.
  `detection-triage`, `detection-triage-chat` and `detection-tuning` 1.0.1, `shift-handover` 1.0.2.
- The `ticket_ledger` adapter for the accelerator skips a row with no CorrelationId, such as the
  accelerator sweep's row for a whole run, so the ledger keeps one row per incident.

### Verified offline

- New adapter cases: a deleted incident, the sweep's failed rows, repeated redriven rows, a second
  opened row for one ticket, a ticket carried on in a new one, and the accelerator's coming `held`
  and `deleted` rows and confidential closing comment (the ticket reads open, open and closed).
- Every KQL skill and dataset adapter case in the Kusto emulator, for the `default` and
  `azure-soc-accelerator` profiles.
- The gate as in 1.0.0.

### Not verified

- As in 1.0.1: nothing was run in a tenant, and Defender cases have no incident id.

## [1.0.1] - 2026-12-21

The shift handover keeps confidential incidents, such as Insider Risk, out of the report.

### Added

- The reference list `confidential_incidents`: the ids of incidents whose details stay with the
  team that works them. Empty by default. Its `azure_soc_accelerator` adapter lists every incident
  the accelerator ever routed to its `purview` responder, and the `azure-soc-accelerator` profile
  turns it on. The `example` profile reads incidents tagged Confidential.
- `shift-handover` 1.0.1: the skill GetConfidentialIncidentCounts gives the report one line of
  counts (open, High, past SLA, closed this shift), and the other incident skills leave those
  incidents out. The report's JSON block is version 1.2, with `confidential_open` and
  `confidential_closed`. If the list cannot be read, the incident skills fail and the report says
  not assessed, so a confidential incident is never named.
- A profile can pick a list's adapter by name (`{adapter: ...}`), as it already could for a
  dataset.

### Verified offline

- Every KQL skill and dataset adapter case in the Kusto emulator, for the `default` and
  `azure-soc-accelerator` profiles, and the `example` profile's tag query.
- The gate as in 1.0.0: schemas, store text rules, skill tests, a rebrand that still builds.

### Not verified

- As in 1.0.0: nothing was run in a tenant.
- Defender cases have no incident id, so GetCasesBreachingSla can still name a case about a
  confidential incident. Leave `cases` off where confidential incidents reach Defender.

## [1.0.0] - 2026-12-20

The first release with both platforms: Microsoft 365 Copilot and Microsoft Security Copilot agents
from one repository and one profile.

### Added

- Security Copilot agents: `detection-triage` (triggered, with `detection-triage-chat` for
  analysts), `shift-handover`, `detection-tuning`, `identity-hygiene` and `threat-hunting`. All
  read only, every schedule off by default. `detection-triage` triages an alert only when the
  `CheckHandledElsewhere` gate finds its incident and nobody has it: one that Microsoft Perception
  or an analyst already handled is skipped, and one the gate cannot match to an incident is not
  assessed. Defender and Sentinel give one alert different ids, so both shipped profiles read
  `alerts` and `alert_entities` from Sentinel, as they read incidents.
- Microsoft 365 agents: `security-helper` (policy answers, message checks, labels),
  `incident-explainer` (briefs per audience, notification deadlines), `audit-evidence`
  (evidence plans per control), `graph-permissions-advisor` (least privileged Microsoft Graph
  permissions, reviews of what an app asks for) and `azure-custom-role-author` (least privilege
  Azure custom roles, built-in roles first).
- 27 Agent Skills (`m365/skills/`): `policy-answer`, `message-check`, `label-guide`,
  `incident-brief`, `stakeholder-messages`, `notification-clock`, `evidence-plan`,
  `evidence-index-check`, `rule-check`, `test-cases`, `kql-column-check`, `hunt-file`,
  `manifest-check`, `skill-check`, `scc-check`, `graph-permission-lookup`,
  `graph-permission-review`, `graph-permission-render`, `rbac-role-check`,
  `rbac-builtin-compare`, `rbac-role-render`, `terraform-standard-check`, `azure-name-check`,
  `logic-app-workflow-check`, `powershell-script-check`, `mde-exclusion-check`,
  `azure-region-check`. See `docs/authoring.md` for which agent uses which. Packaged in each app package and as one Agent
  Builder zip per skill. Reference data is extracted from public sources by each skill's
  `extract/` scripts, and every script has tests.
- `CodeInterpreter` on all 13 agents, which all have skills, and a fallback in every skill for when
  its script cannot run.
- Logical datasets and reference lists, so the Security Copilot agents run on Defender, Sentinel or
  an organisation's own tables. Optional datasets for a SOAR ticket ledger, a detection catalogue
  and Defender cases, all off by default.
- Profile keys for the Security Copilot names and cost controls, the backend order, Microsoft
  Perception and triage timing, datasets and lists. A tracked `azure-soc-accelerator` profile.
- `tools/package.py`: `dist/<profile>/` with deterministic zips and `SHA256SUMS`.
- Microsoft 365 build modes in the profile, `m365.mode`. `store` (the `default` and
  `azure-soc-accelerator` profiles) leaves every scope node empty and fails the line of business
  capabilities; `org` (the `example` profile) fills each capability's `scope: <kind>.<purpose>` from
  `m365.scopes` (SharePoint URLs, connection ids, Teams URLs, mailboxes) and may embed the knowledge
  files with `m365.embed_knowledge`. The linter checks both, citing the Copilot agent validation
  guidelines; `just store-profiles` lists the store-mode profiles.
- `m365/fragments/shared/work-data.md` for Premium agents that read mail, chats, meetings, people or
  files: the guardrail only, with each agent's own work-data fragment for the detail.
- Conversation starters may carry `depends_on` (declarative agent 1.9), so a starter such as one
  that reads the inbox shows only when the agent has `Email`. The linter fails a dependency the
  agent does not declare.
- Skill 1.1 releases for the Premium security agents: `incident-brief` builds one UTC timeline from
  channel, meeting, mail and record sources (`timeline.py`); `message-check` checks a message in the
  user's mailbox from its fields (`--fields`); `evidence-index-check` checks an evidence library and
  open requests (`--library`, `--requests`); `policy-answer` takes policy files with a `Source:`
  header naming the document and its library; `rule-check` finds similar existing rules
  (`find_similar.py`).
- The `registry_namespace` profile token, so instructions can name a module source as
  `{{registry_namespace}}/<module>/azurerm` without a URL. `just new-profile` asks for it and
  `just rebrand` sets it.
- pytest for the tools and every skill script; every KQL case in the Kusto emulator.
- CI: actionlint, zizmor, the gate, packaging of all three tracked profiles,
  `ldo copilot validate --store` on the store-mode profiles, a rebrand of a scratch copy, a secret
  scan. Release workflow with an SBOM and GitHub artifact attestations.

### Changed

- Microsoft 365 agents come in two editions. Premium (`m365/premium/agents/`) is the main line, for
  users with a Microsoft 365 Copilot licence, and holds all 13 agents. Basic (`m365/basic/agents/`)
  is for Copilot Chat without a licence and has no agents yet. Output, packages and build guides
  are split by edition (`rendered/m365/<edition>/`, `dist/<profile>/m365/<edition>/`). Every agent
  keeps its app id. See `docs/editions.md`.
- Declarative agent 1.9 (was 1.8) and app manifest 1.31 (was 1.18, which has no schema). Every
  rendered file is validated against Microsoft's published schema as Draft 7.
- Store policy 1140.9 text rules are lint errors for Microsoft 365 agents, including "Answer in
  Bold" and "Do not print anything"; other forms of the listed verbs are warnings.
- One name per agent: the declarative agent name is also the app manifest short name, at most 30
  characters, and the linter fails a plugin `name_for_human` that differs. `package.short_name` is
  gone. Seven agents' short names change to their full agent name (for example `LDO Terraform`
  becomes `LDO Terraform Author`).
- Each Microsoft 365 agent declares the licence tier its edition allows: Premium `licence`, Basic
  what its capabilities need.
- Renamed, keeping their app ids so installed copies update in place:
  - `sentinel-rule-author` is now `detection-rule-author` (app id `5182cfed-0127-5f99-8b1d-d4cb5ea222b7`,
    pinned in the profiles because it was derived). It writes Defender custom detections as well
    as Sentinel analytics rules, each with test cases, through `rule-check`, `test-cases` and
    `kql-column-check`.
  - `agent-author` is now `agent-reviewer` (app id `67215524-85b2-4b5c-b516-cb02dfc69653`). It
    reviews Microsoft 365 and Security Copilot agents for data reach, writes and injection rules,
    through `manifest-check`, `skill-check` and `scc-check`.
- `kql-hunt-author` checks tables and columns against the current schema, including removed tables
  such as `AADSignInEventsBeta`, through `kql-column-check`, `hunt-file` and `test-cases`.
- The five carried-over agents (`terraform-author`, `logic-app-author`, `azure-infra-consultant`,
  `powershell-author`, `mde-exclusion-reviewer`) pass the new gate.
- Microsoft Perception agent identities are the list `perception_agent_owners`, not a profile key.
- Every knowledge source names its licence in `m365/knowledge/sources.yaml`, and each file's header
  and `m365/knowledge/ATTRIBUTION.md` carry its source, licence and copyright. The Defender and CAF
  files are frozen copies of what their public repositories, now gone, granted under CC BY 4.0 on
  2026-08-24, each linked to its Software Heritage archive copy and its current Learn page, never
  refreshed, and shipped by every profile. No source fetches a Learn page. `just update-knowledge`
  saves a source marked `licence: unconfirmed` in the gitignored `local/` only, and only a profile
  other than `default` ships it; until then the build guide lists it under "Not shipped". See
  `docs/knowledge.md`.
- Packages moved from `dist/` to `dist/<profile>/`; `just package` replaces `render --package`.
- `just rebrand` covers the Security Copilot names and takes every value as a flag.

### Removed

- `sentinel-rule-author` and `agent-author` under those names (see Changed), with the
  `sentinel/` fragments and `agent/instructions-craft.md`.
- 18 knowledge files no agent uses since the KQL, detection and agent authors moved their
  reference facts into skills: the KQL and Defender XDR cheatsheets, the Kusto best practices and
  join reference, the advanced hunting schema, practices and limits, nine Sentinel pages, the
  declarative agent 1.8 schema text and the raw workflow definition schema.
- The vendored declarative agent 1.8 schema.
- `render.py --with-embedded-knowledge` and the agent's `embedded_knowledge` list: embedded
  knowledge comes from `m365.embed_knowledge` in an org-mode profile. Agent capabilities no longer
  accept tenant values (`items_by_url`, `connections`, `urls`, `group_mailboxes` and the like);
  they name a profile scope.
- From the [security-copilot-agents](https://github.com/libre-devops/security-copilot-agents)
  repository: `sentinel-incident-triage` and `soc-analyst-sop` are replaced by `detection-triage`;
  `phishing-url-triage` is retired, because Microsoft's Triage Agent covers it;
  `response-orchestrator` and `soar-servicenow-bridge` are not in 1.0.0, because they write (a
  later `ticket-bridge`).

### Verified offline

- Every package against Microsoft's published schemas (declarative agent 1.9, app manifest 1.31,
  plugin 2.4) and the Security Copilot manifest rules.
- Store policy 1140.9 text rules, skill limits, icon sizes, licence tiers.
- Every KQL skill and dataset adapter case in the Kusto emulator.
- Every skill script's tests.
- A rebrand of the repository still builds.

### Not verified

- Upload to a tenant, and Microsoft's responsible AI validation on upload.
- Which capabilities, plugins and tools the model selects at run time, and its answers.
- SCUs per Security Copilot run.
- Behaviour on a real tenant's tables, beyond the canonical columns.

## [0.4.1] - 2026-08-24

Microsoft 365 declarative agents only: `terraform-author`, `logic-app-author`,
`sentinel-rule-author`, `kql-hunt-author`, `agent-author`, `mde-exclusion-reviewer`,
`powershell-author` and `azure-infra-consultant`, with profiles, knowledge packs and the drift gate.
